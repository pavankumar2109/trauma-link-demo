"""Tests for idempotent seed scripts and public-directory safety invariants."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database import Base, run_migrations
from models import Capability, Hospital, User


def _isolated_session_factory(tmp_path: Path, name: str):
    db_path = tmp_path / f"{name}.db"
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False}, future=True)
    Base.metadata.create_all(bind=eng)
    run_migrations(eng)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=eng, future=True)
    return eng, factory


def test_demo_seed_is_idempotent(tmp_path: Path, monkeypatch):
    import demo_seed

    eng, factory = _isolated_session_factory(tmp_path, "demo")
    monkeypatch.setattr(demo_seed, "SessionLocal", factory)
    monkeypatch.setattr(demo_seed, "init_db", lambda: None)

    first = demo_seed.seed_scenarios()
    assert first["created_hospitals"] > 0
    assert first["created_users"] > 0

    second = demo_seed.seed_scenarios()
    assert second["created_hospitals"] == 0
    assert second["created_capabilities"] == 0
    assert second["created_users"] == 0
    assert second["total_hospitals"] == first["total_hospitals"]

    db = factory()
    try:
        assert db.query(User).filter(User.username == "demo_admin").first() is not None
        assert db.query(User).filter(User.username == "demo_staff_central").first() is not None
        assert db.query(Hospital).filter(Hospital.is_demo.is_(True)).count() == first["total_hospitals"]
    finally:
        db.close()
        eng.dispose()


def test_tn_public_hospitals_seed_never_fabricates_availability(tmp_path: Path, monkeypatch):
    import tn_hospitals_seed

    eng, factory = _isolated_session_factory(tmp_path, "tn")
    monkeypatch.setattr(tn_hospitals_seed, "SessionLocal", factory)
    monkeypatch.setattr(tn_hospitals_seed, "init_db", lambda: None)

    first = tn_hospitals_seed.seed_tamil_nadu_hospitals("Chennai")
    assert first["created_hospitals"] > 0

    second = tn_hospitals_seed.seed_tamil_nadu_hospitals("Chennai")
    assert second["created_hospitals"] == 0

    db = factory()
    try:
        caps = db.query(Capability).all()
        assert len(caps) > 0
        assert all(c.status == "unknown" for c in caps)
        assert all(c.last_updated_at is None for c in caps)
        assert all(c.source == "public_directory_unverified" for c in caps)
    finally:
        db.close()
        eng.dispose()


def test_india_public_hospitals_seed_never_fabricates_availability(tmp_path: Path, monkeypatch):
    import india_hospitals_seed

    eng, factory = _isolated_session_factory(tmp_path, "india")
    monkeypatch.setattr(india_hospitals_seed, "SessionLocal", factory)
    monkeypatch.setattr(india_hospitals_seed, "init_db", lambda: None)

    first = india_hospitals_seed.seed_india_hospitals()
    assert first["created_hospitals"] > 0

    second = india_hospitals_seed.seed_india_hospitals()
    assert second["created_hospitals"] == 0

    db = factory()
    try:
        caps = db.query(Capability).all()
        assert len(caps) > 0
        assert all(c.status == "unknown" for c in caps)
        assert all(c.last_updated_at is None for c in caps)
        assert all(c.source == "public_directory_unverified" for c in caps)
    finally:
        db.close()
        eng.dispose()
