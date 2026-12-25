"""Comprehensive pytest suite for enhanced TRAUMA-LINK backend."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

import main as app_main
from auth import hash_password
from config import _normalize_database_url
from database import Base, get_db, run_migrations
from demo_seed import _demo_password
from models import Capability, Hospital, Recommendation, Specialist, StaffCheckIn, User
from services.freshness import compute_freshness_state
from services.predictor import FreshnessModelService, model_service
from services.routing import compute_route


@pytest.fixture()
def test_env(tmp_path: Path):
    """Create an isolated SQLite test database and FastAPI TestClient."""
    db_file = tmp_path / "test_trauma_link.db"
    db_url = f"sqlite:///{db_file}"
    engine = create_engine(db_url, connect_args={"check_same_thread": False}, future=True)

    @event.listens_for(Engine, "connect")
    def _fk_pragma(dbapi_connection, _conn_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()

    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    Base.metadata.create_all(bind=engine)

    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app_main.app.dependency_overrides[get_db] = _override_get_db

    # Ensure ML model is loaded once for tests
    if not model_service.loaded:
        model_service.load()

    with TestClient(app_main.app) as client:
        yield client, TestingSessionLocal, engine

    app_main.app.dependency_overrides.clear()
    engine.dispose()


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("postgres://user:pass@db.example:5432/app", "postgresql+psycopg://user:pass@db.example:5432/app"),
        ("postgresql://user:pass@db.example:5432/app", "postgresql+psycopg://user:pass@db.example:5432/app"),
        ("sqlite:///./trauma_link.db", "sqlite:///./trauma_link.db"),
    ],
)
def test_database_url_normalization(url: str, expected: str):
    assert _normalize_database_url(url) == expected


def test_hosted_demo_seed_requires_explicit_passwords(monkeypatch):
    monkeypatch.setenv("TRAUMA_LINK_ENV", "production")
    monkeypatch.delenv("TRAUMA_LINK_DEMO_ADMIN_PASSWORD", raising=False)

    with pytest.raises(RuntimeError, match="TRAUMA_LINK_DEMO_ADMIN_PASSWORD must be set"):
        _demo_password("TRAUMA_LINK_DEMO_ADMIN_PASSWORD", "admin123")


def test_demo_seed_uses_configured_password(monkeypatch):
    monkeypatch.setenv("TRAUMA_LINK_ENV", "production")
    monkeypatch.setenv("TRAUMA_LINK_DEMO_ADMIN_PASSWORD", "private-test-password")

    assert _demo_password("TRAUMA_LINK_DEMO_ADMIN_PASSWORD", "admin123") == "private-test-password"


def _seed_test_hospitals(session_factory):
    """Seed minimal clearly labelled demo hospitals covering Current, Stale, Expired, Unknown."""
    now = datetime.now(timezone.utc)
    db = session_factory()
    try:
        h1 = Hospital(
            code="TEST-H1",
            name="[DEMO] Close Current Hospital",
            address="1 Test St",
            city="TestCity",
            state="TS",
            latitude=28.6139,
            longitude=77.2090,
            is_demo=True,
        )
        h2 = Hospital(
            code="TEST-H2",
            name="[DEMO] Far Current Hospital",
            address="2 Test St",
            city="TestCity",
            state="TS",
            latitude=28.6800,
            longitude=77.2800,
            is_demo=True,
        )
        h3 = Hospital(
            code="TEST-H3",
            name="[DEMO] Stale Hospital",
            address="3 Test St",
            city="TestCity",
            state="TS",
            latitude=28.6150,
            longitude=77.2100,
            is_demo=True,
        )
        h4 = Hospital(
            code="TEST-H4",
            name="[DEMO] Expired Hospital",
            address="4 Test St",
            city="TestCity",
            state="TS",
            latitude=28.6140,
            longitude=77.2095,
            is_demo=True,
        )
        db.add_all([h1, h2, h3, h4])
        db.flush()

        admin = User(
            username="admin1",
            email="admin1@test.local",
            full_name="Admin One",
            hashed_password=hash_password("adminpass"),
            role="admin",
            hospital_id=None,
        )
        staff1 = User(
            username="staff1",
            email="staff1@test.local",
            full_name="Staff One",
            hashed_password=hash_password("pass123"),
            role="hospital_staff",
            hospital_id=h1.id,
        )
        viewer = User(
            username="viewer1",
            email="viewer1@test.local",
            full_name="Viewer One",
            hashed_password=hash_password("pass123"),
            role="viewer",
            hospital_id=None,
        )
        db.add_all([admin, staff1, viewer])
        db.flush()

        for cap, mins in [("trauma_bay", 5), ("ct_scan", 10), ("blood_bank", 15)]:
            db.add(
                Capability(
                    hospital_id=h1.id,
                    capability_type=cap,
                    status="available",
                    source="staff_self_reported",
                    is_self_reported=True,
                    last_updated_at=now - timedelta(minutes=mins),
                    last_updated_by_id=staff1.id,
                    previous_status="available",
                    previous_status_changes=1,
                    historical_checkin_frequency=3.0,
                )
            )
        for cap, mins in [("trauma_bay", 2), ("ct_scan", 3), ("blood_bank", 4)]:
            db.add(
                Capability(
                    hospital_id=h2.id,
                    capability_type=cap,
                    status="available",
                    source="staff_self_reported",
                    is_self_reported=True,
                    last_updated_at=now - timedelta(minutes=mins),
                    previous_status="available",
                    previous_status_changes=0,
                    historical_checkin_frequency=4.0,
                )
            )
        db.add(
            Capability(
                hospital_id=h3.id,
                capability_type="trauma_bay",
                status="available",
                last_updated_at=now - timedelta(minutes=50),
                previous_status="available",
            )
        )
        db.add(
            Capability(
                hospital_id=h3.id,
                capability_type="ct_scan",
                status="available",
                last_updated_at=now - timedelta(minutes=5),
            )
        )
        db.add(
            Capability(
                hospital_id=h3.id,
                capability_type="blood_bank",
                status="available",
                last_updated_at=now - timedelta(minutes=5),
            )
        )
        db.add(
            Capability(
                hospital_id=h4.id,
                capability_type="trauma_bay",
                status="available",
                last_updated_at=now - timedelta(minutes=200),
            )
        )
        db.add(
            Capability(
                hospital_id=h4.id,
                capability_type="ct_scan",
                status="available",
                last_updated_at=None,
            )
        )
        db.add(
            Specialist(
                hospital_id=h1.id,
                specialty="trauma_surgery",
                name="Dr. Demo",
                on_call_status="on_call",
                last_updated_at=now,
            )
        )
        db.commit()
        return h1.id, h2.id, h3.id, h4.id
    finally:
        db.close()


def _get_token(client: TestClient, username: str, password: str) -> str:
    res = client.post("/auth/token", data={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


@pytest.fixture()
def disable_osrm(monkeypatch):
    """Avoid real external network calls in non-routing unit tests."""
    import services.routing as routing_mod

    monkeypatch.setattr(routing_mod, "OSRM_ENABLED", False)


def test_health_and_evaluation(test_env):
    client, _, _ = test_env
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["database_connected"] is True
    assert body["ml_model_loaded"] is True
    assert body["freshness_mode"] == "hybrid_rule_based_with_ml_advisory"

    eval_res = client.get("/evaluation")
    assert eval_res.status_code == 200
    eval_body = eval_res.json()
    assert eval_body["ml_model_info"]["model_loaded"] is True
    assert "unsupported_capability_types" in eval_body["ml_model_info"]
    assert "operating_theater" in eval_body["ml_model_info"]["unsupported_capability_types"]


def test_model_prediction_fallback_and_unsupported_capabilities(tmp_path: Path):
    assert model_service.loaded is True
    result = model_service.predict_staleness_probability(
        {
            "capability_type": "ICU_Bed",
            "previous_status": "Available",
            "hour_of_day": 14,
            "day_of_week": 2,
            "minutes_since_update": 120,
            "previous_status_changes": 2,
            "historical_checkin_frequency": 2.5,
        }
    )
    assert result.model_loaded is True
    assert result.fallback_mode is False
    assert 0.0 <= result.predicted_probability <= 1.0
    assert result.predicted_class in (0, 1)

    # Unsupported / clinically distinct capability types must NOT be silently aliased
    for unsup in ("operating_theater", "cath_lab", "burn_unit", "emergency_ventilator", "unknown_device"):
        r = model_service.predict_for_capability(
            capability_type=unsup,
            previous_status="available",
            minutes_since_update=15.0,
        )
        assert r.fallback_mode is True
        assert r.ml_mapping_status == "unsupported"
        assert r.predicted_probability is None

    # Out-of-range numeric validation
    bad = model_service.predict_staleness_probability(
        {
            "capability_type": "ICU_Bed",
            "previous_status": "Available",
            "hour_of_day": 25,
            "day_of_week": 2,
            "minutes_since_update": 10,
            "previous_status_changes": 0,
            "historical_checkin_frequency": 1.0,
        }
    )
    assert bad.fallback_mode is True
    assert bad.error is not None

    # Missing model file falls back safely
    missing_svc = FreshnessModelService(
        model_path=tmp_path / "does_not_exist.joblib",
        feature_definitions_path=tmp_path / "no_defs.json",
        model_metadata_path=tmp_path / "no_meta.json",
    )
    assert missing_svc.load() is False
    fb = missing_svc.predict_for_capability("trauma_bay", "available", 20.0)
    assert fb.model_loaded is False
    assert fb.fallback_mode is True


def test_hospitals_rbac_and_freshness(test_env):
    client, session_factory, _ = test_env
    _seed_test_hospitals(session_factory)

    create_payload = {
        "code": "DEMO-NEW-01",
        "name": "[DEMO] New Trauma Unit",
        "address": "10 Main Rd",
        "city": "MetroDemo",
        "state": "DemoState",
        "latitude": 28.62,
        "longitude": 77.21,
        "capabilities": [{"capability_type": "trauma_bay", "status": "available"}],
        "specialists": [{"specialty": "neurosurgery", "name": "Dr. Test", "on_call_status": "on_call"}],
    }
    # Unauthenticated -> 401
    assert client.post("/hospitals", json=create_payload).status_code == 401
    # Non-admin -> 403
    staff_tok = _get_token(client, "staff1", "pass123")
    assert client.post("/hospitals", headers={"Authorization": f"Bearer {staff_tok}"}, json=create_payload).status_code == 403

    # Admin -> 201
    admin_tok = _get_token(client, "admin1", "adminpass")
    res = client.post("/hospitals", headers={"Authorization": f"Bearer {admin_tok}"}, json=create_payload)
    assert res.status_code == 201
    hosp = res.json()
    assert hosp["is_demo"] is True
    assert hosp["capabilities"][0]["data_label"] == "self-reported"
    assert client.post("/hospitals", headers={"Authorization": f"Bearer {admin_tok}"}, json=create_payload).status_code == 409

    # Freshness endpoint
    fresh_res = client.get(f"/freshness/{hosp['id']}")
    assert fresh_res.status_code == 200
    assert fresh_res.json()["capabilities"][0]["ml_staleness_advisory"]["model_loaded"] is True


def test_checkins_rbac_rolling_24h_and_spoof_prevention(test_env):
    client, session_factory, _ = test_env
    h1_id, h2_id, _, _ = _seed_test_hospitals(session_factory)

    # Seed one old check-in (>24h ago) that must NOT count in rolling 24h frequency
    db = session_factory()
    try:
        db.add(
            StaffCheckIn(
                hospital_id=h1_id,
                capability_type="trauma_bay",
                reported_by_name="Old Staff",
                reported_status="available",
                created_at=datetime.now(timezone.utc) - timedelta(hours=30),
            )
        )
        db.commit()
    finally:
        db.close()

    # Unauthenticated GET /checkins & POST /checkins -> 401
    assert client.get("/checkins").status_code == 401
    assert client.post("/checkins", json={"hospital_id": h1_id, "capability_type": "trauma_bay", "reported_status": "limited"}).status_code == 401

    # Viewer -> 403
    viewer_tok = _get_token(client, "viewer1", "pass123")
    assert client.post("/checkins", headers={"Authorization": f"Bearer {viewer_tok}"}, json={"hospital_id": h1_id, "capability_type": "trauma_bay", "reported_status": "limited"}).status_code == 403

    # Staff trying to update wrong hospital -> 403
    staff_tok = _get_token(client, "staff1", "pass123")
    assert client.post("/checkins", headers={"Authorization": f"Bearer {staff_tok}"}, json={"hospital_id": h2_id, "capability_type": "trauma_bay", "reported_status": "available"}).status_code == 403

    # Authorized staff updates twice (attempting to spoof verified_audit on first call)
    r1 = client.post(
        "/checkins",
        headers={"Authorization": f"Bearer {staff_tok}"},
        json={"hospital_id": h1_id, "capability_type": "trauma_bay", "reported_status": "limited", "source": "verified_audit"},
    )
    assert r1.status_code == 201
    assert r1.json()["is_self_reported"] is True
    assert r1.json()["data_label"] == "self-reported"

    r2 = client.post(
        "/checkins",
        headers={"Authorization": f"Bearer {staff_tok}"},
        json={"hospital_id": h1_id, "capability_type": "trauma_bay", "reported_status": "available"},
    )
    assert r2.status_code == 201

    # Rolling 24h frequency should equal 2 (the 30h-old entry is excluded!)
    db = session_factory()
    try:
        cap = db.query(Capability).filter(Capability.hospital_id == h1_id, Capability.capability_type == "trauma_bay").first()
        assert cap.historical_checkin_frequency == 2.0
    finally:
        db.close()

    # Authenticated GET /checkins returns persisted rows
    logs = client.get("/checkins", headers={"Authorization": f"Bearer {staff_tok}"})
    assert logs.status_code == 200
    assert len(logs.json()) == 3


def test_osrm_routing_success_timeout_invalid_and_noroute(monkeypatch):
    import services.routing as routing_mod

    monkeypatch.setattr(routing_mod, "OSRM_ENABLED", True)

    def _mock_client(handler):
        return httpx.Client(transport=httpx.MockTransport(handler))

    # 1. Success
    def ok_handler(request):
        return httpx.Response(200, json={"code": "Ok", "routes": [{"distance": 6420.0, "duration": 780.0}]})

    res_ok = compute_route(28.6139, 77.2090, 28.6500, 77.2300, client=_mock_client(ok_handler))
    assert res_ok.routing_source == "osrm"
    assert res_ok.osrm_used is True
    assert res_ok.road_distance_km == 6.42
    assert res_ok.estimated_travel_minutes == 16.0  # 13 min + 3 min dispatch buffer

    # 2. Timeout
    def timeout_handler(request):
        raise httpx.ReadTimeout("Simulated timeout")

    res_to = compute_route(28.6139, 77.2090, 28.6500, 77.2300, client=_mock_client(timeout_handler))
    assert res_to.routing_source == "straight_line_estimate_fallback"
    assert res_to.osrm_used is False
    assert res_to.road_distance_km is None  # Straight-line is NEVER reported as road distance

    # 3. Invalid JSON
    def bad_json_handler(request):
        return httpx.Response(200, content=b"not-valid-json")

    res_bad = compute_route(28.6139, 77.2090, 28.6500, 77.2300, client=_mock_client(bad_json_handler))
    assert res_bad.routing_source == "straight_line_estimate_fallback"
    assert res_bad.road_distance_km is None

    # 4. NoRoute / empty routes
    def noroute_handler(request):
        return httpx.Response(200, json={"code": "NoRoute", "routes": []})

    res_nr = compute_route(28.6139, 77.2090, 28.6500, 77.2300, client=_mock_client(noroute_handler))
    assert res_nr.routing_source == "straight_line_estimate_fallback"
    assert res_nr.road_distance_km is None


def test_incident_recommendation_ranking_refusal_and_boundaries(test_env, disable_osrm):
    client, session_factory, _ = test_env
    h1_id, h2_id, h3_id, h4_id = _seed_test_hospitals(session_factory)

    # Exact freshness boundaries
    now = datetime.now(timezone.utc)
    assert compute_freshness_state("trauma_bay", now - timedelta(minutes=30), now)[0] == "Current"
    assert compute_freshness_state("trauma_bay", now - timedelta(minutes=30.01), now)[0] == "Stale"
    assert compute_freshness_state("trauma_bay", now - timedelta(minutes=90), now)[0] == "Stale"
    assert compute_freshness_state("trauma_bay", now - timedelta(minutes=90.01), now)[0] == "Expired"
    assert compute_freshness_state("trauma_bay", None, now)[0] == "Unknown"

    # Full incident -> recommend workflow
    inc_res = client.post(
        "/incidents",
        json={"category": "road_traffic_accident", "severity": "critical", "latitude": 28.6139, "longitude": 77.2090},
    )
    assert inc_res.status_code == 201
    inc_id = inc_res.json()["id"]

    # Anonymous caller sends explicit coordinates/category (cannot rely on incident_id)
    rec_res = client.post(
        "/recommend",
        json={
            "latitude": 28.6139,
            "longitude": 77.2090,
            "category": "road_traffic_accident",
        },
    )
    assert rec_res.status_code == 200
    rec = rec_res.json()
    assert rec["match_found"] is True
    assert [r["hospital_id"] for r in rec["recommendations"]] == [h1_id, h2_id]
    assert {e["hospital_id"] for e in rec["excluded_hospitals"]} == {h3_id, h4_id}
    # Because OSRM is disabled, road_distance_km must be None (never straight-line)
    assert rec["recommendations"][0]["road_distance_km"] is None
    assert rec["recommendations"][0]["routing_source"] == "straight_line_estimate_fallback"

    # Refusal scenario
    ref = client.post("/recommend", json={"latitude": 28.6139, "longitude": 77.2090, "category": "burn_injury"}).json()
    assert ref["match_found"] is False
    assert "no trustworthy match" in ref["message"].lower()
    assert "108/112" in ref["message"]


def test_register_privilege_escalation_blocked(test_env):
    client, _, _ = test_env
    assert client.post("/auth/register", json={"username": "bad1", "email": "b1@t.co", "full_name": "B", "password": "password123", "role": "admin"}).status_code == 403
    assert client.post("/auth/register", json={"username": "bad2", "email": "b2@t.co", "full_name": "B", "password": "password123", "role": "hospital_staff", "hospital_id": 1}).status_code == 403
    ok = client.post("/auth/register", json={"username": "viewer_ok", "email": "v@t.co", "full_name": "V", "password": "password123", "role": "viewer"})
    assert ok.status_code == 201
    assert ok.json()["role"] == "viewer"


def test_concurrent_checkins_integrity(test_env):
    client, session_factory, _ = test_env
    h1_id, _, _, _ = _seed_test_hospitals(session_factory)
    staff_tok = _get_token(client, "staff1", "pass123")

    def send_checkin(idx: int) -> int:
        r = client.post(
            "/checkins",
            headers={"Authorization": f"Bearer {staff_tok}"},
            json={
                "hospital_id": h1_id,
                "capability_type": "ct_scan",
                "reported_status": "available" if idx % 2 == 0 else "limited",
                "notes": f"concurrent-{idx}",
            },
        )
        return r.status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = list(pool.map(send_checkin, range(4)))

    assert all(code == 201 for code in statuses)
    db = session_factory()
    try:
        rows = db.query(StaffCheckIn).filter(StaffCheckIn.hospital_id == h1_id, StaffCheckIn.capability_type == "ct_scan").all()
        assert len(rows) == 4
    finally:
        db.close()


def test_safe_idempotent_migration_preserves_data(tmp_path: Path):
    db_file = tmp_path / "legacy.db"
    eng = create_engine(f"sqlite:///{db_file}", future=True)
    with eng.begin() as conn:
        # Simulate legacy recommendations table without new routing columns
        conn.execute(
            text(
                """
                CREATE TABLE recommendations (
                    id INTEGER PRIMARY KEY,
                    incident_id INTEGER NOT NULL,
                    hospital_id INTEGER,
                    matched BOOLEAN NOT NULL,
                    rank INTEGER,
                    estimated_travel_minutes FLOAT,
                    distance_km FLOAT,
                    freshness_score FLOAT,
                    composite_score FLOAT,
                    reasons_json TEXT NOT NULL,
                    disclaimer VARCHAR(500) NOT NULL,
                    created_at TIMESTAMP
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO recommendations (id, incident_id, hospital_id, matched, reasons_json, disclaimer)
                VALUES (1, 1, 1, 1, '["legacy row"]', 'prototype')
                """
            )
        )

    applied1 = run_migrations(eng)
    assert "002_recommendation_routing_columns" in applied1
    # Running again is idempotent
    applied2 = run_migrations(eng)
    assert applied2 == []

    with eng.connect() as conn:
        row = conn.execute(text("SELECT id, reasons_json, road_distance_km, routing_source FROM recommendations WHERE id=1")).fetchone()
        assert row is not None
        assert row[0] == 1
        assert row[1] == '["legacy row"]'
        assert row[2] is None
        assert row[3] is None
    eng.dispose()


def test_empty_required_capabilities_override_uses_category_defaults(test_env, disable_osrm):
    client, session_factory, _ = test_env
    h1_id, h2_id, h3_id, h4_id = _seed_test_hospitals(session_factory)

    # Blank / whitespace-only overrides must NOT produce an empty requirement list
    for override in ([""], ["   "], ["", "  "]):
        res = client.post(
            "/recommend",
            json={
                "latitude": 28.6139,
                "longitude": 77.2090,
                "category": "road_traffic_accident",
                "required_capabilities_override": override,
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["required_capabilities"] == ["trauma_bay", "ct_scan", "blood_bank"]
        assert body["match_found"] is True
        assert [r["hospital_id"] for r in body["recommendations"]] == [h1_id, h2_id]
        assert {e["hospital_id"] for e in body["excluded_hospitals"]} == {h3_id, h4_id}

    # Unmapped category with blank override falls back to conservative default ["trauma_bay"]
    res_unmapped = client.post(
        "/recommend",
        json={
            "latitude": 28.6139,
            "longitude": 77.2090,
            "category": "unknown_category",
            "required_capabilities_override": [""],
        },
    )
    assert res_unmapped.status_code == 200
    assert res_unmapped.json()["required_capabilities"] == ["trauma_bay"]


def test_config_requires_non_placeholder_secret_key(monkeypatch):
    import importlib
    import config

    for bad_value in (
        None,
        "",
        "   ",
        "replace-with-a-strong-random-32-byte-secret",
        "trauma-link-dev-secret-change-in-production-2026",
    ):
        if bad_value is None:
            monkeypatch.delenv("TRAUMA_LINK_SECRET_KEY", raising=False)
        else:
            monkeypatch.setenv("TRAUMA_LINK_SECRET_KEY", bad_value)
        with pytest.raises(RuntimeError, match="TRAUMA_LINK_SECRET_KEY"):
            importlib.reload(config)

    # Restore valid test secret so subsequent tests have a valid config module
    monkeypatch.setenv("TRAUMA_LINK_SECRET_KEY", "test-only-secret-key-for-pytest-suite-do-not-use-in-prod")
    importlib.reload(config)


def test_incidents_get_rbac_and_anonymous_create_recommend(test_env, disable_osrm):
    client, session_factory, _ = test_env
    h1_id, h2_id, _, _ = _seed_test_hospitals(session_factory)

    # Create a dispatcher user for this test
    db = session_factory()
    try:
        db.add(
            User(
                username="dispatcher1",
                email="dispatcher1@test.local",
                full_name="Dispatcher One",
                hashed_password=hash_password("disp123"),
                role="dispatcher",
                hospital_id=None,
            )
        )
        db.commit()
    finally:
        db.close()

    # Anonymous user can still create an incident and get recommendations with explicit coords
    create_res = client.post(
        "/incidents",
        json={"category": "road_traffic_accident", "severity": "critical", "latitude": 28.6139, "longitude": 77.2090},
    )
    assert create_res.status_code == 201
    inc_id = create_res.json()["id"]

    rec_res = client.post(
        "/recommend",
        json={"latitude": 28.6139, "longitude": 77.2090, "category": "road_traffic_accident"},
    )
    assert rec_res.status_code == 200
    assert rec_res.json()["match_found"] is True
    assert [r["hospital_id"] for r in rec_res.json()["recommendations"]] == [h1_id, h2_id]

    # Anonymous caller relying on incident_id only -> 401
    assert client.post("/recommend", json={"incident_id": inc_id}).status_code == 401

    # Anonymous caller passing incident_id + explicit coords -> 200, MUST NOT persist against incident
    anon_with_id = client.post(
        "/recommend",
        json={
            "incident_id": inc_id,
            "latitude": 28.6139,
            "longitude": 77.2090,
            "category": "road_traffic_accident",
        },
    )
    assert anon_with_id.status_code == 200
    assert anon_with_id.json()["incident_id"] is None
    db = session_factory()
    try:
        assert db.query(Recommendation).filter(Recommendation.incident_id == inc_id).count() == 0
    finally:
        db.close()

    # Unauthenticated GET -> 401
    assert client.get("/incidents").status_code == 401
    assert client.get(f"/incidents/{inc_id}").status_code == 401

    # Viewer -> 403 on GET /incidents and on POST /recommend with incident_id only
    viewer_tok = _get_token(client, "viewer1", "pass123")
    assert client.get("/incidents", headers={"Authorization": f"Bearer {viewer_tok}"}).status_code == 403
    assert client.get(f"/incidents/{inc_id}", headers={"Authorization": f"Bearer {viewer_tok}"}).status_code == 403
    assert client.post("/recommend", headers={"Authorization": f"Bearer {viewer_tok}"}, json={"incident_id": inc_id}).status_code == 403

    # Hospital staff -> 403 on GET /incidents and on POST /recommend with incident_id only
    staff_tok = _get_token(client, "staff1", "pass123")
    assert client.get("/incidents", headers={"Authorization": f"Bearer {staff_tok}"}).status_code == 403
    assert client.get(f"/incidents/{inc_id}", headers={"Authorization": f"Bearer {staff_tok}"}).status_code == 403
    assert client.post("/recommend", headers={"Authorization": f"Bearer {staff_tok}"}, json={"incident_id": inc_id}).status_code == 403

    # Dispatcher -> 200 on GET /incidents and POST /recommend with incident_id (persists)
    disp_tok = _get_token(client, "dispatcher1", "disp123")
    assert client.get("/incidents", headers={"Authorization": f"Bearer {disp_tok}"}).status_code == 200
    assert client.get(f"/incidents/{inc_id}", headers={"Authorization": f"Bearer {disp_tok}"}).status_code == 200
    disp_rec = client.post("/recommend", headers={"Authorization": f"Bearer {disp_tok}"}, json={"incident_id": inc_id})
    assert disp_rec.status_code == 200
    assert disp_rec.json()["incident_id"] == inc_id
    db = session_factory()
    try:
        assert db.query(Recommendation).filter(Recommendation.incident_id == inc_id).count() == 2
    finally:
        db.close()

    # Admin -> 200
    admin_tok = _get_token(client, "admin1", "adminpass")
    assert client.get("/incidents", headers={"Authorization": f"Bearer {admin_tok}"}).status_code == 200
    assert client.get(f"/incidents/{inc_id}", headers={"Authorization": f"Bearer {admin_tok}"}).status_code == 200


def test_unassigned_hospital_staff_rejected_on_checkins(test_env):
    client, session_factory, _ = test_env
    h1_id, _, _, _ = _seed_test_hospitals(session_factory)

    db = session_factory()
    try:
        db.add(
            User(
                username="orphan_staff",
                email="orphan@test.local",
                full_name="Orphan Staff",
                hashed_password=hash_password("pass123"),
                role="hospital_staff",
                hospital_id=None,
            )
        )
        db.commit()
    finally:
        db.close()

    orphan_tok = _get_token(client, "orphan_staff", "pass123")
    headers = {"Authorization": f"Bearer {orphan_tok}"}

    post_res = client.post(
        "/checkins",
        headers=headers,
        json={"hospital_id": h1_id, "capability_type": "trauma_bay", "reported_status": "available"},
    )
    assert post_res.status_code == 403

    get_res = client.get("/checkins", headers=headers)
    assert get_res.status_code == 403


def test_dispatcher_incident_status_lifecycle_and_audit_timeline(test_env):
    client, session_factory, _ = test_env
    _seed_test_hospitals(session_factory)
    db = session_factory()
    try:
        db.add(
            User(
                username="dispatcher_status",
                email="dispatcher_status@test.local",
                full_name="Status Dispatcher",
                hashed_password=hash_password("disp123"),
                role="dispatcher",
            )
        )
        db.commit()
    finally:
        db.close()

    created = client.post(
        "/incidents",
        json={"category": "road_traffic_accident", "latitude": 13.0827, "longitude": 80.2707},
    )
    assert created.status_code == 201
    incident_id = created.json()["id"]
    assert created.json()["status"] == "open"

    # Status audit history and changes require dispatcher/admin access.
    assert client.get(f"/incidents/{incident_id}/timeline").status_code == 401
    token = _get_token(client, "dispatcher_status", "disp123")
    headers = {"Authorization": f"Bearer {token}"}

    contacted = client.patch(
        f"/incidents/{incident_id}/status",
        headers=headers,
        json={"status": "contacted", "note": "Contact confirmed by dispatcher."},
    )
    assert contacted.status_code == 200
    assert contacted.json()["status"] == "contacted"
    assert contacted.json()["status_updated_at"]

    en_route = client.patch(
        f"/incidents/{incident_id}/status",
        headers=headers,
        json={"status": "en_route"},
    )
    assert en_route.status_code == 200

    invalid = client.patch(
        f"/incidents/{incident_id}/status",
        headers=headers,
        json={"status": "open"},
    )
    assert invalid.status_code == 409
    arrived = client.patch(
        f"/incidents/{incident_id}/status",
        headers=headers,
        json={"status": "arrived"},
    )
    assert arrived.status_code == 200
    closed = client.patch(
        f"/incidents/{incident_id}/status",
        headers=headers,
        json={"status": "closed"},
    )
    assert closed.status_code == 200
    timeline = client.get(f"/incidents/{incident_id}/timeline", headers=headers)
    assert timeline.status_code == 200
    assert [event["new_status"] for event in timeline.json()] == [
        "open", "contacted", "en_route", "arrived", "closed"
    ]
    assert timeline.json()[1]["note"] == "Contact confirmed by dispatcher."
    assert all(event["changed_by_id"] is not None for event in timeline.json()[1:])

    terminal = client.patch(
        f"/incidents/{incident_id}/status",
        headers=headers,
        json={"status": "contacted"},
    )
    assert terminal.status_code == 409


def test_incident_status_timeline_migration_is_idempotent(tmp_path: Path):
    eng = create_engine(f"sqlite:///{tmp_path / 'legacy_incidents.db'}", future=True)
    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY)"))
        conn.execute(
            text(
                """
                CREATE TABLE incidents (
                    id INTEGER PRIMARY KEY,
                    created_at TIMESTAMP
                )
                """
            )
        )
        conn.execute(text("INSERT INTO incidents (id, created_at) VALUES (1, '2026-01-01 00:00:00')"))
        conn.execute(
            text(
                """
                CREATE TABLE schema_migrations (
                    version VARCHAR(64) PRIMARY KEY,
                    applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        conn.execute(
            text(
                "INSERT INTO schema_migrations (version) VALUES "
                "('001_initial_schema'), ('002_recommendation_routing_columns')"
            )
        )

    applied = run_migrations(eng)
    assert "003_incident_status_timeline" in applied
    with eng.connect() as conn:
        status, updated_at = conn.execute(
            text("SELECT status, status_updated_at FROM incidents WHERE id=1")
        ).one()
        assert status == "open"
        assert updated_at == "2026-01-01 00:00:00"
        assert conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name='incident_status_events'")
        ).first()
        timeline = conn.execute(
            text("SELECT new_status, note FROM incident_status_events WHERE incident_id=1")
        ).one()
        assert timeline[0] == "open"
        assert "earlier history is unavailable" in timeline[1]
    assert run_migrations(eng) == []
    eng.dispose()


def test_list_hospitals_pagination(test_env):
    client, session_factory, _ = test_env
    _seed_test_hospitals(session_factory)

    all_resp = client.get("/hospitals")
    assert all_resp.status_code == 200
    all_hospitals = all_resp.json()
    assert len(all_hospitals) >= 3

    page1 = client.get("/hospitals?limit=2&offset=0").json()
    page2 = client.get("/hospitals?limit=2&offset=2").json()
    assert len(page1) == 2
    assert [h["id"] for h in page1] == [h["id"] for h in all_hospitals[:2]]
    assert [h["id"] for h in page2] == [h["id"] for h in all_hospitals[2:4]]


def test_compute_routes_batch_preserves_order(monkeypatch):
    import services.routing as routing_mod

    monkeypatch.setattr(routing_mod, "OSRM_ENABLED", True)

    def handler(request: httpx.Request) -> httpx.Response:
        # Return distinct distances based on destination longitude in URL
        coords_part = request.url.path.split("/")[-1]
        dest_lon = float(coords_part.split(";")[1].split(",")[0])
        return httpx.Response(
            200,
            json={"code": "Ok", "routes": [{"distance": dest_lon * 100.0, "duration": 600.0}]},
        )

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))
    destinations = [(13.08, 80.10), (13.04, 80.25), (13.01, 80.40)]
    results = routing_mod.compute_routes_batch(13.0, 80.0, destinations, client=mock_client)
    assert len(results) == 3
    assert [r.road_distance_km for r in results] == [8.01, 8.03, 8.04]
    assert all(r.osrm_used for r in results)


def test_checkin_normalizes_capability_type(test_env):
    client, session_factory, _ = test_env
    h1_id = _seed_test_hospitals(session_factory)[0]
    db = session_factory()
    try:
        db.add(
            User(
                username="staff_norm",
                email="staff_norm@test.local",
                full_name="Norm Staff",
                hashed_password=hash_password("staff123"),
                role="hospital_staff",
                hospital_id=h1_id,
            )
        )
        db.commit()
    finally:
        db.close()

    token = _get_token(client, "staff_norm", "staff123")
    resp = client.post(
        "/checkins",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "hospital_id": h1_id,
            "capability_type": "  Trauma Bay  ",
            "reported_status": "available",
        },
    )
    assert resp.status_code == 201
    assert resp.json()["capability_type"] == "trauma_bay"


def test_incident_creation_rate_limit(test_env, monkeypatch):
    import routes.incidents as incidents_mod

    client, _, _ = test_env
    monkeypatch.setattr(incidents_mod, "INCIDENT_RATE_LIMIT_MAX_REQUESTS", 2)
    monkeypatch.setattr(incidents_mod, "INCIDENT_RATE_LIMIT_WINDOW_SECONDS", 60)
    incidents_mod._incident_request_timestamps.clear()

    payload = {"category": "road_traffic_accident", "latitude": 13.0827, "longitude": 80.2707}
    assert client.post("/incidents", json=payload).status_code == 201
    assert client.post("/incidents", json=payload).status_code == 201
    limited = client.post("/incidents", json=payload)
    assert limited.status_code == 429
    assert limited.headers.get("Retry-After") == "60"


def test_recommend_respects_max_distance_km_and_max_results(test_env, disable_osrm):
    client, session_factory, _ = test_env
    _seed_test_hospitals(session_factory)

    # First check all eligible matches without range/count limits
    full_resp = client.post(
        "/recommend",
        json={
            "latitude": 28.6139,
            "longitude": 77.2090,
            "category": "road_traffic_accident",
        },
    )
    assert full_resp.status_code == 200
    full_recs = full_resp.json()["recommendations"]
    assert len(full_recs) >= 2

    # Limit count to 1
    top1_resp = client.post(
        "/recommend",
        json={
            "latitude": 28.6139,
            "longitude": 77.2090,
            "category": "road_traffic_accident",
            "max_results": 1,
        },
    )
    assert top1_resp.status_code == 200
    assert len(top1_resp.json()["recommendations"]) == 1
    assert top1_resp.json()["recommendations"][0]["hospital_id"] == full_recs[0]["hospital_id"]

    # Very small range should exclude distant hospitals
    tiny_range_resp = client.post(
        "/recommend",
        json={
            "latitude": 28.6139,
            "longitude": 77.2090,
            "category": "road_traffic_accident",
            "max_distance_km": 0.5,
        },
    )
    assert tiny_range_resp.status_code == 200
    body = tiny_range_resp.json()
    assert len(body["recommendations"]) <= len(full_recs)
    assert any("Outside maximum search range" in r for ex in body["excluded_hospitals"] for r in ex["exclusion_reasons"])


def test_hospitals_proximity_and_radius_filter(test_env):
    client, session_factory, _ = test_env
    _seed_test_hospitals(session_factory)

    resp = client.get("/hospitals?near_lat=28.6139&near_lon=77.2090&radius_km=5")
    assert resp.status_code == 200
    hospitals = resp.json()
    assert len(hospitals) >= 1


def test_compute_routes_batch_uses_osrm_table(monkeypatch):
    import services.routing as routing_mod

    monkeypatch.setattr(routing_mod, "OSRM_ENABLED", True)
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        assert "/table/v1/driving/" in request.url.path
        return httpx.Response(
            200,
            json={
                "code": "Ok",
                "distances": [[0.0, 2500.0, 5000.0]],
                "durations": [[0.0, 300.0, 600.0]],
            },
        )

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))
    res = routing_mod.compute_routes_batch(13.0, 80.0, [(13.02, 80.02), (13.05, 80.05)], client=mock_client)
    assert len(calls) == 1
    assert [r.road_distance_km for r in res] == [2.5, 5.0]
    assert all(r.osrm_used for r in res)


def test_batch_ml_prediction_matches_single_predictions():
    from datetime import datetime, timezone
    from services.predictor import model_service

    model_service.load()
    now = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
    items = [
        {
            "capability_type": "ct_scan",
            "previous_status": "available",
            "minutes_since_update": 15.0,
            "previous_status_changes": 1,
            "historical_checkin_frequency": 2.0,
        },
        {
            "capability_type": "operating_theater",
            "previous_status": "available",
            "minutes_since_update": 10.0,
            "previous_status_changes": 0,
            "historical_checkin_frequency": 1.0,
        },
        {
            "capability_type": "trauma_bay",
            "previous_status": "unknown",
            "minutes_since_update": None,
        },
    ]
    batch = model_service.predict_for_capabilities_batch(items, reference_time=now)
    assert len(batch) == 3
    single_0 = model_service.predict_for_capability(**items[0], reference_time=now)
    assert batch[0].predicted_probability == single_0.predicted_probability
    assert batch[0].predicted_class == single_0.predicted_class
    assert batch[1].ml_mapping_status == "unsupported"
    assert batch[2].fallback_mode is True



