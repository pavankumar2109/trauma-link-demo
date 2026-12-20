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
    Apply safe, idempotent SQLite schema migrations without deleting existing data.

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

    return applied_now


def init_db() -> None:
    """Create all database tables and run idempotent migrations."""
    import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    run_migrations(engine)
