from typing import Any
from uuid import UUID
import uuid
from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession
from review_pilot.models import PRCommit
from review_pilot.repositories.base_repository import BaseRepository


class PRCommitRepository(BaseRepository[PRCommit]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(PRCommit, session)

    async def get_all_by_ticket(self, ticket_id: UUID) -> list[PRCommit]:
        result = await self.session.execute(
            select(PRCommit).where(PRCommit.ticket_id == ticket_id)
        )
        return list(result.scalars().all())

    async def replace_commits(self, ticket_id: UUID, commits: list[dict[str, Any]]) -> int:
        await self.session.execute(delete(PRCommit).where(PRCommit.ticket_id == ticket_id))
        unique: dict[str, dict[str, Any]] = {c["sha"]: c for c in commits}
        rows = [{"id": uuid.uuid4(), "ticket_id": ticket_id, **c} for c in unique.values()]
        if rows:
            await self.session.execute(insert(PRCommit), rows)
        await self.session.flush()
        return len(rows)
