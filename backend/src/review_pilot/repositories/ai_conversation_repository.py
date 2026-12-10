from uuid import UUID
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from review_pilot.models import AIConversation
from review_pilot.repositories.base_repository import BaseRepository


class AIConversationRepository(BaseRepository[AIConversation]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(AIConversation, session)

    async def get_all_by_ticket(self, ticket_id: UUID) -> list[AIConversation]:
        result = await self.session.execute(
            select(AIConversation).where(AIConversation.ticket_id == ticket_id)
        )
        return list(result.scalars().all())

    async def get_all_by_file(self, file_id: UUID) -> list[AIConversation]:
        result = await self.session.execute(
            select(AIConversation).where(AIConversation.file_id == file_id)
        )
        return list(result.scalars().all())
