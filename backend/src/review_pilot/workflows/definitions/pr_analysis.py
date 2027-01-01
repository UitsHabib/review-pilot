import asyncio
import logging
import uuid
from dataclasses import dataclass
from typing import Any

from review_pilot.core.exceptions import ApplicationError, IngestionErrorCode
from review_pilot.workflows.activities import (
    fetch_pr_metadata,
    persist_files,
    persist_metadata,
    update_status,
)
from review_pilot.workflows.retry import call

logger = logging.getLogger(__name__)

_KNOWN_CODES = {code.value for code in IngestionErrorCode}


@dataclass
class PRAnalysisInput:
    ticket_id: str
    pr_url: str


@dataclass
class PRAnalysisResult:
    pr_url: str
    title: str
    author: str
    pr_number: int
    repository: str
    files_count: int
    commits_count: int


def _failure_code(exc: BaseException) -> str:
    if isinstance(exc, ApplicationError) and exc.type in _KNOWN_CODES:
        return exc.type
    if isinstance(exc, TimeoutError):
        return IngestionErrorCode.TIMEOUT.value
    return IngestionErrorCode.UNKNOWN.value


async def run_pr_analysis(params: PRAnalysisInput, workflow_id: str) -> PRAnalysisResult:
    """Ingest a GitHub PR into the database."""
    run_id = str(uuid.uuid4())
    status_retry: dict[str, Any] = {"attempts": 3, "max_interval": 10.0}
    activity_retry: dict[str, Any] = {"attempts": 3, "max_interval": 60.0}

    try:
        await call(update_status, params.ticket_id, workflow_id, run_id, "running", None, **status_retry)
        metadata = await call(fetch_pr_metadata, params.pr_url, **activity_retry)
        await call(persist_metadata, params.ticket_id, metadata, **activity_retry)
        files = await call(persist_files, params.ticket_id, params.pr_url, **activity_retry)
        await call(
            update_status, params.ticket_id, workflow_id, run_id, "completed", None, **status_retry
        )
    except (Exception, asyncio.CancelledError) as exc:
        code = _failure_code(exc)
        try:
            await asyncio.shield(
                call(
                    update_status,
                    params.ticket_id,
                    workflow_id,
                    run_id,
                    "failed",
                    code,
                    **status_retry,
                )
            )
        except Exception:
            logger.exception("Failed to record ingestion failure for ticket %s", params.ticket_id)
        raise

    return PRAnalysisResult(
        pr_url=params.pr_url,
        title=metadata.title,
        author=metadata.author,
        pr_number=metadata.pr_number,
        repository=metadata.repository,
        files_count=files.created + files.updated,
        commits_count=len(metadata.commits),
    )
