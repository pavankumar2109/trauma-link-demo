"""Main FastAPI application entry point for TRAUMA-LINK backend."""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import AsyncGenerator

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import text
from sqlalchemy.orm import Session, joinedload

from auth import (
    authenticate_user,
    create_access_token,
    get_current_user,
    get_optional_user,
    hash_password,
)
from config import (
    CORS_ORIGINS,
    EMERGENCY_DISCLAIMER,
    INCIDENT_CAPABILITY_MAPPINGS,
    OSRM_BASE_URL,
    OSRM_ENABLED,
)
from database import get_db, init_db
from models import Capability, Hospital, Incident, Recommendation, StaffCheckIn, User
from routes import checkins, hospitals, incidents, recommendations
from schemas import (
    EvaluationResponse,
    HealthResponse,
    HospitalFreshnessResponse,
    TokenResponse,
    UserCreate,
    UserResponse,
)
from services.freshness import (
    aggregate_overall_freshness,
    evaluate_capability_freshness,
    get_thresholds_dict,
)
from services.predictor import model_service

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("trauma_link.main")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    """Startup & shutdown lifecycle: initialize database and load ML model ONCE."""
    logger.info("Initializing TRAUMA-LINK database schema...")
    init_db()
    if os.getenv("VERCEL"):
        from database import SessionLocal
        db = SessionLocal()
        try:
            if db.query(Hospital.id).first() is None:
                from demo_seed import seed_scenarios
                from tn_hospitals_seed import seed_tamil_nadu_hospitals

                seed_scenarios()
                seed_tamil_nadu_hospitals("Chennai")
        except Exception as exc:
            logger.warning("Vercel auto-seed skipped/failed: %s", exc)
        finally:
            db.close()
    logger.info("Loading ML staleness prediction model once at startup...")
    loaded = model_service.load()
    if loaded:
        logger.info("ML model loaded successfully.")
    else:
        logger.warning(
            "ML model unavailable (%s); continuing safely with rule-based freshness logic.",
            model_service.load_error,
        )
    yield
    logger.info("Shutting down TRAUMA-LINK backend.")


app = FastAPI(
    title="TRAUMA-LINK Backend API",
    description=(
        "Prototype trauma hospital capability freshness & recommendation backend. "
        "NEVER delay emergency calls or replace 108/112 dispatcher or clinical judgment."
    ),
    version="1.1.0",
    lifespan=lifespan,
)

# CORS configured via TRAUMA_LINK_CORS_ORIGINS for frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register modular API routers
app.include_router(hospitals.router)
app.include_router(incidents.router)
app.include_router(checkins.router)
app.include_router(recommendations.router)


# ---------------------------------------------------------------------------
# Auth Endpoints
# ---------------------------------------------------------------------------


@app.post("/auth/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED, tags=["Auth"])
def register_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_optional_user),
) -> UserResponse:
    """
    Register a user account.

    Security control: public self-registration is strictly restricted to the
    lowest-privilege 'viewer' role with no hospital assignment. Creating
    privileged roles (admin, hospital_staff, dispatcher) or binding a user
    to a hospital requires an authenticated admin.
    """
    if payload.role != "viewer" or payload.hospital_id is not None:
        if current_user is None or current_user.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Self-registration is restricted to role='viewer' without hospital_id. "
                    "Admin authentication is required to assign privileged roles or hospitals."
                ),
            )

    if db.query(User).filter(User.username == payload.username).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Username '{payload.username}' is already taken.",
        )
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Email '{payload.email}' is already registered.",
        )
    if payload.hospital_id is not None:
        if not db.query(Hospital.id).filter(Hospital.id == payload.hospital_id).first():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Hospital with id={payload.hospital_id} not found.",
            )

    user = User(
        username=payload.username,
        email=payload.email,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        role=payload.role,
        hospital_id=payload.hospital_id,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return UserResponse.model_validate(user)


@app.post("/auth/token", response_model=TokenResponse, tags=["Auth"])
def login_for_access_token(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Issue a Bearer JWT token for valid username/password credentials."""
    user = authenticate_user(db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token(subject=user.username, role=user.role)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user=UserResponse.model_validate(user),
    )


@app.get("/auth/me", response_model=UserResponse, tags=["Auth"])
def read_current_user(current_user: User = Depends(get_current_user)) -> UserResponse:
    """Return profile of the currently authenticated user."""
    return UserResponse.model_validate(current_user)


# ---------------------------------------------------------------------------
# Freshness, Evaluation & Health Endpoints
# ---------------------------------------------------------------------------


@app.get("/freshness/{hospital_id}", response_model=HospitalFreshnessResponse, tags=["Freshness"])
def get_hospital_freshness(
    hospital_id: int,
    db: Session = Depends(get_db),
) -> HospitalFreshnessResponse:
    """
    Return deterministic freshness assessment for every capability at a hospital,
    enriched with advisory-only ML staleness predictions.
    """
    hospital = (
        db.query(Hospital)
        .options(joinedload(Hospital.capabilities))
        .filter(Hospital.id == hospital_id)
        .first()
    )
    if not hospital:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Hospital with id={hospital_id} not found.",
        )

    now = datetime.now(timezone.utc)
    base_details = [evaluate_capability_freshness(cap, now=now) for cap in hospital.capabilities]
    ml_advisories = model_service.predict_for_capabilities_batch(
        [
            {
                "capability_type": cap.capability_type,
                "previous_status": cap.previous_status or cap.status,
                "minutes_since_update": base_detail.age_minutes,
                "previous_status_changes": cap.previous_status_changes,
                "historical_checkin_frequency": cap.historical_checkin_frequency,
            }
            for cap, base_detail in zip(hospital.capabilities, base_details)
        ],
        reference_time=now,
    )
    details = [
        base_detail.model_copy(update={"ml_staleness_advisory": ml_advisory})
        for base_detail, ml_advisory in zip(base_details, ml_advisories)
    ]

    overall = aggregate_overall_freshness(d.freshness_state for d in details)
    return HospitalFreshnessResponse(
        hospital_id=hospital.id,
        hospital_name=hospital.name,
        is_demo=hospital.is_demo,
        overall_freshness=overall,
        capabilities=details,
        evaluated_at=now,
        disclaimer=EMERGENCY_DISCLAIMER,
    )


@app.get("/evaluation", response_model=EvaluationResponse, tags=["System"])
def get_evaluation(db: Session = Depends(get_db)) -> EvaluationResponse:
    """
    Expose transparent system summary, freshness thresholds, incident mappings,
    and real ML metadata/metrics loaded from disk (never invented).
    """
    now = datetime.now(timezone.utc)
    hospitals_all = db.query(Hospital).options(joinedload(Hospital.capabilities)).all()

    state_counts = {"Current": 0, "Stale": 0, "Expired": 0, "Unknown": 0}
    for h in hospitals_all:
        for cap in h.capabilities:
            st = evaluate_capability_freshness(cap, now=now).freshness_state
            state_counts[st] = state_counts.get(st, 0) + 1

    return EvaluationResponse(
        system_summary={
            "hospital_count": len(hospitals_all),
            "capability_count": db.query(Capability).count(),
            "checkin_count": db.query(StaffCheckIn).count(),
            "incident_count": db.query(Incident).count(),
            "recommendation_audit_count": db.query(Recommendation).count(),
            "capability_freshness_breakdown": state_counts,
            "routing_osrm_enabled": OSRM_ENABLED,
            "routing_osrm_base_url": OSRM_BASE_URL,
        },
        freshness_thresholds_minutes=get_thresholds_dict(),
        incident_capability_mappings=INCIDENT_CAPABILITY_MAPPINGS,
        ml_model_info=model_service.info(),
        feature_definitions=model_service.feature_definitions,
        model_metadata=model_service.model_metadata,
        disclaimer=EMERGENCY_DISCLAIMER,
        generated_at=now,
    )


@app.get("/health", response_model=HealthResponse, tags=["System"])
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """Check database connectivity and ML model loading status."""
    db_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception as exc:
        logger.error("Database health check failed: %s", exc)

    info = model_service.info()
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        database_connected=db_ok,
        ml_model_loaded=bool(info["model_loaded"]),
        ml_model_error=info["load_error"],
        freshness_mode=str(info["freshness_mode"]),
        disclaimer=EMERGENCY_DISCLAIMER,
        timestamp=datetime.now(timezone.utc),
    )


frontend_dist = Path(__file__).resolve().parent / "frontend" / "dist"
if frontend_dist.is_dir():
    app.frontend("/", directory=str(frontend_dist), fallback="index.html")
