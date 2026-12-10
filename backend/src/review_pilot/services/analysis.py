import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from review_pilot.core.exceptions import AnalysisErrorCode
from review_pilot.models import AnalysisStatus, ReviewTicket
from review_pilot.workflows import temporal_client

logger = logging.getLogger(__name__)


async def is_analysis_active(ticket: ReviewTicket) -> bool:
    """Whether an analysis run is genuinely in progress (not abandoned)."""
    if ticket.analysis_status not in (AnalysisStatus.PENDING, AnalysisStatus.RUNNING):
        return False
    if not ticket.analysis_workflow_id:
        return False
    try:
        return await temporal_client.is_workflow_running(ticket.analysis_workflow_id)
    except Exception:
        logger.warning(
            "Could not describe workflow %s", ticket.analysis_workflow_id, exc_info=True
        )
        return True


async def start_analysis(
    ticket: ReviewTicket, db: AsyncSession, failed_only: bool, provider: str = "claude"
) -> None:
    """Mark the ticket pending, then start the analysis workflow; start failures are recorded."""
    workflow_id = f"file-analysis-{ticket.id}-{uuid.uuid4()}"
    ticket.analysis_status = AnalysisStatus.PENDING
    ticket.analysis_error = None
    ticket.analysis_workflow_id = workflow_id
    await db.commit()

    try:
        await temporal_client.start_file_analysis_workflow(
            str(ticket.id), workflow_id, failed_only=failed_only, provider=provider
        )
    except Exception:
        logger.exception("Failed to start analysis workflow for ticket %s", ticket.id)
        ticket.analysis_status = AnalysisStatus.FAILED
        ticket.analysis_error = AnalysisErrorCode.START_FAILED.value
        await db.commit()
