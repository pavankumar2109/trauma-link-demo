"""Hospital recommendation endpoint routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from database import get_db
from models import Incident
from schemas import RecommendRequest, RecommendResponse
from services.matching import recommend_hospitals

router = APIRouter(tags=["Recommendations"])


@router.post("/recommend", response_model=RecommendResponse)
def recommend(payload: RecommendRequest, db: Session = Depends(get_db)) -> RecommendResponse:
    """
    Recommend eligible hospitals for an incident based on:
    1. Configurable prototype capability requirements for the incident category.
    2. Strict deterministic freshness gating (excludes missing, Stale, Expired, Unknown, or unavailable).
    3. Ranking by estimated travel time and data freshness score.

    If no hospital qualifies, clearly reports that no trustworthy match is available.
    """
    incident_id = payload.incident_id
    latitude = payload.latitude
    longitude = payload.longitude
    category = payload.category

    if incident_id is not None:
        incident = db.query(Incident).filter(Incident.id == incident_id).first()
        if not incident:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Incident with id={incident_id} not found.",
            )
        latitude = latitude if latitude is not None else incident.latitude
        longitude = longitude if longitude is not None else incident.longitude
        category = category or incident.category

    if latitude is None or longitude is None or not category:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "Provide either a valid 'incident_id' OR all of 'latitude', 'longitude', and 'category'."
            ),
        )

    return recommend_hospitals(
        db=db,
        latitude=latitude,
        longitude=longitude,
        category=category,
        incident_id=incident_id,
        required_capabilities_override=payload.required_capabilities_override,
        persist=True,
    )
