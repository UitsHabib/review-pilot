from uuid import UUID
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from review_pilot.models import AnalysisStatus, IngestionStatus, ReviewTicket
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

    async def try_begin_ingestion(self, ticket_id: UUID) -> bool:
        """Atomically claim the ticket for ingestion unless a run is in progress."""
        result = await self.session.execute(
            update(ReviewTicket)
            .where(
                ReviewTicket.id == ticket_id,
                ReviewTicket.ingestion_status != IngestionStatus.RUNNING,
            )
            .values(ingestion_status=IngestionStatus.PENDING, ingestion_error=None)
            .execution_options(synchronize_session=False)
        )
        await self.session.commit()
        return bool(result.rowcount)

    async def try_begin_analysis(self, ticket_id: UUID) -> bool:
        """Atomically claim the ticket for analysis unless a run is pending or running."""
        result = await self.session.execute(
            update(ReviewTicket)
            .where(
                ReviewTicket.id == ticket_id,
                ReviewTicket.analysis_status.not_in(
                    [AnalysisStatus.PENDING, AnalysisStatus.RUNNING]
                ),
            )
            .values(analysis_status=AnalysisStatus.PENDING, analysis_error=None)
            .execution_options(synchronize_session=False)
        )
        await self.session.commit()
        return bool(result.rowcount)

    async def try_begin_findings(self, ticket_id: UUID) -> bool:
        """Atomically claim the ticket for an AI review unless a run is pending or running."""
        result = await self.session.execute(
            update(ReviewTicket)
            .where(
                ReviewTicket.id == ticket_id,
                ReviewTicket.findings_status.not_in([AnalysisStatus.PENDING, AnalysisStatus.RUNNING]),
            )
            .values(findings_status=AnalysisStatus.PENDING, findings_error=None)
            .execution_options(synchronize_session=False)
        )
        await self.session.commit()
        return bool(result.rowcount)

    async def try_begin_understanding(self, ticket_id: UUID) -> bool:
        """Atomically claim the ticket for understanding unless a run is pending or running."""
        result = await self.session.execute(
            update(ReviewTicket)
            .where(
                ReviewTicket.id == ticket_id,
                ReviewTicket.understanding_status.not_in(
                    [AnalysisStatus.PENDING, AnalysisStatus.RUNNING]
                ),
            )
            .values(understanding_status=AnalysisStatus.PENDING, understanding_error=None)
            .execution_options(synchronize_session=False)
        )
        await self.session.commit()
        return bool(result.rowcount)
