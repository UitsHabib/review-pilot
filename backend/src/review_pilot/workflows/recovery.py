import logging
from datetime import datetime

from sqlalchemy import select

from review_pilot.analysis.worktree import sweep_worktrees
from review_pilot.core.exceptions import AnalysisErrorCode, IngestionErrorCode
from review_pilot.db.session import AsyncSessionLocal
from review_pilot.models import AnalysisStatus, IngestionStatus, ReviewTicket, WorkflowExecution

logger = logging.getLogger(__name__)

_ANALYSIS_RUNNING = (AnalysisStatus.PENDING, AnalysisStatus.RUNNING)


async def mark_interrupted_jobs() -> None:
    """Startup: tasks from a previous process cannot be resumed; mark them failed so they can be retried."""
    async with AsyncSessionLocal() as session:
        tickets = (
            (await session.execute(select(ReviewTicket)))
            .scalars()
            .all()
        )
        changed = False
        for ticket in tickets:
            if ticket.ingestion_status in (IngestionStatus.PENDING, IngestionStatus.RUNNING):
                ticket.ingestion_status = IngestionStatus.FAILED
                ticket.ingestion_error = IngestionErrorCode.INTERRUPTED.value
                changed = True
            if ticket.analysis_status in _ANALYSIS_RUNNING:
                ticket.analysis_status = AnalysisStatus.FAILED
                ticket.analysis_error = AnalysisErrorCode.INTERRUPTED.value
                changed = True
            if ticket.understanding_status in _ANALYSIS_RUNNING:
                ticket.understanding_status = AnalysisStatus.FAILED
                ticket.understanding_error = AnalysisErrorCode.INTERRUPTED.value
                changed = True
            if ticket.findings_status in _ANALYSIS_RUNNING:
                ticket.findings_status = AnalysisStatus.FAILED
                ticket.findings_error = AnalysisErrorCode.INTERRUPTED.value
                changed = True

        executions = (
            (
                await session.execute(
                    select(WorkflowExecution).where(
                        WorkflowExecution.status.in_(["PENDING", "RUNNING"])
                    )
                )
            )
            .scalars()
            .all()
        )
        for execution in executions:
            execution.status = "FAILED"
            execution.updated_at = datetime.utcnow()
            changed = True
        if changed:
            await session.commit()
            logger.info("Marked interrupted background jobs as failed")


async def sweep_stale_worktrees(paths: list[str]) -> None:
    await sweep_worktrees(paths)
