import asyncio
import signal
import logging
from temporalio.client import Client
from temporalio.worker import Worker

from review_pilot.core import event_loop
from review_pilot.core.config import TASK_QUEUE, settings
from review_pilot.core.logging import setup_logging
from review_pilot.workflows.definitions import (
    FileAnalysisWorkflow,
    FindingsWorkflow,
    PRAnalysisWorkflow,
    UnderstandingWorkflow,
)
from review_pilot.workflows.sandbox import create_workflow_runner
from review_pilot.workflows.activities import (
    finalize_findings,
    mark_findings_failed,
    prepare_findings,
    review_files,
    analyze_file_batch,
    analyze_pr_summary,
    finalize_analysis,
    mark_analysis_failed,
    prepare_analysis,
    fetch_pr_metadata,
    persist_files,
    persist_metadata,
    update_status,
    finalize_understanding,
    mark_understanding_failed,
    plan_review_path,
    prepare_understanding,
    understand_coverage,
    understand_files,
    understand_intent,
)

logger = logging.getLogger(__name__)


class TemporalWorker:
    def __init__(self) -> None:
        self.worker: Worker | None = None
        self.client: Client | None = None
        self._shutdown_event = asyncio.Event()

    async def setup_signal_handlers(self) -> None:
        """Setup graceful shutdown handlers."""
        def shutdown_handler(signum: int, frame):  # type: ignore
            logger.info(f"Received signal {signum}, initiating graceful shutdown...")
            asyncio.create_task(self.shutdown())

        signal.signal(signal.SIGTERM, shutdown_handler)
        signal.signal(signal.SIGINT, shutdown_handler)

    async def run(self) -> None:
        """Start the Temporal worker."""
        setup_logging(settings.log_level)
        await self.setup_signal_handlers()

        try:
            self.client = await Client.connect(
                f"{settings.temporal_host}:{settings.temporal_port}",
                namespace=settings.temporal_namespace,
            )

            try:
                from sqlalchemy import select

                from review_pilot.analysis.worktree import sweep_worktrees
                from review_pilot.db.session import AsyncSessionLocal
                from review_pilot.models import RepositorySetting

                async with AsyncSessionLocal() as session:
                    paths = list((await session.execute(select(RepositorySetting.local_path))).scalars())
                await sweep_worktrees(paths)
            except Exception:
                logger.warning("Worktree sweep failed", exc_info=True)

            self.worker = Worker(
                self.client,
                task_queue=TASK_QUEUE,
                workflows=[
                    PRAnalysisWorkflow,
                    FileAnalysisWorkflow,
                    UnderstandingWorkflow,
                    FindingsWorkflow,
                ],
                activities=[
                    prepare_findings,
                    review_files,
                    finalize_findings,
                    mark_findings_failed,
                    fetch_pr_metadata,
                    persist_metadata,
                    persist_files,
                    update_status,
                    prepare_analysis,
                    analyze_pr_summary,
                    analyze_file_batch,
                    finalize_analysis,
                    mark_analysis_failed,
                    prepare_understanding,
                    understand_intent,
                    understand_files,
                    understand_coverage,
                    plan_review_path,
                    finalize_understanding,
                    mark_understanding_failed,
                ],
                workflow_runner=create_workflow_runner(),
                max_concurrent_activities=4,
            )

            logger.info("Starting Temporal worker...")
            await self.worker.run()
        except Exception as e:
            logger.error(f"Worker error: {e}")
            raise
        finally:
            await self.shutdown()

    async def shutdown(self) -> None:
        """Gracefully shutdown the worker."""
        logger.info("Shutting down Temporal worker...")
        if self.worker:
            await self.worker.shutdown()
        self._shutdown_event.set()


async def main() -> None:
    worker = TemporalWorker()
    await worker.run()


if __name__ == "__main__":
    event_loop.run(main())
