import asyncio
import json
import logging
from datetime import datetime

from sqlalchemy import select

from review_pilot.core.config import settings
from review_pilot.db.session import AsyncSessionLocal
from review_pilot.models import IngestionStatus, ReviewTicket, ReviewTicketStatus
from review_pilot.providers.ai import subprocess_manager

logger = logging.getLogger(__name__)

SYNC_INTERVAL_SECONDS = 300


async def _is_merged(pr_url: str) -> bool:
    result = await subprocess_manager.run_command(
        [settings.github_cli_path, "pr", "view", pr_url, "--json", "mergedAt"],
        timeout=settings.gh_timeout_seconds,
    )
    if result.exit_code != 0:
        return False
    return bool(json.loads(result.stdout).get("mergedAt"))


async def sync_merged_tickets() -> int:
    """Mark tickets whose PR has been merged on GitHub as completed.

    Returns how many tickets were updated. Failures on one ticket don't stop the rest.
    """
    async with AsyncSessionLocal() as session:
        tickets = (
            (
                await session.execute(
                    select(ReviewTicket).where(
                        ReviewTicket.status != ReviewTicketStatus.COMPLETED,
                        ReviewTicket.ingestion_status == IngestionStatus.COMPLETED,
                    )
                )
            )
            .scalars()
            .all()
        )
        updated = 0
        for ticket in tickets:
            try:
                merged = await _is_merged(ticket.pr_url)
            except Exception:
                logger.warning("Could not check merge state of %s", ticket.pr_url, exc_info=True)
                continue
            if merged:
                ticket.status = ReviewTicketStatus.COMPLETED
                if ticket.completed_at is None:
                    ticket.completed_at = datetime.utcnow()
                updated += 1
        await session.commit()
    return updated


async def run_merge_sync_loop() -> None:
    while True:
        try:
            count = await sync_merged_tickets()
            if count:
                logger.info("Marked %d merged PR ticket(s) as completed", count)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Merge sync failed")
        await asyncio.sleep(SYNC_INTERVAL_SECONDS)
