import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from review_pilot.core.exceptions import AnalysisErrorCode
from review_pilot.models import AnalysisStatus, ReviewTicket
from review_pilot.workflows import temporal_client

logger = logging.getLogger(__name__)


async def is_findings_active(ticket: ReviewTicket) -> bool:
    """Whether an AI review run is genuinely in progress (not abandoned)."""
    if ticket.findings_status not in (AnalysisStatus.PENDING, AnalysisStatus.RUNNING):
        return False
    if not ticket.findings_workflow_id:
        return False
    try:
        return await temporal_client.is_workflow_running(ticket.findings_workflow_id)
    except Exception:
        logger.warning("Could not describe workflow %s", ticket.findings_workflow_id, exc_info=True)
        return True


async def start_findings(
    ticket: ReviewTicket,
    db: AsyncSession,
    provider: str,
    local_path: str | None,
    remote: str | None,
    mode: str,
) -> None:
    """Mark the ticket pending, then start the workflow; start failures are recorded."""
    workflow_id = f"findings-{ticket.id}-{uuid.uuid4()}"
    ticket.findings_status = AnalysisStatus.PENDING
    ticket.findings_error = None
    ticket.findings_workflow_id = workflow_id
    ticket.findings_mode = mode
    await db.commit()
    try:
        await temporal_client.start_findings_workflow(
            str(ticket.id),
            workflow_id,
            provider=provider,
            local_path=local_path,
            remote=remote,
            mode=mode,
        )
    except Exception:
        logger.exception("Failed to start findings workflow for ticket %s", ticket.id)
        ticket.findings_status = AnalysisStatus.FAILED
        ticket.findings_error = AnalysisErrorCode.START_FAILED.value
        await db.commit()
