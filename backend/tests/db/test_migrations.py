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
    },
    "file_reviews": {
        "id",
        "ticket_id",
        "file_path",
        "status",
        "risk_score",
        "importance",
        "reviewed_at",
    },
    "ai_conversations": {"id", "ticket_id", "file_id", "created_at", "updated_at"},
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
