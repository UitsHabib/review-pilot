import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from review_pilot.core.config import settings
from review_pilot.core.exceptions import IngestionErrorCode
from review_pilot.models import IngestionStatus, ReviewTicket
from review_pilot.repositories import WorkflowExecutionRepository
from review_pilot.repositories.workflow_execution_repository import WORKFLOW_TYPE_PR_ANALYSIS
from review_pilot.workflows import workflow_client

logger = logging.getLogger(__name__)


async def start_ingestion(ticket: ReviewTicket, db: AsyncSession) -> None:
    """Record a pending execution, then start the ingestion workflow.

    The execution row is committed before the workflow starts so the workflow's
    first activity always finds it. Start failures are recorded on the ticket.
    """
    workflow_id = f"pr-analysis-{ticket.id}-{uuid.uuid4()}"
    workflow_repo = WorkflowExecutionRepository(db)
    execution = await workflow_repo.create(
        ticket_id=ticket.id,
        workflow_id=workflow_id,
        run_id=None,
        workflow_type=WORKFLOW_TYPE_PR_ANALYSIS,
        status="PENDING",
    )
    ticket.ingestion_status = IngestionStatus.PENDING
    ticket.ingestion_error = None
    await db.commit()

    try:
        await workflow_client.start_pr_analysis_workflow(
            str(ticket.id), str(ticket.pr_url), workflow_id=workflow_id
        )
    except Exception:
        logger.exception("Failed to start PR ingestion workflow for ticket %s", ticket.id)
        ticket.ingestion_status = IngestionStatus.FAILED
        ticket.ingestion_error = IngestionErrorCode.START_FAILED.value
        execution.status = "FAILED"
        execution.updated_at = datetime.utcnow()
        await db.commit()


async def is_ingestion_stale(ticket: ReviewTicket, db: AsyncSession) -> bool:
    """A running ingestion is stale if its last update is old or the background task is gone."""
    execution = await WorkflowExecutionRepository(db).get_latest_for_ticket(ticket.id)
    if execution is None:
        return True

    threshold = timedelta(seconds=settings.ingestion_stale_after_seconds)
    if datetime.utcnow() - execution.updated_at > threshold:
        return True

    try:
        return not await workflow_client.is_workflow_running(str(execution.workflow_id))
    except Exception:
        logger.warning("Could not describe workflow %s", execution.workflow_id, exc_info=True)
        return False


async def mark_ingestion_failed(
    ticket: ReviewTicket, db: AsyncSession, code: IngestionErrorCode
) -> None:
    ticket.ingestion_status = IngestionStatus.FAILED
    ticket.ingestion_error = code.value
    execution = await WorkflowExecutionRepository(db).get_latest_for_ticket(ticket.id)
    if execution is not None:
        execution.status = "FAILED"
        execution.updated_at = datetime.utcnow()
    await db.commit()
