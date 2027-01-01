"""One-off copy of every ReviewPilot row from Postgres into the SQLite database, preserving ids.

Usage (from backend/):
    RP_SOURCE_DATABASE_URL=postgresql+psycopg://user:password@127.0.0.1:54330/review_pilot \
        uv run --with 'psycopg[binary]' python scripts/migrate_from_postgres.py

Target is whatever RP_DATABASE_URL resolves to (default: the SQLite DB in the per-user data dir),
which must already be migrated to the current schema (`uv run alembic upgrade head`).
"""
import os
import sys
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from uuid import UUID

from sqlalchemy import create_engine, func, select

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from review_pilot import models  # noqa: F401,E402  (populates Base.metadata)
from review_pilot.core.config import settings  # noqa: E402
from review_pilot.db.base import Base  # noqa: E402
from review_pilot.migrate import run_migrations  # noqa: E402

SOURCE_URL = os.environ.get(
    "RP_SOURCE_DATABASE_URL",
    "postgresql+psycopg://user:password@127.0.0.1:54330/review_pilot",
)


def _sync_url(url: str) -> str:
    return url.replace("sqlite+aiosqlite", "sqlite+pysqlite")


def normalise(value):
    """Repr-stable value for cross-engine comparison."""
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            value = value.astimezone(timezone.utc).replace(tzinfo=None)
        return value.isoformat(timespec="microseconds")
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dict):
        return {k: normalise(v) for k, v in value.items()}
    if isinstance(value, list):
        return [normalise(v) for v in value]
    return value


def fetch(engine, table):
    with engine.connect() as conn:
        rows = conn.execute(select(table)).mappings().all()
    ordered = sorted(rows, key=lambda row: str(row[table.c.id]))
    return [dict(row) for row in ordered]


def snapshot(engine, table):
    """Normalised rows for cross-engine comparison."""
    return [{c.name: normalise(row[c.name]) for c in table.columns} for row in fetch(engine, table)]


def main() -> None:
    src = create_engine(SOURCE_URL)
    run_migrations()
    dst = create_engine(_sync_url(settings.database_url))
    if dst.dialect.name != "sqlite":
        sys.exit(f"target must be SQLite, got {settings.database_url}")

    with dst.connect() as conn:
        existing = {
            t.name: conn.execute(select(func.count()).select_from(t)).scalar()
            for t in Base.metadata.sorted_tables
        }
    non_empty = {name: n for name, n in existing.items() if n}
    if non_empty:
        sys.exit(f"target database is not empty: {non_empty}")

    total = 0
    with dst.begin() as conn:
        for table in Base.metadata.sorted_tables:
            rows = fetch(src, table)
            if rows:
                conn.execute(table.insert(), rows)
            total += len(rows)
            print(f"{table.name}: {len(rows)} rows")

    # verify every row of every table survived unchanged
    for table in Base.metadata.sorted_tables:
        assert snapshot(src, table) == snapshot(dst, table), f"mismatch in {table.name}"
    print(f"OK: {total} rows copied and verified identical")


if __name__ == "__main__":
    main()
