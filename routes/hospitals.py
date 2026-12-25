"""Hospital registration and capability retrieval routes."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from auth import require_roles
from config import EMERGENCY_DISCLAIMER
from database import get_db
from models import Capability, Hospital, Specialist, User
from schemas import (
    CapabilityResponse,
    HospitalCreate,
    HospitalDetailResponse,
    HospitalSummaryResponse,
    SpecialistResponse,
)
from services.freshness import (
    aggregate_overall_freshness,
    evaluate_capability_freshness,
)

router = APIRouter(prefix="/hospitals", tags=["Hospitals"])


def _build_capability_response(cap: Capability, now: datetime) -> CapabilityResponse:
    detail = evaluate_capability_freshness(cap, now=now)
    return CapabilityResponse(
        id=cap.id,
        hospital_id=cap.hospital_id,
        capability_type=cap.capability_type,
        status=cap.status,
        source=cap.source,
        is_self_reported=cap.is_self_reported,
        last_updated_at=cap.last_updated_at,
        last_updated_by_id=cap.last_updated_by_id,
        previous_status=cap.previous_status,
        previous_status_changes=cap.previous_status_changes,
        historical_checkin_frequency=cap.historical_checkin_frequency,
        notes=cap.notes,
        freshness_state=detail.freshness_state,
        age_minutes=detail.age_minutes,
        confirmed_available=detail.confirmed_available,
        data_label="self-reported" if cap.is_self_reported else "verified",
    )


def _build_hospital_summary(hospital: Hospital, now: datetime) -> HospitalSummaryResponse:
    states = [evaluate_capability_freshness(c, now=now).freshness_state for c in hospital.capabilities]
    return HospitalSummaryResponse(
        id=hospital.id,
        code=hospital.code,
        name=hospital.name,
        address=hospital.address,
        city=hospital.city,
        state=hospital.state,
        latitude=hospital.latitude,
        longitude=hospital.longitude,
        phone=hospital.phone,
        is_demo=hospital.is_demo,
        data_source_note=hospital.data_source_note,
        overall_freshness=aggregate_overall_freshness(states),
        capability_count=len(hospital.capabilities),
        created_at=hospital.created_at,
        updated_at=hospital.updated_at,
    )


@router.post("", response_model=HospitalDetailResponse, status_code=status.HTTP_201_CREATED)
def register_hospital(
    payload: HospitalCreate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
) -> HospitalDetailResponse:
    """Register a new hospital with optional initial capabilities and specialists (admin only)."""
    existing = db.query(Hospital).filter(Hospital.code == payload.code).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Hospital with code '{payload.code}' already exists.",
        )

    now = datetime.now(timezone.utc)
    hospital = Hospital(
        code=payload.code,
        name=payload.name,
        address=payload.address,
        city=payload.city,
        state=payload.state,
        latitude=payload.latitude,
        longitude=payload.longitude,
        phone=payload.phone,
        is_demo=payload.is_demo,
        data_source_note=payload.data_source_note,
    )
    db.add(hospital)
    db.flush()

    seen_caps = set()
    for cap_in in payload.capabilities:
        cap_type = cap_in.capability_type.strip().lower()
        if cap_type in seen_caps:
            continue
        seen_caps.add(cap_type)
        db.add(
            Capability(
                hospital_id=hospital.id,
                capability_type=cap_type,
                status=cap_in.status,
                source=cap_in.source,
                is_self_reported=cap_in.is_self_reported,
                last_updated_at=now if cap_in.status != "unknown" else None,
                notes=cap_in.notes,
                historical_checkin_frequency=cap_in.historical_checkin_frequency,
            )
        )

    for spec_in in payload.specialists:
        db.add(
            Specialist(
                hospital_id=hospital.id,
                specialty=spec_in.specialty.strip().lower(),
                name=spec_in.name,
                on_call_status=spec_in.on_call_status,
                source=spec_in.source,
                is_self_reported=spec_in.is_self_reported,
                last_updated_at=now if spec_in.on_call_status != "unknown" else None,
                notes=spec_in.notes,
            )
        )

    db.commit()
    hospital = (
        db.query(Hospital)
        .options(joinedload(Hospital.capabilities), joinedload(Hospital.specialists))
        .filter(Hospital.id == hospital.id)
        .first()
    )
    return _build_hospital_detail(hospital, now)


def _build_hospital_detail(hospital: Hospital, now: datetime) -> HospitalDetailResponse:
    summary = _build_hospital_summary(hospital, now)
    caps = [_build_capability_response(c, now) for c in hospital.capabilities]
    specs = [SpecialistResponse.model_validate(s) for s in hospital.specialists]
    return HospitalDetailResponse(
        **summary.model_dump(),
        capabilities=caps,
        specialists=specs,
        disclaimer=EMERGENCY_DISCLAIMER,
    )


from services.routing import haversine_km

@router.get("", response_model=List[HospitalSummaryResponse])
def list_hospitals(
    city: Optional[str] = Query(default=None, description="Optional case-insensitive city filter"),
    near_lat: Optional[float] = Query(default=None, ge=-90.0, le=90.0, description="Optional origin latitude for proximity/range filtering"),
    near_lon: Optional[float] = Query(default=None, ge=-180.0, le=180.0, description="Optional origin longitude for proximity/range filtering"),
    radius_km: Optional[float] = Query(default=None, gt=0.0, le=5000.0, description="Optional maximum straight-line radius in km (requires near_lat & near_lon)"),
    limit: int = Query(default=100, ge=1, le=500, description="Maximum number of hospitals to return"),
    offset: int = Query(default=0, ge=0, description="Number of hospitals to skip"),
    db: Session = Depends(get_db),
) -> List[HospitalSummaryResponse]:
    """Retrieve registered hospitals with their conservative overall freshness state."""
    now = datetime.now(timezone.utc)
    query = db.query(Hospital).options(joinedload(Hospital.capabilities))
    if city:
        query = query.filter(Hospital.city.ilike(f"%{city.strip()}%"))

    if near_lat is not None and near_lon is not None:
        hospitals = query.order_by(Hospital.id.asc()).all()
        with_dist = [
            (haversine_km(near_lat, near_lon, h.latitude, h.longitude), h)
            for h in hospitals
        ]
        if radius_km is not None:
            with_dist = [(d, h) for d, h in with_dist if d <= radius_km]
        with_dist.sort(key=lambda pair: (pair[0], pair[1].id))
        paged = [h for _, h in with_dist[offset : offset + limit]]
        return [_build_hospital_summary(h, now) for h in paged]

    hospitals = query.order_by(Hospital.id.asc()).offset(offset).limit(limit).all()
    return [_build_hospital_summary(h, now) for h in hospitals]


@router.get("/{hospital_id}", response_model=HospitalDetailResponse)
def get_hospital(hospital_id: int, db: Session = Depends(get_db)) -> HospitalDetailResponse:
    """Retrieve full hospital details, capability freshness, and specialists."""
    now = datetime.now(timezone.utc)
    hospital = (
        db.query(Hospital)
        .options(joinedload(Hospital.capabilities), joinedload(Hospital.specialists))
        .filter(Hospital.id == hospital_id)
        .first()
    )
    if not hospital:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Hospital with id={hospital_id} not found.",
        )
    return _build_hospital_detail(hospital, now)
