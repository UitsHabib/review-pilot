import asyncio
import signal
import logging
from temporalio.client import Client
from temporalio.worker import Worker

from review_pilot.core.config import settings
from review_pilot.core.logging import setup_logging
from review_pilot.workflows.definitions import FileAnalysisWorkflow, PRAnalysisWorkflow
from review_pilot.workflows.sandbox import create_workflow_runner
from review_pilot.workflows.activities import (
    analyze_file_batch,
    analyze_pr_summary,
    finalize_analysis,
    mark_analysis_failed,
    prepare_analysis,
    fetch_pr_metadata,
    persist_files,
    persist_metadata,
    update_status,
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

            self.worker = Worker(
                self.client,
                task_queue="default",
                workflows=[PRAnalysisWorkflow, FileAnalysisWorkflow],
                activities=[
                    fetch_pr_metadata,
                    persist_metadata,
                    persist_files,
                    update_status,
                    prepare_analysis,
                    analyze_pr_summary,
                    analyze_file_batch,
                    finalize_analysis,
                    mark_analysis_failed,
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
    asyncio.run(main())
