"""Pydantic v2 request and response schemas for TRAUMA-LINK."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

FreshnessState = Literal["Current", "Stale", "Expired", "Unknown"]
CapabilityStatus = Literal["available", "limited", "unavailable", "unknown"]
SpecialistStatus = Literal["on_call", "available", "unavailable", "unknown"]
UserRole = Literal["admin", "hospital_staff", "dispatcher", "viewer"]
SeverityLevel = Literal["critical", "high", "moderate", "low"]
IncidentStatus = Literal["open", "contacted", "en_route", "arrived", "closed", "cancelled"]


# ---------------------------------------------------------------------------
# Auth & User Schemas
# ---------------------------------------------------------------------------


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=100)
    email: str = Field(..., min_length=5, max_length=200)
    full_name: str = Field(..., min_length=1, max_length=200)
    password: str = Field(..., min_length=6, max_length=128)
    role: UserRole = "viewer"
    hospital_id: Optional[int] = None

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, v: str) -> str:
        val = v.strip().lower()
        if "@" not in val or "." not in val.split("@")[-1]:
            raise ValueError("Invalid email address format.")
        return val


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    full_name: str
    role: str
    hospital_id: Optional[int] = None
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# ---------------------------------------------------------------------------
# Freshness & ML Prediction Schemas
# ---------------------------------------------------------------------------


class MLPredictionResult(BaseModel):
    model_loaded: bool
    predicted_probability: Optional[float] = None
    predicted_class: Optional[int] = None
    applied_decision_threshold: Optional[float] = None
    fallback_mode: bool = False
    ml_mapping_status: str = "mapped"
    error: Optional[str] = None
    disclaimer: str
    note: str = (
        "Advisory only: ML output never independently marks a capability as available."
    )


class CapabilityFreshnessDetail(BaseModel):
    capability_id: Optional[int] = None
    capability_type: str
    reported_status: str
    freshness_state: FreshnessState
    confirmed_available: bool
    age_minutes: Optional[float] = None
    current_threshold_minutes: float
    stale_threshold_minutes: float
    last_updated_at: Optional[datetime] = None
    source: str
    is_self_reported: bool
    reason: str
    ml_staleness_advisory: Optional[MLPredictionResult] = None


class HospitalFreshnessResponse(BaseModel):
    hospital_id: int
    hospital_name: str
    is_demo: bool
    overall_freshness: FreshnessState
    capabilities: List[CapabilityFreshnessDetail]
    evaluated_at: datetime
    disclaimer: str


# ---------------------------------------------------------------------------
# Hospital, Capability, Specialist Schemas
# ---------------------------------------------------------------------------


class CapabilityCreate(BaseModel):
    capability_type: str = Field(..., min_length=2, max_length=100)
    status: CapabilityStatus = "unknown"
    source: str = Field(default="staff_self_reported", max_length=100)
    is_self_reported: bool = True
    notes: Optional[str] = Field(default=None, max_length=500)
    historical_checkin_frequency: float = Field(default=1.0, ge=0.0)

    @field_validator("capability_type")
    @classmethod
    def normalize_capability_type(cls, v: str) -> str:
        return v.strip().lower().replace(" ", "_")


class CapabilityResponse(BaseModel):
    id: int
    hospital_id: int
    capability_type: str
    status: str
    source: str
    is_self_reported: bool
    last_updated_at: Optional[datetime] = None
    last_updated_by_id: Optional[int] = None
    previous_status: Optional[str] = None
    previous_status_changes: int
    historical_checkin_frequency: float
    notes: Optional[str] = None
    freshness_state: FreshnessState
    age_minutes: Optional[float] = None
    confirmed_available: bool
    data_label: str = "self-reported"


class SpecialistCreate(BaseModel):
    specialty: str = Field(..., min_length=2, max_length=100)
    name: str = Field(..., min_length=2, max_length=200)
    on_call_status: SpecialistStatus = "unknown"
    source: str = Field(default="staff_self_reported", max_length=100)
    is_self_reported: bool = True
    notes: Optional[str] = Field(default=None, max_length=500)


class SpecialistResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    hospital_id: int
    specialty: str
    name: str
    on_call_status: str
    source: str
    is_self_reported: bool
    last_updated_at: Optional[datetime] = None
    notes: Optional[str] = None


class HospitalCreate(BaseModel):
    code: str = Field(..., min_length=2, max_length=50)
    name: str = Field(..., min_length=2, max_length=200)
    address: str = Field(..., min_length=2, max_length=300)
    city: str = Field(..., min_length=2, max_length=100)
    state: str = Field(default="", max_length=100)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    phone: Optional[str] = Field(default=None, max_length=50)
    is_demo: bool = True
    data_source_note: str = (
        "DEMO DATA — Self-reported hospital information for prototype testing only"
    )
    capabilities: List[CapabilityCreate] = Field(default_factory=list)
    specialists: List[SpecialistCreate] = Field(default_factory=list)

    @field_validator("code")
    @classmethod
    def normalize_code(cls, v: str) -> str:
        return v.strip().upper()


class HospitalSummaryResponse(BaseModel):
    id: int
    code: str
    name: str
    address: str
    city: str
    state: str
    latitude: float
    longitude: float
    phone: Optional[str] = None
    is_demo: bool
    data_source_note: str
    overall_freshness: FreshnessState
    capability_count: int
    created_at: datetime
    updated_at: datetime


class HospitalDetailResponse(HospitalSummaryResponse):
    capabilities: List[CapabilityResponse]
    specialists: List[SpecialistResponse]
    disclaimer: str


# ---------------------------------------------------------------------------
# Staff Check-In Schemas
# ---------------------------------------------------------------------------


class StaffCheckInCreate(BaseModel):
    hospital_id: int = Field(..., gt=0)
    capability_type: str = Field(..., min_length=2, max_length=100)
    reported_status: CapabilityStatus
    source: str = Field(default="staff_self_reported", max_length=100)
    notes: Optional[str] = Field(default=None, max_length=500)

    @field_validator("capability_type")
    @classmethod
    def normalize_capability_type(cls, v: str) -> str:
        return v.strip().lower().replace(" ", "_")


class StaffCheckInResponse(BaseModel):
    id: int
    hospital_id: int
    capability_id: Optional[int] = None
    capability_type: str
    reported_by_id: Optional[int] = None
    reported_by_name: str
    previous_status: Optional[str] = None
    reported_status: str
    source: str
    is_self_reported: bool
    data_label: str = "self-reported"
    notes: Optional[str] = None
    freshness_state: FreshnessState
    ml_staleness_advisory: Optional[MLPredictionResult] = None
    created_at: datetime
    disclaimer: str


# ---------------------------------------------------------------------------
# Incident Schemas
# ---------------------------------------------------------------------------


class IncidentCreate(BaseModel):
    category: str = Field(..., min_length=2, max_length=100)
    severity: SeverityLevel = "high"
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    location_description: Optional[str] = Field(default=None, max_length=300)
    notes: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("category")
    @classmethod
    def normalize_category(cls, v: str) -> str:
        return v.strip().lower().replace(" ", "_")


class IncidentStatusUpdate(BaseModel):
    status: IncidentStatus
    note: Optional[str] = Field(default=None, max_length=500)


class IncidentStatusEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    previous_status: Optional[IncidentStatus] = None
    new_status: IncidentStatus
    changed_by_id: Optional[int] = None
    note: Optional[str] = None
    created_at: datetime


class IncidentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    incident_code: str
    category: str
    severity: str
    latitude: float
    longitude: float
    location_description: Optional[str] = None
    notes: Optional[str] = None
    status: IncidentStatus = "open"
    status_updated_at: datetime
    required_capabilities: List[str] = Field(default_factory=list)
    created_by_id: Optional[int] = None
    created_at: datetime
    disclaimer: str


# ---------------------------------------------------------------------------
# Recommendation Schemas
# ---------------------------------------------------------------------------


class RecommendRequest(BaseModel):
    incident_id: Optional[int] = Field(default=None, gt=0)
    latitude: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    longitude: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    category: Optional[str] = Field(default=None, min_length=2, max_length=100)
    severity: SeverityLevel = "high"
    required_capabilities_override: Optional[List[str]] = None
    max_distance_km: Optional[float] = Field(default=None, gt=0.0, le=5000.0)
    max_results: Optional[int] = Field(default=None, ge=1, le=100)

    @field_validator("category")
    @classmethod
    def normalize_category(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return v.strip().lower().replace(" ", "_")


class HospitalRecommendationItem(BaseModel):
    rank: int
    hospital_id: int
    hospital_code: str
    hospital_name: str
    city: str
    is_demo: bool
    is_self_reported: bool
    distance_km: Optional[float] = None  # Deprecated alias; equals road_distance_km ONLY when OSRM succeeds
    road_distance_km: Optional[float] = None
    straight_line_distance_km: float
    routing_source: str = "straight_line_estimate_fallback"
    routing_note: str = ""
    estimated_travel_minutes: float
    freshness_score: float
    composite_score: float
    overall_freshness: FreshnessState
    matched_capabilities: List[CapabilityFreshnessDetail]
    reasons: List[str]


class ExcludedHospitalItem(BaseModel):
    hospital_id: int
    hospital_code: str
    hospital_name: str
    exclusion_reasons: List[str]


class RecommendResponse(BaseModel):
    match_found: bool
    message: str
    incident_id: Optional[int] = None
    category: str
    required_capabilities: List[str]
    recommendations: List[HospitalRecommendationItem]
    excluded_hospitals: List[ExcludedHospitalItem]
    emergency_guidance: str
    disclaimer: str
    generated_at: datetime


# ---------------------------------------------------------------------------
# Health & Evaluation Schemas
# ---------------------------------------------------------------------------


class HealthResponse(BaseModel):
    status: str
    database_connected: bool
    ml_model_loaded: bool
    ml_model_error: Optional[str] = None
    freshness_mode: str
    disclaimer: str
    timestamp: datetime


class EvaluationResponse(BaseModel):
    system_summary: Dict[str, Any]
    freshness_thresholds_minutes: Dict[str, Dict[str, float]]
    incident_capability_mappings: Dict[str, List[str]]
    ml_model_info: Dict[str, Any]
    feature_definitions: Optional[Dict[str, Any]] = None
    model_metadata: Optional[Dict[str, Any]] = None
    disclaimer: str
    generated_at: datetime
