from uuid import UUID
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from review_pilot.models import FileReview
from review_pilot.repositories.base_repository import BaseRepository


class FileReviewRepository(BaseRepository[FileReview]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(FileReview, session)

    async def get_all_by_ticket(self, ticket_id: UUID) -> list[FileReview]:
        result = await self.session.execute(
            select(FileReview).where(FileReview.ticket_id == ticket_id)
        )
        return list(result.scalars().all())

    async def get_by_ticket_and_path(
        self, ticket_id: UUID, file_path: str
    ) -> FileReview | None:
        result = await self.session.execute(
            select(FileReview).where(
                (FileReview.ticket_id == ticket_id)
                and (FileReview.file_path == file_path)
            )
        )
        return result.scalars().first()
