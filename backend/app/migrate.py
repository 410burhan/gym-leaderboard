"""Idempotent schema upgrade run on startup.

`Base.metadata.create_all` creates new tables but never alters existing ones,
and this project has no Alembic. So new columns on tables that already exist
in Supabase are added here with `ADD COLUMN IF NOT EXISTS` (Postgres only -
the SQLite test database is always created fresh with the new columns).
"""
import logging

from sqlalchemy import text

from app.database import Base, engine
from app import models  # noqa: F401 - registers all models on Base.metadata

log = logging.getLogger("migrate")

POSTGRES_ALTERS = [
    "ALTER TABLE workout_logs ADD COLUMN IF NOT EXISTS muscles JSON",
    "ALTER TABLE workout_logs ADD COLUMN IF NOT EXISTS is_cardio BOOLEAN NOT NULL DEFAULT FALSE",
    "ALTER TABLE workout_logs ADD COLUMN IF NOT EXISTS calories INTEGER",
    "ALTER TABLE workout_logs ADD COLUMN IF NOT EXISTS media JSON",
    # Old rows were logged as 'cardio' with minutes - keep them flagged as cardio.
    "UPDATE workout_logs SET is_cardio = TRUE WHERE body_part = 'cardio' AND is_cardio = FALSE",
]


def run() -> None:
    Base.metadata.create_all(engine)
    if engine.dialect.name != "postgresql":
        return
    with engine.begin() as conn:
        for stmt in POSTGRES_ALTERS:
            conn.execute(text(stmt))
    log.info("schema up to date")
