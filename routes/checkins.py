"""Authorized hospital staff check-in routes for updating capability status."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from auth import require_roles
from config import EMERGENCY_DISCLAIMER
from database import get_db
from models import Capability, Hospital, StaffCheckIn, User
from schemas import StaffCheckInCreate, StaffCheckInResponse
from services.freshness import compute_freshness_state, evaluate_capability_freshness
from services.predictor import model_service

router = APIRouter(prefix="/checkins", tags=["Staff Check-Ins"])


def compute_rolling_24h_frequency(
    db: Session,
    hospital_id: int,
    capability_type: str,
    now: datetime,
) -> float:
    """Compute actual rolling 24-hour check-in count for (hospital_id, capability_type)."""
    window_start = now - timedelta(hours=24)
    count = (
        db.query(StaffCheckIn.id)
        .filter(
            StaffCheckIn.hospital_id == hospital_id,
            StaffCheckIn.capability_type == capability_type,
            StaffCheckIn.created_at >= window_start,
        )
        .count()
    )
    return float(count)


@router.post("", response_model=StaffCheckInResponse, status_code=status.HTTP_201_CREATED)
def submit_staff_checkin(
    payload: StaffCheckInCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("hospital_staff", "admin")),
) -> StaffCheckInResponse:
    """
    Allow authorized hospital staff (or admin) to report a capability status update.

    Records updater identity, source, and timestamp.
    Clearly marks staff-reported updates as self-reported.
    Attaches advisory-only ML staleness prediction without altering deterministic status.
    """
    hospital = db.query(Hospital).filter(Hospital.id == payload.hospital_id).first()
    if not hospital:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Hospital with id={payload.hospital_id} not found.",
        )

    # Enforce hospital-level authorization for hospital_staff
    if current_user.role == "hospital_staff":
        if current_user.hospital_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Staff user '{current_user.username}' is not assigned to any hospital "
                    "and cannot submit check-ins."
                ),
            )
        if current_user.hospital_id != payload.hospital_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Staff user '{current_user.username}' is only authorized to update "
                    f"hospital_id={current_user.hospital_id}, not hospital_id={payload.hospital_id}."
                ),
            )

    now = datetime.now(timezone.utc)
    cap_type = payload.capability_type.strip().lower()
    source_norm = payload.source.strip().lower() if payload.source else "staff_self_reported"
    is_self_reported = source_norm != "verified_audit" or current_user.role == "hospital_staff"

    capability = (
        db.query(Capability)
        .filter(Capability.hospital_id == hospital.id, Capability.capability_type == cap_type)
        .first()
    )

    previous_status: Optional[str] = None
    minutes_since_prev: float = 0.0
    prev_changes = 0
    # Accurate rolling 24-hour check-in count BEFORE adding this check-in
    prior_24h_count = compute_rolling_24h_frequency(db, hospital.id, cap_type, now)
    hist_freq = prior_24h_count

    if capability is None:
        capability = Capability(
            hospital_id=hospital.id,
            capability_type=cap_type,
            status=payload.reported_status,
            source=source_norm,
            is_self_reported=is_self_reported,
            last_updated_at=now,
            last_updated_by_id=current_user.id,
            previous_status=None,
            previous_status_changes=0,
            historical_checkin_frequency=prior_24h_count + 1.0,
            notes=payload.notes,
        )
        db.add(capability)
        db.flush()
    else:
        previous_status = capability.status
        _, age_opt, _, _ = compute_freshness_state(cap_type, capability.last_updated_at, now=now)
        minutes_since_prev = float(age_opt or 0.0)
        prev_changes = capability.previous_status_changes

        # Update audit fields on Capability using true rolling 24-hour frequency
        capability.previous_status = previous_status
        if previous_status != payload.reported_status:
            capability.previous_status_changes += 1
        capability.historical_checkin_frequency = prior_24h_count + 1.0
        capability.status = payload.reported_status
        capability.source = source_norm
        capability.is_self_reported = is_self_reported
        capability.last_updated_at = now
        capability.last_updated_by_id = current_user.id
        capability.notes = payload.notes

    # Advisory ML prediction strictly using exact training feature names & types
    ml_advisory = model_service.predict_for_capability(
        capability_type=cap_type,
        previous_status=previous_status or payload.reported_status,
        minutes_since_update=minutes_since_prev,
        previous_status_changes=prev_changes,
        historical_checkin_frequency=hist_freq,
        reference_time=now,
    )

    checkin = StaffCheckIn(
        hospital_id=hospital.id,
        capability_id=capability.id,
        capability_type=cap_type,
        reported_by_id=current_user.id,
        reported_by_name=current_user.full_name,
        previous_status=previous_status,
        reported_status=payload.reported_status,
        source=source_norm,
        is_self_reported=is_self_reported,
        notes=payload.notes,
        ml_predicted_probability=ml_advisory.predicted_probability,
        ml_predicted_class=ml_advisory.predicted_class,
        ml_threshold=ml_advisory.applied_decision_threshold,
    )
    try:
        db.add(checkin)
        db.commit()
        db.refresh(checkin)
        db.refresh(capability)
    except Exception:
        db.rollback()
        raise

    freshness_detail = evaluate_capability_freshness(capability, now=now, ml_advisory=ml_advisory)

    return StaffCheckInResponse(
        id=checkin.id,
        hospital_id=checkin.hospital_id,
        capability_id=checkin.capability_id,
        capability_type=checkin.capability_type,
        reported_by_id=checkin.reported_by_id,
        reported_by_name=checkin.reported_by_name,
        previous_status=checkin.previous_status,
        reported_status=checkin.reported_status,
        source=checkin.source,
        is_self_reported=checkin.is_self_reported,
        data_label="self-reported" if checkin.is_self_reported else "verified",
        notes=checkin.notes,
        freshness_state=freshness_detail.freshness_state,
        ml_staleness_advisory=ml_advisory,
        created_at=checkin.created_at,
        disclaimer=EMERGENCY_DISCLAIMER,
    )


@router.get("", response_model=List[StaffCheckInResponse])
def list_checkins(
    hospital_id: Optional[int] = Query(default=None, gt=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("hospital_staff", "dispatcher", "admin")),
) -> List[StaffCheckInResponse]:
    """List recent staff check-in audit records (authenticated staff/dispatcher/admin)."""
    now = datetime.now(timezone.utc)
    query = db.query(StaffCheckIn)
    if current_user.role == "hospital_staff":
        if current_user.hospital_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Staff user '{current_user.username}' is not assigned to any hospital "
                    "and cannot view check-ins."
                ),
            )
        query = query.filter(StaffCheckIn.hospital_id == current_user.hospital_id)
    elif hospital_id is not None:
        query = query.filter(StaffCheckIn.hospital_id == hospital_id)
    rows = query.order_by(StaffCheckIn.created_at.desc()).limit(limit).all()

    responses: List[StaffCheckInResponse] = []
    for r in rows:
        state, _, _, _ = compute_freshness_state(r.capability_type, r.created_at, now=now)
        responses.append(
            StaffCheckInResponse(
                id=r.id,
                hospital_id=r.hospital_id,
                capability_id=r.capability_id,
                capability_type=r.capability_type,
                reported_by_id=r.reported_by_id,
                reported_by_name=r.reported_by_name,
                previous_status=r.previous_status,
                reported_status=r.reported_status,
                source=r.source,
                is_self_reported=r.is_self_reported,
                data_label="self-reported" if r.is_self_reported else "verified",
                notes=r.notes,
                freshness_state=state,
                ml_staleness_advisory=None,
                created_at=r.created_at,
                disclaimer=EMERGENCY_DISCLAIMER,
            )
        )
    return responses
