import logging

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from temporalio.exceptions import ApplicationError

from review_pilot.core.exceptions import IngestionErrorCode
from review_pilot.models import IngestionStatus, ReviewTicket
from review_pilot.workflows.activities.github_service import (
    fetch_head_sha,
    fetch_pr_metadata,
    persist_files,
)
from review_pilot.workflows.activities.persistence import persist_metadata

logger = logging.getLogger(__name__)


async def ensure_fresh(ticket: ReviewTicket, db: AsyncSession) -> bool:
    """Make the stored PR diff match the PR's current head before an analysis reads it.

    Re-ingests inline when the head moved (or was never recorded). Returns whether it did.
    Raises a 502 rather than letting an analysis run on a diff that may be out of date.
    """
    try:
        live_sha = await fetch_head_sha(ticket.pr_url)
    except ApplicationError as exc:
        logger.warning("Could not read the head of %s: %s", ticket.pr_url, exc)
        raise _unavailable(exc.message) from exc
    if live_sha and live_sha == ticket.head_sha:
        return False

    ticket.ingestion_status = IngestionStatus.RUNNING
    ticket.ingestion_error = None
    await db.commit()
    try:
        metadata = await fetch_pr_metadata(ticket.pr_url)
        await persist_metadata(str(ticket.id), metadata)
        await persist_files(str(ticket.id), ticket.pr_url)
    except Exception as exc:
        logger.exception("Could not refresh PR %s", ticket.pr_url)
        code = exc.type if isinstance(exc, ApplicationError) else None
        await _record_failure(ticket, db, code or IngestionErrorCode.UNKNOWN.value)
        raise _unavailable(str(exc)) from exc

    ticket.ingestion_status = IngestionStatus.COMPLETED
    ticket.ingestion_error = None
    await db.commit()
    await db.refresh(ticket)
    return True


def _unavailable(reason: str) -> HTTPException:
    return HTTPException(
        status_code=502,
        detail=f"Could not fetch the latest changes of the PR from GitHub: {reason}",
    )


async def _record_failure(ticket: ReviewTicket, db: AsyncSession, code: str) -> None:
    await db.rollback()
    ticket.ingestion_status = IngestionStatus.FAILED
    ticket.ingestion_error = code
    await db.commit()
