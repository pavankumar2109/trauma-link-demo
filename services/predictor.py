"""
Safe ML staleness predictor service for TRAUMA-LINK.

Integrates the existing serialized pipeline (`freshness_model.joblib`),
`feature_definitions.json`, and `model_metadata.json`, reusing the exact
prediction envelope contract from the original `predictor.py`:
  - payload['model_pipeline']
  - payload['optimal_threshold']

SAFETY INVARIANT:
- Loaded once during application startup.
- Validates input feature names and types against `feature_definitions.json`.
- Fails gracefully and logs errors if the model is missing or prediction fails.
- ML predictions are strictly ADVISORY and NEVER independently mark a hospital
  capability as available.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
import pandas as pd

from config import (
    FEATURE_DEFINITIONS_PATH,
    ML_DISCLAIMER,
    MODEL_METADATA_PATH,
    MODEL_PATH,
)
from schemas import MLPredictionResult

logger = logging.getLogger("trauma_link.predictor")

# ONLY clinically direct / equivalent mappings from backend snake_case -> training_dataset.csv labels.
# Clinically distinct resources (e.g., operating_theater, cath_lab, burn_unit,
# emergency_ventilator) are intentionally NOT aliased here so the ML model never
# produces misleading predictions for unsupported capability types.
TRAINING_CAPABILITY_MAP: Dict[str, str] = {
    "ct_scan": "CT_Scanner",
    "ct_scanner": "CT_Scanner",
    "icu": "ICU_Bed",
    "icu_bed": "ICU_Bed",
    "trauma_bay": "Emergency_Dept",
    "emergency_dept": "Emergency_Dept",
    "blood_bank": "Blood_Bank",
    "neurosurgery": "Neurosurgeon",
    "neurosurgeon": "Neurosurgeon",
    "orthopedics": "Orthopaedic_Specialist",
    "orthopaedic_specialist": "Orthopaedic_Specialist",
}

UNSUPPORTED_CAPABILITY_TYPES = {
    "operating_theater",
    "cath_lab",
    "burn_unit",
    "emergency_ventilator",
}

# Exact canonical mapping from backend status -> training_dataset.csv previous_status labels
TRAINING_STATUS_MAP: Dict[str, str] = {
    "available": "Available",
    "limited": "Limited",
    "unavailable": "Full",
    "full": "Full",
    "maintenance": "Maintenance",
}


class FreshnessModelService:
    """Singleton-style service managing lifecycle of the ML staleness model."""

    def __init__(
        self,
        model_path: Path = MODEL_PATH,
        feature_definitions_path: Path = FEATURE_DEFINITIONS_PATH,
        model_metadata_path: Path = MODEL_METADATA_PATH,
    ) -> None:
        self.model_path = Path(model_path)
        self.feature_definitions_path = Path(feature_definitions_path)
        self.model_metadata_path = Path(model_metadata_path)
        self.model_metrics_path = self.model_metadata_path.parent / "model_metrics.json"

        self.pipeline: Any = None
        self.optimal_threshold: Optional[float] = None
        self.feature_definitions: Optional[Dict[str, Any]] = None
        self.model_metadata: Optional[Dict[str, Any]] = None
        self.model_metrics: Optional[Dict[str, Any]] = None
        self.loaded: bool = False
        self.load_error: Optional[str] = None
        self.loaded_at: Optional[datetime] = None

    def load(self) -> bool:
        """Load feature definitions, metadata, and joblib model once on startup."""
        self.pipeline = None
        self.optimal_threshold = None
        self.loaded = False
        self.load_error = None
        self.loaded_at = None

        # 1. Load feature_definitions.json (non-fatal if missing, but tracked)
        if self.feature_definitions_path.exists():
            try:
                with self.feature_definitions_path.open("r", encoding="utf-8") as f:
                    self.feature_definitions = json.load(f)
                logger.info("Loaded feature definitions from %s", self.feature_definitions_path)
            except Exception as exc:
                logger.warning("Failed to load feature_definitions.json: %s", exc)
                self.feature_definitions = None
        else:
            logger.warning("feature_definitions.json not found at %s", self.feature_definitions_path)

        # 2. Load model_metadata.json
        if self.model_metadata_path.exists():
            try:
                with self.model_metadata_path.open("r", encoding="utf-8") as f:
                    self.model_metadata = json.load(f)
                logger.info("Loaded model metadata from %s", self.model_metadata_path)
            except Exception as exc:
                logger.warning("Failed to load model_metadata.json: %s", exc)
                self.model_metadata = None
        else:
            logger.warning("model_metadata.json not found at %s", self.model_metadata_path)

        # 2b. Load model_metrics.json (optional evaluation artifact from bundle)
        if self.model_metrics_path.exists():
            try:
                with self.model_metrics_path.open("r", encoding="utf-8") as f:
                    self.model_metrics = json.load(f)
                logger.info("Loaded model metrics from %s", self.model_metrics_path)
            except Exception as exc:
                logger.warning("Failed to load model_metrics.json: %s", exc)
                self.model_metrics = None

        # 3. Load serialized model envelope
        if not self.model_path.exists():
            self.load_error = f"Model file not found at '{self.model_path}'."
            logger.error("%s Continuing with rule-based freshness logic.", self.load_error)
            return False

        try:
            payload = joblib.load(self.model_path)
            if not isinstance(payload, dict):
                raise ValueError("Model artifact must be a dict containing 'model_pipeline' and 'optimal_threshold'.")
            if "model_pipeline" not in payload or "optimal_threshold" not in payload:
                raise ValueError("Model artifact missing required keys: 'model_pipeline', 'optimal_threshold'.")

            self.pipeline = payload["model_pipeline"]
            self.optimal_threshold = float(payload["optimal_threshold"])
            self.loaded = True
            self.loaded_at = datetime.now(timezone.utc)
            logger.info(
                "Loaded freshness ML model from %s (optimal_threshold=%.4f)",
                self.model_path,
                self.optimal_threshold,
            )
            return True
        except Exception as exc:
            self.load_error = f"Failed to load ML model from '{self.model_path}': {exc}"
            logger.exception("%s Continuing with rule-based freshness logic.", self.load_error)
            return False

    def _expected_features(self) -> tuple[List[str], List[str]]:
        """Return (categorical_features, numerical_features) from feature_definitions.json."""
        if self.feature_definitions:
            cat = list(self.feature_definitions.get("categorical_features", []))
            num = list(self.feature_definitions.get("numerical_features", []))
            return cat, num
        # Exact schema from the supplied feature_definitions.json as fallback
        return (
            ["capability_type", "previous_status"],
            [
                "hour_of_day",
                "day_of_week",
                "minutes_since_update",
                "previous_status_changes",
                "historical_checkin_frequency",
            ],
        )

    def validate_features(self, payload_dict: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate feature names and coerce/verify types strictly before prediction.
        Raises ValueError on missing features or invalid types.
        """
        if not isinstance(payload_dict, dict):
            raise ValueError("Prediction input must be a dictionary.")

        cat_features, num_features = self._expected_features()
        validated: Dict[str, Any] = {}

        missing = [f for f in (cat_features + num_features) if f not in payload_dict]
        if missing:
            raise ValueError(f"Missing required ML input features: {missing}")

        for col in cat_features:
            val = payload_dict[col]
            if val is None or not isinstance(val, str) or not val.strip():
                raise ValueError(f"Categorical feature '{col}' must be a non-empty string, got {val!r}.")
            validated[col] = val.strip()

        for col in num_features:
            val = payload_dict[col]
            if isinstance(val, bool) or val is None:
                raise ValueError(f"Numerical feature '{col}' must be numeric, got {val!r}.")
            try:
                num_val = float(val)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Numerical feature '{col}' must be numeric, got {val!r}.") from exc
            if not np.isfinite(num_val):
                raise ValueError(f"Numerical feature '{col}' must be finite, got {val!r}.")
            if col == "hour_of_day" and not (0.0 <= num_val <= 23.0):
                raise ValueError(f"Feature 'hour_of_day' must be in [0, 23], got {num_val}.")
            if col == "day_of_week" and not (0.0 <= num_val <= 6.0):
                raise ValueError(f"Feature 'day_of_week' must be in [0, 6], got {num_val}.")
            if col in ("minutes_since_update", "previous_status_changes", "historical_checkin_frequency") and num_val < 0.0:
                raise ValueError(f"Feature '{col}' must be >= 0, got {num_val}.")
            validated[col] = num_val

        return validated

    def predict_staleness_probability(self, payload_dict: Dict[str, Any]) -> MLPredictionResult:
        """
        Predict probability that a capability's status has changed.
        Never raises — returns a safe advisory MLPredictionResult on any failure.
        """
        if not self.loaded or self.pipeline is None or self.optimal_threshold is None:
            return MLPredictionResult(
                model_loaded=False,
                fallback_mode=True,
                error=self.load_error or "ML model is not loaded; using rule-based freshness only.",
                disclaimer=ML_DISCLAIMER,
            )

        try:
            validated = self.validate_features(payload_dict)
            cat_features, num_features = self._expected_features()
            ordered_cols = cat_features + num_features
            input_df = pd.DataFrame([validated], columns=ordered_cols)

            prob = float(self.pipeline.predict_proba(input_df)[0][1])
            prediction = int(prob >= self.optimal_threshold)

            return MLPredictionResult(
                model_loaded=True,
                predicted_probability=round(prob, 6),
                predicted_class=prediction,
                applied_decision_threshold=round(float(self.optimal_threshold), 6),
                fallback_mode=False,
                error=None,
                disclaimer=ML_DISCLAIMER,
            )
        except Exception as exc:
            logger.warning("ML staleness prediction failed: %s", exc)
            return MLPredictionResult(
                model_loaded=self.loaded,
                fallback_mode=True,
                error=f"Prediction error: {exc}",
                disclaimer=ML_DISCLAIMER,
            )

    def predict_for_capability(
        self,
        capability_type: str,
        previous_status: Optional[str],
        minutes_since_update: Optional[float],
        previous_status_changes: int = 0,
        historical_checkin_frequency: float = 1.0,
        reference_time: Optional[datetime] = None,
    ) -> MLPredictionResult:
        """Build exact training feature dict from a Capability record and predict."""
        ref = reference_time or datetime.now(timezone.utc)
        if minutes_since_update is None:
            return MLPredictionResult(
                model_loaded=self.loaded,
                fallback_mode=True,
                error="Missing update timestamp; cannot compute minutes_since_update for ML prediction.",
                disclaimer=ML_DISCLAIMER,
            )

        # Strictly refuse silent aliasing of clinically distinct / unsupported capability types
        raw_cap = capability_type.strip().lower()
        mapped_cap = TRAINING_CAPABILITY_MAP.get(raw_cap)
        if mapped_cap is None:
            return MLPredictionResult(
                model_loaded=self.loaded,
                fallback_mode=True,
                error=(
                    f"Unsupported capability_type '{capability_type}' for ML model "
                    "(no clinically equivalent training category); using rule-based freshness only."
                ),
                disclaimer=ML_DISCLAIMER,
                ml_mapping_status="unsupported",
            )

        raw_prev = (previous_status or "unknown").strip().lower()
        mapped_prev = TRAINING_STATUS_MAP.get(raw_prev, raw_prev.capitalize())

        payload_dict = {
            "capability_type": mapped_cap,
            "previous_status": mapped_prev,
            "hour_of_day": int(ref.hour),
            "day_of_week": int(ref.weekday()),
            "minutes_since_update": float(max(0.0, minutes_since_update)),
            "previous_status_changes": int(max(0, previous_status_changes)),
            "historical_checkin_frequency": float(max(0.0, historical_checkin_frequency)),
        }
        res = self.predict_staleness_probability(payload_dict)
        return res.model_copy(update={"ml_mapping_status": "mapped"})

    def predict_for_capabilities_batch(
        self,
        items: List[Dict[str, Any]],
        reference_time: Optional[datetime] = None,
    ) -> List[MLPredictionResult]:
        """
        Vectorized batch ML prediction for multiple capabilities in a single DataFrame
        and single pipeline.predict_proba() call, preserving input order.
        """
        if not items:
            return []
        ref = reference_time or datetime.now(timezone.utc)
        results: List[Optional[MLPredictionResult]] = [None] * len(items)

        if not self.loaded or self.pipeline is None or self.optimal_threshold is None:
            fallback = MLPredictionResult(
                model_loaded=False,
                fallback_mode=True,
                error=self.load_error or "ML model is not loaded; using rule-based freshness only.",
                disclaimer=ML_DISCLAIMER,
            )
            return [fallback for _ in items]

        valid_indices: List[int] = []
        valid_rows: List[Dict[str, Any]] = []

        for idx, item in enumerate(items):
            minutes_since_update = item.get("minutes_since_update")
            if minutes_since_update is None:
                results[idx] = MLPredictionResult(
                    model_loaded=self.loaded,
                    fallback_mode=True,
                    error="Missing update timestamp; cannot compute minutes_since_update for ML prediction.",
                    disclaimer=ML_DISCLAIMER,
                )
                continue

            capability_type = str(item.get("capability_type", ""))
            raw_cap = capability_type.strip().lower()
            mapped_cap = TRAINING_CAPABILITY_MAP.get(raw_cap)
            if mapped_cap is None:
                results[idx] = MLPredictionResult(
                    model_loaded=self.loaded,
                    fallback_mode=True,
                    error=(
                        f"Unsupported capability_type '{capability_type}' for ML model "
                        "(no clinically equivalent training category); using rule-based freshness only."
                    ),
                    disclaimer=ML_DISCLAIMER,
                    ml_mapping_status="unsupported",
                )
                continue

            raw_prev = str(item.get("previous_status") or "unknown").strip().lower()
            mapped_prev = TRAINING_STATUS_MAP.get(raw_prev, raw_prev.capitalize())
            payload_dict = {
                "capability_type": mapped_cap,
                "previous_status": mapped_prev,
                "hour_of_day": int(ref.hour),
                "day_of_week": int(ref.weekday()),
                "minutes_since_update": float(max(0.0, float(minutes_since_update))),
                "previous_status_changes": int(max(0, int(item.get("previous_status_changes", 0) or 0))),
                "historical_checkin_frequency": float(
                    max(0.0, float(item.get("historical_checkin_frequency", 1.0) or 0.0))
                ),
            }
            try:
                validated = self.validate_features(payload_dict)
                valid_indices.append(idx)
                valid_rows.append(validated)
            except Exception as exc:
                results[idx] = MLPredictionResult(
                    model_loaded=self.loaded,
                    fallback_mode=True,
                    error=f"Prediction error: {exc}",
                    disclaimer=ML_DISCLAIMER,
                    ml_mapping_status="mapped",
                )

        if valid_rows:
            try:
                cat_features, num_features = self._expected_features()
                ordered_cols = cat_features + num_features
                batch_df = pd.DataFrame(valid_rows, columns=ordered_cols)
                probs = self.pipeline.predict_proba(batch_df)[:, 1]
                threshold = float(self.optimal_threshold)
                for row_pos, orig_idx in enumerate(valid_indices):
                    prob = float(probs[row_pos])
                    results[orig_idx] = MLPredictionResult(
                        model_loaded=True,
                        predicted_probability=round(prob, 6),
                        predicted_class=int(prob >= threshold),
                        applied_decision_threshold=round(threshold, 6),
                        fallback_mode=False,
                        ml_mapping_status="mapped",
                        error=None,
                        disclaimer=ML_DISCLAIMER,
                    )
            except Exception as exc:
                logger.warning("Batch ML staleness prediction failed: %s", exc)
                for orig_idx in valid_indices:
                    results[orig_idx] = MLPredictionResult(
                        model_loaded=self.loaded,
                        fallback_mode=True,
                        error=f"Prediction error: {exc}",
                        disclaimer=ML_DISCLAIMER,
                        ml_mapping_status="mapped",
                    )

        return [
            r
            if r is not None
            else MLPredictionResult(
                model_loaded=self.loaded,
                fallback_mode=True,
                error="Prediction unavailable.",
                disclaimer=ML_DISCLAIMER,
            )
            for r in results
        ]

    def info(self) -> Dict[str, Any]:
        """Return safe model diagnostic summary for /health and /evaluation."""
        return {
            "model_loaded": self.loaded,
            "model_path": str(self.model_path),
            "optimal_threshold": self.optimal_threshold,
            "loaded_at": self.loaded_at.isoformat() if self.loaded_at else None,
            "load_error": self.load_error,
            "freshness_mode": "hybrid_rule_based_with_ml_advisory" if self.loaded else "rule_based_fallback",
            "supported_capability_mappings": TRAINING_CAPABILITY_MAP,
            "unsupported_capability_types": sorted(UNSUPPORTED_CAPABILITY_TYPES),
            "model_metrics": self.model_metrics,
        }


# Singleton instance loaded once during FastAPI lifespan startup
model_service = FreshnessModelService()
