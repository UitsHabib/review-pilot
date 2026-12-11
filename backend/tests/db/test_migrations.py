import pytest
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import AsyncEngine

EXPECTED_COLUMNS = {
    "review_tickets": {
        "id",
        "pr_url",
        "github_pr_id",
        "repository",
        "title",
        "author",
        "status",
        "priority",
        "created_at",
        "started_at",
        "completed_at",
        "description",
        "additions",
        "deletions",
        "head_sha",
        "ingestion_status",
        "ingestion_error",
        "analysis_status",
        "analysis_error",
        "analysis_workflow_id",
        "analysis_summary",
        "analysis_areas",
        "understanding_status",
        "understanding_error",
        "understanding_workflow_id",
        "understanding_brief",
    },
    "review_steps": {
        "id",
        "ticket_id",
        "position",
        "title",
        "reason",
        "file_path",
        "ranges",
        "note",
        "done",
    },
    "repository_settings": {"id", "repository", "local_path", "updated_at"},
    "file_reviews": {
        "role",
        "contribution",
        "id",
        "ticket_id",
        "file_path",
        "status",
        "risk_score",
        "importance",
        "reviewed_at",
        "change_type",
        "additions",
        "deletions",
        "previous_path",
        "diff",
        "diff_truncated",
        "rationale",
        "analysis_status",
        "analysis_error",
    },
    "analysis_logs": {"id", "ticket_id", "message", "created_at"},
    "review_comments": {
        "id",
        "ticket_id",
        "file_path",
        "start_line",
        "end_line",
        "body",
        "created_at",
        "posted_at",
        "github_url",
    },
    "review_findings": {
        "id",
        "ticket_id",
        "position",
        "severity",
        "category",
        "title",
        "description",
        "suggestion",
        "file_path",
        "start_line",
        "end_line",
        "done",
        "dismissed",
    },
    "pr_commits": {"id", "ticket_id", "sha", "message", "author"},
    "ai_conversations": {"id", "ticket_id", "file_id", "created_at", "updated_at"},
    "ai_usage": {
        "id",
        "ticket_id",
        "stage",
        "label",
        "provider",
        "model",
        "cost_usd",
        "aic",
        "premium_requests",
        "input_tokens",
        "output_tokens",
        "cache_read_tokens",
        "cache_write_tokens",
        "source",
        "created_at",
    },
    "workflow_executions": {
        "id",
        "ticket_id",
        "workflow_id",
        "run_id",
        "workflow_type",
        "status",
        "created_at",
        "updated_at",
    },
}


async def _schema(engine: AsyncEngine) -> dict[str, set[str]]:
    def read(conn):  # type: ignore[no-untyped-def]
        inspector = inspect(conn)
        return {
            table: {col["name"] for col in inspector.get_columns(table)}
            for table in inspector.get_table_names()
        }

    async with engine.connect() as conn:
        return await conn.run_sync(read)


@pytest.mark.asyncio
async def test_migrations_upgrade(async_engine: AsyncEngine) -> None:
    """Test that the schema creates expected tables."""
    schema = await _schema(async_engine)
    missing = set(EXPECTED_COLUMNS) - set(schema)
    assert not missing, f"Missing tables: {missing}"


@pytest.mark.asyncio
@pytest.mark.parametrize("table", sorted(EXPECTED_COLUMNS))
async def test_table_structure(async_engine: AsyncEngine, table: str) -> None:
    """Test each table has expected columns."""
    schema = await _schema(async_engine)
    missing = EXPECTED_COLUMNS[table] - schema[table]
    assert not missing, f"Missing columns in {table}: {missing}"


def test_migration_002_backfills_legacy_tickets_and_dedupes_files() -> None:
    """Pre-existing tickets end up failed/'legacy' so the UI does not poll forever."""
    import importlib.util
    from pathlib import Path

    import sqlalchemy as sa

    path = Path(__file__).parents[2] / "alembic" / "versions" / "002_pr_ingestion.py"
    spec = importlib.util.spec_from_file_location("migration_002", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.down_revision == "001"

    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(
            sa.text(
                "CREATE TABLE review_tickets (id TEXT PRIMARY KEY, "
                "ingestion_status TEXT DEFAULT 'pending', ingestion_error TEXT)"
            )
        )
        conn.execute(sa.text("INSERT INTO review_tickets (id) VALUES ('t1')"))
        conn.execute(
            sa.text(
                "CREATE TABLE file_reviews (id TEXT PRIMARY KEY, ticket_id TEXT, file_path TEXT)"
            )
        )
        conn.execute(
            sa.text(
                "INSERT INTO file_reviews VALUES ('a', 't1', 'x.py'), ('b', 't1', 'x.py'), "
                "('c', 't1', 'y.py')"
            )
        )

        conn.execute(sa.text(module.BACKFILL_LEGACY_SQL))
        conn.execute(sa.text(module.DEDUPE_FILE_REVIEWS_SQL))

        row = conn.execute(
            sa.text("SELECT ingestion_status, ingestion_error FROM review_tickets")
        ).one()
        assert tuple(row) == ("failed", "legacy")
        remaining = conn.execute(sa.text("SELECT id FROM file_reviews ORDER BY id")).scalars().all()
        assert remaining == ["b", "c"]
