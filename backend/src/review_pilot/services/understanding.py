import logging
import secrets
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from review_pilot.analysis.skip_rules import skip_reason
from review_pilot.core.config import settings
from review_pilot.core.exceptions import AnalysisErrorCode
from review_pilot.models import AnalysisStatus, FileReview, RepositorySetting, ReviewTicket
from review_pilot.workflows import temporal_client

logger = logging.getLogger(__name__)


@dataclass
class PRSize:
    files: int
    changed_lines: int

    @property
    def over_limit(self) -> bool:
        return (
            self.files > settings.understanding_max_files
            or self.changed_lines > settings.understanding_max_changed_lines
        )


async def is_understanding_active(ticket: ReviewTicket) -> bool:
    """Whether an understanding run is genuinely in progress (not abandoned)."""
    if ticket.understanding_status not in (AnalysisStatus.PENDING, AnalysisStatus.RUNNING):
        return False
    if not ticket.understanding_workflow_id:
        return False
    try:
        return await temporal_client.is_workflow_running(ticket.understanding_workflow_id)
    except Exception:
        logger.warning("Could not describe workflow %s", ticket.understanding_workflow_id, exc_info=True)
        return True


async def measure_pr(db: AsyncSession, ticket: ReviewTicket) -> PRSize:
    """Size of the part of the PR the AI would read (skipped files excluded)."""
    rows = (await db.execute(select(FileReview).where(FileReview.ticket_id == ticket.id))).scalars()
    files = [f for f in rows if skip_reason(f.file_path, f.diff) is None]
    return PRSize(files=len(files), changed_lines=sum(f.additions + f.deletions for f in files))


async def get_saved_path(db: AsyncSession, repository: str) -> str | None:
    row = (
        await db.execute(select(RepositorySetting).where(RepositorySetting.repository == repository))
    ).scalar_one_or_none()
    return row.local_path if row else None


async def save_path(db: AsyncSession, repository: str, local_path: str) -> None:
    row = (
        await db.execute(select(RepositorySetting).where(RepositorySetting.repository == repository))
    ).scalar_one_or_none()
    if row is None:
        db.add(RepositorySetting(repository=repository, local_path=local_path))
    else:
        row.local_path = local_path
    await db.commit()


def new_expectation_id(existing: set[str]) -> str:
    while True:
        candidate = f"e{secrets.token_hex(2)}"
        if candidate not in existing:
            return candidate


async def start_understanding(
    ticket: ReviewTicket,
    db: AsyncSession,
    provider: str,
    local_path: str | None,
    remote: str | None,
    recheck: bool,
) -> None:
    """Mark the ticket pending, then start the workflow; start failures are recorded."""
    workflow_id = f"understanding-{ticket.id}-{uuid.uuid4()}"
    ticket.understanding_status = AnalysisStatus.PENDING
    ticket.understanding_error = None
    ticket.understanding_workflow_id = workflow_id
    await db.commit()
    try:
        await temporal_client.start_understanding_workflow(
            str(ticket.id),
            workflow_id,
            provider=provider,
            local_path=local_path,
            remote=remote,
            recheck=recheck,
        )
    except Exception:
        logger.exception("Failed to start understanding workflow for ticket %s", ticket.id)
        ticket.understanding_status = AnalysisStatus.FAILED
        ticket.understanding_error = AnalysisErrorCode.START_FAILED.value
        await db.commit()
