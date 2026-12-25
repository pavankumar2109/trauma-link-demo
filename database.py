"""SQLAlchemy database engine, session management, and safe idempotent migrations."""

from __future__ import annotations

import logging
from typing import Generator, Set

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from config import DATABASE_URL

logger = logging.getLogger("trauma_link.database")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args, future=True)


@event.listens_for(Engine, "connect")
def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
    """Enforce foreign key constraints and WAL mode in SQLite for better concurrency."""
    if DATABASE_URL.startswith("sqlite"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session with safe rollback on error."""
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _column_names(target_engine: Engine, table_name: str) -> Set[str]:
    inspector = inspect(target_engine)
    if not inspector.has_table(table_name):
        return set()
    return {col["name"] for col in inspector.get_columns(table_name)}


def run_migrations(target_engine: Engine | None = None) -> list[str]:
    """
    Apply safe, idempotent SQLite/PostgreSQL schema migrations without deleting existing data.

    Tracks applied migration IDs in `schema_migrations`.
    """
    eng = target_engine or engine
    applied_now: list[str] = []

    with eng.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version VARCHAR(64) PRIMARY KEY,
                    applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        rows = conn.execute(text("SELECT version FROM schema_migrations")).fetchall()
        already_applied = {r[0] for r in rows}

        # Migration 001: Ensure base tables exist
        if "001_initial_schema" not in already_applied:
            import models  # noqa: F401

            Base.metadata.create_all(bind=eng)
            conn.execute(text("INSERT INTO schema_migrations (version) VALUES ('001_initial_schema')"))
            applied_now.append("001_initial_schema")
            logger.info("Applied migration 001_initial_schema")

        # Migration 002: Add honest routing columns to recommendations (non-destructive)
        if "002_recommendation_routing_columns" not in already_applied:
            existing_cols = _column_names(eng, "recommendations")
            alter_statements = []
            if "road_distance_km" not in existing_cols:
                alter_statements.append("ALTER TABLE recommendations ADD COLUMN road_distance_km FLOAT")
            if "straight_line_distance_km" not in existing_cols:
                alter_statements.append("ALTER TABLE recommendations ADD COLUMN straight_line_distance_km FLOAT")
            if "routing_source" not in existing_cols:
                alter_statements.append("ALTER TABLE recommendations ADD COLUMN routing_source VARCHAR(50)")

            for stmt in alter_statements:
                conn.execute(text(stmt))
                logger.info("Executed migration SQL: %s", stmt)

            conn.execute(
                text("INSERT INTO schema_migrations (version) VALUES ('002_recommendation_routing_columns')")
            )
            applied_now.append("002_recommendation_routing_columns")
            logger.info("Applied migration 002_recommendation_routing_columns")

        if "003_incident_status_timeline" not in already_applied:
            incident_columns = _column_names(eng, "incidents")
            if "status" not in incident_columns:
                conn.execute(
                    text("ALTER TABLE incidents ADD COLUMN status VARCHAR(30) NOT NULL DEFAULT 'open'")
                )
            if "status_updated_at" not in incident_columns:
                conn.execute(text("ALTER TABLE incidents ADD COLUMN status_updated_at TIMESTAMP"))
                conn.execute(
                    text("UPDATE incidents SET status_updated_at = created_at WHERE status_updated_at IS NULL")
                )
            id_col_def = (
                "SERIAL PRIMARY KEY"
                if eng.dialect.name == "postgresql"
                else "INTEGER PRIMARY KEY"
            )
            conn.execute(
                text(
                    f"""
                    CREATE TABLE IF NOT EXISTS incident_status_events (
                        id {id_col_def},
                        incident_id INTEGER NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
                        previous_status VARCHAR(30),
                        new_status VARCHAR(30) NOT NULL,
                        changed_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                        note VARCHAR(500),
                        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
            )
            conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_incident_status_events_incident_id "
                    "ON incident_status_events (incident_id)"
                )
            )
            conn.execute(
                text(
                    """
                    INSERT INTO incident_status_events
                        (incident_id, previous_status, new_status, changed_by_id, note, created_at)
                    SELECT i.id, NULL, i.status, NULL,
                           'Status initialized during migration; earlier history is unavailable.',
                           COALESCE(i.status_updated_at, i.created_at, CURRENT_TIMESTAMP)
                    FROM incidents AS i
                    WHERE NOT EXISTS (
                        SELECT 1 FROM incident_status_events AS e WHERE e.incident_id = i.id
                    )
                    """
                )
            )
            conn.execute(
                text("INSERT INTO schema_migrations (version) VALUES ('003_incident_status_timeline')")
            )
            applied_now.append("003_incident_status_timeline")
            logger.info("Applied migration 003_incident_status_timeline")

    return applied_now


def init_db() -> None:
    """Create all database tables and run idempotent migrations."""
    import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    run_migrations(engine)
