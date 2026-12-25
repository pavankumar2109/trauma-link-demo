"""Hospital recommendation endpoint routes."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from auth import get_optional_user
from database import get_db
from models import Incident, User
from schemas import RecommendRequest, RecommendResponse
from services.matching import recommend_hospitals

router = APIRouter(tags=["Recommendations"])

_INCIDENT_READ_ROLES = {"dispatcher", "admin"}


@router.post("/recommend", response_model=RecommendResponse)
def recommend(
    payload: RecommendRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
) -> RecommendResponse:
    """
    Recommend eligible hospitals for an incident based on:
    1. Configurable prototype capability requirements for the incident category.
    2. Strict deterministic freshness gating (excludes missing, Stale, Expired, Unknown, or unavailable).
    3. Ranking by estimated travel time and data freshness score.

    Only dispatcher and admin users may load stored incident data by incident_id.
    Anonymous or non-privileged users must provide latitude, longitude, and category,
    and anonymous requests never persist recommendation records against an existing incident.

    If no hospital qualifies, clearly reports that no trustworthy match is available.
    """
    incident_id = payload.incident_id
    latitude = payload.latitude
    longitude = payload.longitude
    category = payload.category
    can_access_incident = current_user is not None and current_user.role in _INCIDENT_READ_ROLES
    persist = False

    if incident_id is not None:
        if not can_access_incident:
            if latitude is None or longitude is None or not category:
                if current_user is None:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail=(
                            "Authentication as dispatcher or admin is required to load stored "
                            "incident data by 'incident_id'. Provide 'latitude', 'longitude', and 'category'."
                        ),
                        headers={"WWW-Authenticate": "Bearer"},
                    )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=(
                        "Only dispatcher or admin users may load stored incident data by 'incident_id'. "
                        "Provide 'latitude', 'longitude', and 'category'."
                    ),
                )
            # Non-privileged callers providing explicit coordinates may still receive advisory
            # recommendations, but must never persist records against an existing incident.
            incident_id = None
        else:
            incident = db.query(Incident).filter(Incident.id == incident_id).first()
            if not incident:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Incident with id={incident_id} not found.",
                )
            latitude = latitude if latitude is not None else incident.latitude
            longitude = longitude if longitude is not None else incident.longitude
            category = category or incident.category
            persist = True

    if latitude is None or longitude is None or not category:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "Provide either a valid 'incident_id' (dispatcher/admin only) OR all of "
                "'latitude', 'longitude', and 'category'."
            ),
        )

    return recommend_hospitals(
        db=db,
        latitude=latitude,
        longitude=longitude,
        category=category,
        incident_id=incident_id,
        required_capabilities_override=payload.required_capabilities_override,
        max_distance_km=payload.max_distance_km,
        max_results=payload.max_results,
        persist=persist,
    )
