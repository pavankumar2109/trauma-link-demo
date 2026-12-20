"""Deterministic rule-based freshness engine for hospital capabilities."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional, Tuple

from config import CAPABILITY_FRESHNESS_THRESHOLDS
from models import Capability
from schemas import CapabilityFreshnessDetail, FreshnessState, MLPredictionResult


def get_thresholds(capability_type: str) -> Tuple[float, float]:
    """Return (current_max_minutes, stale_max_minutes) for a capability type."""
    key = capability_type.strip().lower()
    return CAPABILITY_FRESHNESS_THRESHOLDS.get(key, CAPABILITY_FRESHNESS_THRESHOLDS["default"])


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize naive or aware datetime to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_freshness_state(
    capability_type: str,
    last_updated_at: Optional[datetime],
    now: Optional[datetime] = None,
) -> Tuple[FreshnessState, Optional[float], float, float]:
    """
    Compute deterministic freshness state from last_updated_at.

    Returns:
        (freshness_state, age_minutes, current_threshold_minutes, stale_threshold_minutes)
    """
    current_max, stale_max = get_thresholds(capability_type)
    if last_updated_at is None:
        return ("Unknown", None, current_max, stale_max)

    ref_now = _ensure_utc(now or datetime.now(timezone.utc))
    updated_utc = _ensure_utc(last_updated_at)
    age_minutes = max(0.0, (ref_now - updated_utc).total_seconds() / 60.0)

    if age_minutes <= current_max:
        state: FreshnessState = "Current"
    elif age_minutes <= stale_max:
        state = "Stale"
    else:
        state = "Expired"

    return (state, round(age_minutes, 2), current_max, stale_max)


def evaluate_capability_freshness(
    capability: Capability,
    now: Optional[datetime] = None,
    ml_advisory: Optional[MLPredictionResult] = None,
) -> CapabilityFreshnessDetail:
    """
    Evaluate a Capability ORM row into a detailed freshness assessment.

    SAFETY INVARIANT:
    Missing, Unknown, Stale, or Expired capability records NEVER count as
    confirmed availability, regardless of any ML prediction.
    """
    state, age_minutes, current_max, stale_max = compute_freshness_state(
        capability.capability_type,
        capability.last_updated_at,
        now=now,
    )
    reported_status = (capability.status or "unknown").strip().lower()
    confirmed_available = state == "Current" and reported_status == "available"

    if state == "Unknown":
        reason = (
            f"No timestamped update available for '{capability.capability_type}'; "
            "cannot be counted as confirmed availability."
        )
    elif state == "Expired":
        reason = (
            f"Last update for '{capability.capability_type}' is {age_minutes:.1f} min old "
            f"(exceeds expiry threshold of {stale_max:.0f} min); treated as unconfirmed."
        )
    elif state == "Stale":
        reason = (
            f"Last update for '{capability.capability_type}' is {age_minutes:.1f} min old "
            f"(exceeds current threshold of {current_max:.0f} min); requires re-verification."
        )
    elif reported_status != "available":
        reason = (
            f"Current record ({age_minutes:.1f} min old) reports status '{reported_status}', "
            "not 'available'."
        )
    else:
        label = "self-reported" if capability.is_self_reported else "verified"
        reason = (
            f"Current {label} status 'available' updated {age_minutes:.1f} min ago "
            f"(within {current_max:.0f} min threshold)."
        )

    return CapabilityFreshnessDetail(
        capability_id=capability.id,
        capability_type=capability.capability_type,
        reported_status=reported_status,
        freshness_state=state,
        confirmed_available=confirmed_available,
        age_minutes=age_minutes,
        current_threshold_minutes=current_max,
        stale_threshold_minutes=stale_max,
        last_updated_at=capability.last_updated_at,
        source=capability.source,
        is_self_reported=capability.is_self_reported,
        reason=reason,
        ml_staleness_advisory=ml_advisory,
    )


def build_missing_capability_detail(capability_type: str) -> CapabilityFreshnessDetail:
    """Create a deterministic Unknown freshness detail for a missing capability."""
    current_max, stale_max = get_thresholds(capability_type)
    return CapabilityFreshnessDetail(
        capability_id=None,
        capability_type=capability_type,
        reported_status="unknown",
        freshness_state="Unknown",
        confirmed_available=False,
        age_minutes=None,
        current_threshold_minutes=current_max,
        stale_threshold_minutes=stale_max,
        last_updated_at=None,
        source="missing",
        is_self_reported=False,
        reason=f"Required capability '{capability_type}' is missing from hospital record.",
        ml_staleness_advisory=None,
    )


def aggregate_overall_freshness(states: Iterable[FreshnessState]) -> FreshnessState:
    """
    Compute the conservative overall freshness across multiple capabilities.
    Priority (worst wins): Unknown -> Expired -> Stale -> Current
    """
    state_list: List[FreshnessState] = list(states)
    if not state_list:
        return "Unknown"
    if "Unknown" in state_list:
        return "Unknown"
    if "Expired" in state_list:
        return "Expired"
    if "Stale" in state_list:
        return "Stale"
    return "Current"


def freshness_numeric_score(state: FreshnessState, age_minutes: Optional[float], current_max: float) -> float:
    """
    Return a [0.0, 1.0] freshness score for ranking eligible hospitals.
    Only Current records score meaningfully high; Stale/Expired/Unknown score near zero.
    """
    if state != "Current" or age_minutes is None or current_max <= 0:
        return 0.0
    # 1.0 when freshly updated, decaying smoothly to 0.5 at current_max threshold
    ratio = min(1.0, max(0.0, age_minutes / current_max))
    return round(1.0 - 0.5 * ratio, 4)


def get_thresholds_dict() -> Dict[str, Dict[str, float]]:
    """Return configured thresholds in a JSON-serializable format."""
    return {
        cap: {"current_max_minutes": vals[0], "stale_max_minutes": vals[1]}
        for cap, vals in CAPABILITY_FRESHNESS_THRESHOLDS.items()
    }
