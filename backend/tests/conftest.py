import pytest
import sys
from unittest.mock import patch, AsyncMock
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker

from review_pilot.db.base import Base
from review_pilot.db.session import get_db

# Mock the subprocess manager to avoid CLI validation at startup
with patch("review_pilot.main.subprocess_manager") as mock_subprocess:
    mock_subprocess.run_command = AsyncMock(return_value=type('ProcessResult', (), {
        'exit_code': 0,
        'stdout': 'version 1.0.0',
        'stderr': '',
    })())
    from review_pilot.main import create_app


@pytest.fixture
async def async_engine():
    """Create test database engine."""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
        future=True,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
async def async_session_factory(async_engine):
    """Create async session factory."""
    return async_sessionmaker(async_engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture
async def async_db_session(async_session_factory):
    """Create test database session."""
    async with async_session_factory() as session:
        yield session


@pytest.fixture
def app(async_db_session):
    """Create test FastAPI app."""
    app = create_app()

    async def override_get_db():
        yield async_db_session

    app.dependency_overrides[get_db] = override_get_db
    return app


@pytest.fixture
def client(app):
    """Create test client."""
    return TestClient(app)
