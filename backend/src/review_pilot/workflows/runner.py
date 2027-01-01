"""In-process background task runner replacing the external Temporal worker.

Jobs are ordinary asyncio tasks started from request handlers and run in the same backend
process. Their progress is persisted in the database, so the UI polls status exactly as before.
"""
import asyncio
import logging
from collections.abc import Coroutine
from typing import Any

logger = logging.getLogger(__name__)


class TaskRunner:
    def __init__(self) -> None:
        self._tasks: dict[str, asyncio.Task[Any]] = {}

    def start(self, workflow_id: str, coro: Coroutine[Any, Any, Any]) -> None:
        task = asyncio.create_task(coro, name=workflow_id)
        self._tasks[workflow_id] = task
        task.add_done_callback(lambda finished: self._done(workflow_id, finished))

    def _done(self, workflow_id: str, task: asyncio.Task[Any]) -> None:
        self._tasks.pop(workflow_id, None)
        if task.cancelled():
            logger.info("Background job %s was cancelled", workflow_id)
            return
        exc = task.exception()
        if exc is not None:
            logger.error("Background job %s failed: %s", workflow_id, exc, exc_info=exc)

    def is_running(self, workflow_id: str) -> bool:
        task = self._tasks.get(workflow_id)
        return task is not None and not task.done()

    async def shutdown(self) -> None:
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._tasks.clear()


runner = TaskRunner()
