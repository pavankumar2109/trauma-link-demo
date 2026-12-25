"""Hospital recommendation engine combining deterministic freshness and OSRM routing."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session, joinedload

from config import (
    EMERGENCY_DISCLAIMER,
    INCIDENT_CAPABILITY_MAPPINGS,
)
from models import Capability, Hospital, Incident, Recommendation
from schemas import (
    CapabilityFreshnessDetail,
    ExcludedHospitalItem,
    HospitalRecommendationItem,
    RecommendResponse,
)
from services.freshness import (
    aggregate_overall_freshness,
    build_missing_capability_detail,
    evaluate_capability_freshness,
    freshness_numeric_score,
)
from services.predictor import model_service
from services.routing import (
    compute_route,
    compute_routes_batch,
    estimate_fallback_minutes,
    haversine_km,
)


def resolve_required_capabilities(
    category: str,
    override: Optional[List[str]] = None,
) -> List[str]:
    """Resolve required capabilities for an incident category via configurable prototype mappings."""
    if override:
        cleaned = [c.strip().lower() for c in override if c and c.strip()]
        if cleaned:
            return cleaned
    key = category.strip().lower().replace(" ", "_")
    if key in INCIDENT_CAPABILITY_MAPPINGS:
        return list(INCIDENT_CAPABILITY_MAPPINGS[key])
    # Conservative default for unmapped trauma categories
    return ["trauma_bay"]


def estimate_travel_minutes(distance_km: float) -> float:
    """Backward-compatible wrapper for straight-line fallback travel estimate."""
    return estimate_fallback_minutes(distance_km)


def _compute_composite_score(travel_minutes: float, freshness_score: float) -> float:
    """
    Lower travel time and higher freshness produce a higher composite score in [0, 1].
    Weights: 65% travel proximity, 35% data freshness.
    """
    travel_score = 1.0 / (1.0 + max(0.0, travel_minutes) / 15.0)
    return round(0.65 * travel_score + 0.35 * freshness_score, 4)


def recommend_hospitals(
    db: Session,
    latitude: float,
    longitude: float,
    category: str,
    incident_id: Optional[int] = None,
    required_capabilities_override: Optional[List[str]] = None,
    max_distance_km: Optional[float] = None,
    max_results: Optional[int] = None,
    persist: bool = True,
) -> RecommendResponse:
    """
    Evaluate all registered hospitals for an incident and return ranked trustworthy matches.

    Strict exclusion policy:
    Any hospital with missing, Stale, Expired, Unknown, or non-'available' status
    for ANY required capability is EXCLUDED.
    If no hospital qualifies, returns match_found=False with a clear refusal message.
    """
    now = datetime.now(timezone.utc)
    normalized_category = category.strip().lower().replace(" ", "_")
    required_caps = resolve_required_capabilities(normalized_category, required_capabilities_override)
    if not required_caps:
        raise ValueError("Cannot run hospital matching with zero required capabilities.")

    hospitals = db.query(Hospital).options(joinedload(Hospital.capabilities)).all()

    eligible_candidates: List[Tuple[Hospital, List[Tuple[Capability, CapabilityFreshnessDetail]], List[float]]] = []
    excluded: List[ExcludedHospitalItem] = []

    for hospital in hospitals:
        if max_distance_km is not None:
            straight_km = haversine_km(latitude, longitude, hospital.latitude, hospital.longitude)
            if straight_km > max_distance_km:
                excluded.append(
                    ExcludedHospitalItem(
                        hospital_id=hospital.id,
                        hospital_code=hospital.code,
                        hospital_name=hospital.name,
                        exclusion_reasons=[
                            f"Outside maximum search range of {max_distance_km:.1f} km "
                            f"(straight-line distance: {straight_km:.1f} km)."
                        ],
                    )
                )
                continue

        cap_map: Dict[str, Capability] = {
            c.capability_type.strip().lower(): c for c in hospital.capabilities
        }
        exclusion_reasons: List[str] = []
        matched_pairs: List[Tuple[Capability, CapabilityFreshnessDetail]] = []
        cap_scores: List[float] = []

        for req_cap in required_caps:
            cap_obj = cap_map.get(req_cap)
            if cap_obj is None:
                detail = build_missing_capability_detail(req_cap)
                exclusion_reasons.append(detail.reason)
                continue

            # Evaluate deterministic freshness FIRST
            temp_detail = evaluate_capability_freshness(cap_obj, now=now)

            if not temp_detail.confirmed_available:
                exclusion_reasons.append(
                    f"Capability '{req_cap}' excluded ({temp_detail.freshness_state}, "
                    f"reported '{temp_detail.reported_status}'): {temp_detail.reason}"
                )
            else:
                matched_pairs.append((cap_obj, temp_detail))
                cap_scores.append(
                    freshness_numeric_score(
                        temp_detail.freshness_state,
                        temp_detail.age_minutes,
                        temp_detail.current_threshold_minutes,
                    )
                )

        if exclusion_reasons:
            excluded.append(
                ExcludedHospitalItem(
                    hospital_id=hospital.id,
                    hospital_code=hospital.code,
                    hospital_name=hospital.name,
                    exclusion_reasons=exclusion_reasons,
                )
            )
            continue

        eligible_candidates.append((hospital, matched_pairs, cap_scores))

    # Batch-predict ML advisories for all eligible capabilities in ONE vectorized model call
    batch_ml_inputs: List[Dict[str, object]] = []
    for _h, matched_pairs, _scores in eligible_candidates:
        for cap_obj, temp_detail in matched_pairs:
            batch_ml_inputs.append(
                {
                    "capability_type": cap_obj.capability_type,
                    "previous_status": cap_obj.previous_status or cap_obj.status,
                    "minutes_since_update": temp_detail.age_minutes,
                    "previous_status_changes": cap_obj.previous_status_changes,
                    "historical_checkin_frequency": cap_obj.historical_checkin_frequency,
                }
            )
    batch_ml_results = model_service.predict_for_capabilities_batch(batch_ml_inputs, reference_time=now)

    # Only call OSRM routing for ELIGIBLE hospitals, concurrently with a shared HTTP client
    routes = compute_routes_batch(
        origin_lat=latitude,
        origin_lon=longitude,
        destinations=[(h.latitude, h.longitude) for h, _, _ in eligible_candidates],
    )

    eligible: List[Tuple[Hospital, HospitalRecommendationItem]] = []
    ml_cursor = 0
    for (hospital, matched_pairs, cap_scores), route in zip(eligible_candidates, routes):
        matched_details: List[CapabilityFreshnessDetail] = []
        for _cap_obj, temp_detail in matched_pairs:
            ml_advisory = batch_ml_results[ml_cursor]
            ml_cursor += 1
            matched_details.append(temp_detail.model_copy(update={"ml_staleness_advisory": ml_advisory}))

        avg_freshness_score = round(sum(cap_scores) / len(cap_scores), 4) if cap_scores else 0.0
        composite_score = _compute_composite_score(route.estimated_travel_minutes, avg_freshness_score)
        overall_freshness = aggregate_overall_freshness(d.freshness_state for d in matched_details)
        any_self_reported = any(d.is_self_reported for d in matched_details)

        reasons: List[str] = [
            f"All {len(required_caps)} required capabilities ({', '.join(required_caps)}) are Current and reported 'available'.",
            route.routing_note,
            f"Data freshness score: {avg_freshness_score:.2f} (overall state: {overall_freshness}).",
        ]
        if any_self_reported:
            reasons.append("Includes staff self-reported capability data — confirm with hospital/108/112 dispatch.")
        if hospital.is_demo:
            reasons.append("DEMO hospital record — prototype testing data only.")

        eligible.append(
            (
                hospital,
                HospitalRecommendationItem(
                    rank=0,  # assigned after sorting
                    hospital_id=hospital.id,
                    hospital_code=hospital.code,
                    hospital_name=hospital.name,
                    city=hospital.city,
                    is_demo=hospital.is_demo,
                    is_self_reported=any_self_reported,
                    distance_km=route.road_distance_km,  # Never populated from straight-line distance
                    road_distance_km=route.road_distance_km,
                    straight_line_distance_km=route.straight_line_distance_km,
                    routing_source=route.routing_source,
                    routing_note=route.routing_note,
                    estimated_travel_minutes=route.estimated_travel_minutes,
                    freshness_score=avg_freshness_score,
                    composite_score=composite_score,
                    overall_freshness=overall_freshness,
                    matched_capabilities=matched_details,
                    reasons=reasons,
                ),
            )
        )

    # Rank eligible hospitals: highest composite score first, tie-break by lowest travel time
    eligible.sort(key=lambda pair: (-pair[1].composite_score, pair[1].estimated_travel_minutes))
    total_eligible_count = len(eligible)
    limited_eligible = eligible[:max_results] if max_results is not None else eligible
    ranked_items: List[HospitalRecommendationItem] = []
    for idx, (_hospital, item) in enumerate(limited_eligible, start=1):
        ranked_items.append(item.model_copy(update={"rank": idx}))

    match_found = len(ranked_items) > 0
    if match_found:
        count_note = (
            f"Showing top {len(ranked_items)} of {total_eligible_count} eligible hospital(s)"
            if max_results is not None and total_eligible_count > len(ranked_items)
            else f"Found {len(ranked_items)} eligible hospital(s)"
        )
        message = (
            f"{count_note} with Current confirmed availability "
            f"for '{normalized_category}'. {len(excluded)} hospital(s) excluded."
        )
    else:
        message = (
            f"No trustworthy match is available for '{normalized_category}'. "
            f"All {len(excluded)} hospital(s) had missing, stale, expired, unknown, or unavailable "
            f"required capability records ({', '.join(required_caps)}). "
            "Do NOT delay emergency care — call 108/112 immediately."
        )

    # Optionally persist audit trail in Recommendations table when linked to an Incident
    if persist and incident_id is not None:
        incident_exists = db.query(Incident.id).filter(Incident.id == incident_id).first()
        if incident_exists:
            if ranked_items:
                for item in ranked_items:
                    db.add(
                        Recommendation(
                            incident_id=incident_id,
                            hospital_id=item.hospital_id,
                            matched=True,
                            rank=item.rank,
                            estimated_travel_minutes=item.estimated_travel_minutes,
                            distance_km=item.road_distance_km,
                            road_distance_km=item.road_distance_km,
                            straight_line_distance_km=item.straight_line_distance_km,
                            routing_source=item.routing_source,
                            freshness_score=item.freshness_score,
                            composite_score=item.composite_score,
                            reasons_json=json.dumps(item.reasons),
                            disclaimer=EMERGENCY_DISCLAIMER,
                        )
                    )
            else:
                db.add(
                    Recommendation(
                        incident_id=incident_id,
                        hospital_id=None,
                        matched=False,
                        rank=None,
                        estimated_travel_minutes=None,
                        distance_km=None,
                        road_distance_km=None,
                        straight_line_distance_km=None,
                        routing_source=None,
                        freshness_score=None,
                        composite_score=None,
                        reasons_json=json.dumps([message]),
                        disclaimer=EMERGENCY_DISCLAIMER,
                    )
                )
            db.commit()

    return RecommendResponse(
        match_found=match_found,
        message=message,
        incident_id=incident_id,
        category=normalized_category,
        required_capabilities=required_caps,
        recommendations=ranked_items,
        excluded_hospitals=excluded,
        emergency_guidance=(
            "Call 108/112 immediately for emergency dispatch. This prototype provides "
            "decision-support ranking only and never replaces dispatcher or clinical judgment."
        ),
        disclaimer=EMERGENCY_DISCLAIMER,
        generated_at=now,
    )
