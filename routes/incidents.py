"""Incident reporting and retrieval routes."""

from __future__ import annotations

from collections import defaultdict, deque
from datetime import datetime, timezone
import threading
import time
from typing import Deque, Dict, List, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session, joinedload

from auth import get_optional_user, require_roles
from config import (
    EMERGENCY_DISCLAIMER,
    INCIDENT_RATE_LIMIT_MAX_REQUESTS,
    INCIDENT_RATE_LIMIT_WINDOW_SECONDS,
)
from database import get_db
from models import Incident, IncidentStatusEvent, User
from schemas import (
    IncidentCreate,
    IncidentResponse,
    IncidentStatusEventResponse,
    IncidentStatusUpdate,
)
from services.matching import resolve_required_capabilities

router = APIRouter(prefix="/incidents", tags=["Incidents"])

_rate_limit_lock = threading.Lock()
_incident_request_timestamps: Dict[str, Deque[float]] = defaultdict(deque)


def _enforce_incident_rate_limit(request: Request) -> None:
    """Enforce a per-client-IP sliding-window rate limit on incident creation."""
    limit = INCIDENT_RATE_LIMIT_MAX_REQUESTS
    window = INCIDENT_RATE_LIMIT_WINDOW_SECONDS
    if limit <= 0 or window <= 0:
        return

    forwarded_for = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    client_ip = forwarded_for or (request.client.host if request.client else "unknown")
    now = time.monotonic()
    cutoff = now - window

    with _rate_limit_lock:
        timestamps = _incident_request_timestamps[client_ip]
        while timestamps and timestamps[0] <= cutoff:
            timestamps.popleft()
        if len(timestamps) >= limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many incident submissions. Please wait before submitting again.",
                headers={"Retry-After": str(window)},
            )
        timestamps.append(now)


_ALLOWED_STATUS_TRANSITIONS = {
    "open": {"contacted", "cancelled"},
    "contacted": {"en_route", "closed", "cancelled"},
    "en_route": {"arrived", "closed", "cancelled"},
    "arrived": {"closed"},
    "closed": set(),
    "cancelled": set(),
}


def _to_response(incident: Incident) -> IncidentResponse:
    return IncidentResponse(
        id=incident.id,
        incident_code=incident.incident_code,
        category=incident.category,
        severity=incident.severity,
        latitude=incident.latitude,
        longitude=incident.longitude,
        location_description=incident.location_description,
        notes=incident.notes,
        status=incident.status,
        status_updated_at=incident.status_updated_at,
        required_capabilities=resolve_required_capabilities(incident.category),
        created_by_id=incident.created_by_id,
        created_at=incident.created_at,
        disclaimer=EMERGENCY_DISCLAIMER,
    )


@router.post("", response_model=IncidentResponse, status_code=status.HTTP_201_CREATED)
def create_incident(
    payload: IncidentCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
) -> IncidentResponse:
    """Create a new trauma incident and resolve its prototype required capabilities."""
    _enforce_incident_rate_limit(request)
    incident = Incident(
        incident_code=f"INC-{uuid.uuid4().hex[:8].upper()}",
        category=payload.category,
        severity=payload.severity,
        latitude=payload.latitude,
        longitude=payload.longitude,
        location_description=payload.location_description,
        notes=payload.notes,
        created_by_id=current_user.id if current_user else None,
    )
    db.add(incident)
    db.flush()
    db.add(
        IncidentStatusEvent(
            incident_id=incident.id,
            previous_status=None,
            new_status=incident.status,
            changed_by_id=current_user.id if current_user else None,
            note="Incident created.",
        )
    )
    db.commit()
    db.refresh(incident)
    return _to_response(incident)


@router.get("", response_model=List[IncidentResponse])
def list_incidents(
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_roles("dispatcher", "admin")),
) -> List[IncidentResponse]:
    """List recorded incidents ordered newest first (dispatcher/admin only)."""
    incidents = db.query(Incident).order_by(Incident.created_at.desc()).limit(100).all()
    return [_to_response(i) for i in incidents]


@router.get("/{incident_id}", response_model=IncidentResponse)
def get_incident(
    incident_id: int,
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_roles("dispatcher", "admin")),
) -> IncidentResponse:
    """Retrieve a single incident by ID (dispatcher/admin only)."""
    incident = db.query(Incident).filter(Incident.id == incident_id).first()
    if not incident:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Incident with id={incident_id} not found.",
        )
    return _to_response(incident)


@router.patch("/{incident_id}/status", response_model=IncidentResponse)
def update_incident_status(
    incident_id: int,
    payload: IncidentStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("dispatcher", "admin")),
) -> IncidentResponse:
    """Record a dispatcher-managed incident status transition; does not contact services."""
    incident = db.query(Incident).filter(Incident.id == incident_id).first()
    if not incident:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Incident with id={incident_id} not found.",
        )
    if payload.status not in _ALLOWED_STATUS_TRANSITIONS[incident.status]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot change incident status from '{incident.status}' to '{payload.status}'.",
        )

    previous_status = incident.status
    now = datetime.now(timezone.utc)
    incident.status = payload.status
    incident.status_updated_at = now
    db.add(
        IncidentStatusEvent(
            incident_id=incident.id,
            previous_status=previous_status,
            new_status=payload.status,
            changed_by_id=current_user.id,
            note=payload.note,
        )
    )
    db.commit()
    db.refresh(incident)
    return _to_response(incident)


@router.get("/{incident_id}/timeline", response_model=List[IncidentStatusEventResponse])
def get_incident_timeline(
    incident_id: int,
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_roles("dispatcher", "admin")),
) -> List[IncidentStatusEventResponse]:
    """Return audit events for a stored incident (dispatcher/admin only)."""
    exists = db.query(Incident.id).filter(Incident.id == incident_id).first()
    if not exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Incident with id={incident_id} not found.",
        )
    events = (
        db.query(IncidentStatusEvent)
        .filter(IncidentStatusEvent.incident_id == incident_id)
        .order_by(IncidentStatusEvent.created_at.asc(), IncidentStatusEvent.id.asc())
        .all()
    )
    return [IncidentStatusEventResponse.model_validate(event) for event in events]
