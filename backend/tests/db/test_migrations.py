import pytest
from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.asyncio
async def test_migrations_upgrade(async_db_session: AsyncSession) -> None:
    """Test that migrations create expected tables."""
    result = await async_db_session.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema='public'"
    )
    tables = {row[0] for row in result.fetchall()}

    # Verify all expected tables exist
    expected_tables = {
        "review_tickets",
        "file_reviews",
        "ai_conversations",
        "workflow_executions",
    }
    assert expected_tables.issubset(tables), f"Missing tables: {expected_tables - tables}"


@pytest.mark.asyncio
async def test_review_tickets_table_structure(async_db_session: AsyncSession) -> None:
    """Test review_tickets table has expected columns."""
    result = await async_db_session.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name='review_tickets' AND table_schema='public'"
    )
    columns = {row[0] for row in result.fetchall()}

    expected_columns = {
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
    }
    assert expected_columns.issubset(columns), f"Missing columns: {expected_columns - columns}"


@pytest.mark.asyncio
async def test_file_reviews_table_structure(async_db_session: AsyncSession) -> None:
    """Test file_reviews table has expected columns."""
    result = await async_db_session.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name='file_reviews' AND table_schema='public'"
    )
    columns = {row[0] for row in result.fetchall()}

    expected_columns = {
        "id",
        "ticket_id",
        "file_path",
        "status",
        "risk_score",
        "importance",
        "reviewed_at",
    }
    assert expected_columns.issubset(columns), f"Missing columns: {expected_columns - columns}"


@pytest.mark.asyncio
async def test_ai_conversations_table_structure(async_db_session: AsyncSession) -> None:
    """Test ai_conversations table has expected columns."""
    result = await async_db_session.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name='ai_conversations' AND table_schema='public'"
    )
    columns = {row[0] for row in result.fetchall()}

    expected_columns = {"id", "ticket_id", "file_id", "created_at", "updated_at"}
    assert expected_columns.issubset(columns), f"Missing columns: {expected_columns - columns}"


@pytest.mark.asyncio
async def test_workflow_executions_table_structure(async_db_session: AsyncSession) -> None:
    """Test workflow_executions table has expected columns."""
    result = await async_db_session.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name='workflow_executions' AND table_schema='public'"
    )
    columns = {row[0] for row in result.fetchall()}

    expected_columns = {
        "id",
        "ticket_id",
        "workflow_id",
        "run_id",
        "workflow_type",
        "status",
        "created_at",
        "updated_at",
    }
    assert expected_columns.issubset(columns), f"Missing columns: {expected_columns - columns}"
