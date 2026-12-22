"""Incident reporting and retrieval routes."""

from __future__ import annotations

import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from auth import get_optional_user, require_roles
from config import EMERGENCY_DISCLAIMER
from database import get_db
from models import Incident, User
from schemas import IncidentCreate, IncidentResponse
from services.matching import resolve_required_capabilities

router = APIRouter(prefix="/incidents", tags=["Incidents"])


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
        required_capabilities=resolve_required_capabilities(incident.category),
        created_by_id=incident.created_by_id,
        created_at=incident.created_at,
        disclaimer=EMERGENCY_DISCLAIMER,
    )


@router.post("", response_model=IncidentResponse, status_code=status.HTTP_201_CREATED)
def create_incident(
    payload: IncidentCreate,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
) -> IncidentResponse:
    """Create a new trauma incident and resolve its prototype required capabilities."""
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
