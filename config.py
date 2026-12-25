"""Central configuration for TRAUMA-LINK backend."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Dict, List, Tuple

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=False)

ML_ARTIFACTS_DIR = BASE_DIR / "ml_artifacts"
_cfg_logger = logging.getLogger("trauma_link.config")


def _resolve_artifact(filename: str) -> Path:
    """Prefer ml_artifacts/<filename>, falling back to project root."""
    candidate = ML_ARTIFACTS_DIR / filename
    if candidate.exists():
        return candidate
    return BASE_DIR / filename


# Database & Security
def _normalize_database_url(url: str) -> str:
    """Use psycopg 3 for standard PostgreSQL URLs from managed database providers."""
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


_DEFAULT_SQLITE_PATH = (
    Path("/tmp/trauma_link.db") if os.getenv("VERCEL") else (BASE_DIR / "trauma_link.db")
)
DATABASE_URL: str = _normalize_database_url(
    os.getenv("TRAUMA_LINK_DATABASE_URL", f"sqlite:///{_DEFAULT_SQLITE_PATH}")
)
_PLACEHOLDER_SECRETS = {
    "replace-with-a-strong-random-32-byte-secret",
    "trauma-link-dev-secret-change-in-production-2026",
}


def _load_secret_key() -> str:
    raw = os.getenv("TRAUMA_LINK_SECRET_KEY", "").strip()
    if not raw or raw in _PLACEHOLDER_SECRETS:
        raise RuntimeError(
            "TRAUMA_LINK_SECRET_KEY must be set to a strong, non-placeholder secret before starting the application."
        )
    return raw


SECRET_KEY: str = _load_secret_key()
ALGORITHM: str = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("TRAUMA_LINK_TOKEN_EXPIRE_MINUTES", "480"))

# CORS Origins for Frontend Integration
CORS_ORIGINS: List[str] = [
    origin.strip()
    for origin in os.getenv(
        "TRAUMA_LINK_CORS_ORIGINS",
        "http://localhost:3000,http://localhost:5173,http://localhost:5174,"
        "http://127.0.0.1:3000,http://127.0.0.1:5173,http://127.0.0.1:5174",
    ).split(",")
    if origin.strip()
]

# OSRM Road-Network Routing Configuration
OSRM_ENABLED: bool = os.getenv("TRAUMA_LINK_OSRM_ENABLED", "true").strip().lower() in {"1", "true", "yes"}
OSRM_BASE_URL: str = os.getenv("TRAUMA_LINK_OSRM_BASE_URL", "https://router.project-osrm.org").rstrip("/")
OSRM_TIMEOUT_SECONDS: float = float(os.getenv("TRAUMA_LINK_OSRM_TIMEOUT_SECONDS", "5.0"))

# ML Artifact Paths
MODEL_PATH: Path = Path(os.getenv("TRAUMA_LINK_MODEL_PATH", str(_resolve_artifact("freshness_model.joblib"))))
FEATURE_DEFINITIONS_PATH: Path = Path(
    os.getenv("TRAUMA_LINK_FEATURE_DEFS_PATH", str(_resolve_artifact("feature_definitions.json")))
)
MODEL_METADATA_PATH: Path = Path(
    os.getenv("TRAUMA_LINK_MODEL_META_PATH", str(_resolve_artifact("model_metadata.json")))
)

# Prototype Disclaimers
EMERGENCY_DISCLAIMER: str = (
    "PROTOTYPE ONLY — NEVER delay emergency calls or replace 108/112 dispatcher "
    "or qualified clinical judgment. All capability records shown are clearly "
    "labelled demo/self-reported data unless independently verified."
)

ML_DISCLAIMER: str = (
    "SYNTHETIC PROTOTYPE - NOT FOR CLINICAL EVALUATION. "
    "ML staleness predictions are strictly advisory and never independently "
    "mark a hospital capability as available."
)

# Configurable capability-specific expiry thresholds in minutes:
# (current_max_minutes, stale_max_minutes)
#   age <= current_max_minutes  -> "Current"
#   age <= stale_max_minutes    -> "Stale"
#   age >  stale_max_minutes    -> "Expired"
#   missing timestamp           -> "Unknown"
CAPABILITY_FRESHNESS_THRESHOLDS: Dict[str, Tuple[float, float]] = {
    "trauma_bay": (30.0, 90.0),
    "operating_theater": (45.0, 120.0),
    "icu": (60.0, 180.0),
    "icu_bed": (60.0, 180.0),
    "ct_scan": (60.0, 180.0),
    "blood_bank": (120.0, 360.0),
    "burn_unit": (90.0, 240.0),
    "neurosurgery": (60.0, 180.0),
    "cath_lab": (45.0, 120.0),
    "emergency_ventilator": (30.0, 90.0),
    "orthopedics": (90.0, 240.0),
    "default": (60.0, 180.0),
}

# Configurable prototype mappings from incident category -> required capabilities
INCIDENT_CAPABILITY_MAPPINGS: Dict[str, List[str]] = {
    "road_traffic_accident": ["trauma_bay", "ct_scan", "blood_bank"],
    "major_trauma": ["trauma_bay", "operating_theater", "blood_bank"],
    "head_injury": ["trauma_bay", "ct_scan", "neurosurgery"],
    "cardiac_emergency": ["cath_lab", "icu"],
    "stroke": ["ct_scan", "icu"],
    "burn_injury": ["burn_unit", "icu"],
    "penetrating_injury": ["trauma_bay", "operating_theater", "blood_bank"],
    "orthopedic_trauma": ["trauma_bay", "orthopedics"],
    "respiratory_distress": ["emergency_ventilator", "icu"],
}

# Travel estimation (prototype urban average speed in km/h + dispatch buffer)
ESTIMATED_URBAN_SPEED_KMH: float = float(os.getenv("TRAUMA_LINK_AVG_SPEED_KMH", "32.0"))
DISPATCH_BUFFER_MINUTES: float = float(os.getenv("TRAUMA_LINK_DISPATCH_BUFFER_MIN", "3.0"))

# Valid enumerations
VALID_CAPABILITY_STATUSES = {"available", "limited", "unavailable", "unknown"}
VALID_USER_ROLES = {"admin", "hospital_staff", "dispatcher", "viewer"}
VALID_SEVERITIES = {"critical", "high", "moderate", "low"}

# Rate limiting for public incident creation (per client IP)
INCIDENT_RATE_LIMIT_MAX_REQUESTS: int = int(os.getenv("TRAUMA_LINK_INCIDENT_RATE_LIMIT", "30"))
INCIDENT_RATE_LIMIT_WINDOW_SECONDS: int = int(os.getenv("TRAUMA_LINK_INCIDENT_RATE_WINDOW_SECONDS", "60"))
