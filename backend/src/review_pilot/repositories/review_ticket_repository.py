from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from review_pilot.models import ReviewTicket
from review_pilot.repositories.base_repository import BaseRepository


class ReviewTicketRepository(BaseRepository[ReviewTicket]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(ReviewTicket, session)

    async def get_by_pr_url(self, pr_url: str) -> ReviewTicket | None:
        result = await self.session.execute(
            select(ReviewTicket).where(ReviewTicket.pr_url == pr_url)
        )
        return result.scalars().first()

    async def get_all_by_status(self, status: str) -> list[ReviewTicket]:
        result = await self.session.execute(
            select(ReviewTicket).where(ReviewTicket.status == status)
        )
        return list(result.scalars().all())
