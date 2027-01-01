import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

from review_pilot.core.exceptions import ApplicationError

T = TypeVar("T")
_sleep = asyncio.sleep


async def call(
    fn: Callable[..., Awaitable[T]],
    *args: object,
    attempts: int = 1,
    initial: float = 1.0,
    backoff: float = 2.0,
    max_interval: float = 60.0,
) -> T:
    """Run an activity with bounded retries, matching the old Temporal retry policies."""
    delay = initial
    for attempt in range(1, attempts + 1):
        try:
            return await fn(*args)
        except ApplicationError as exc:
            if exc.non_retryable or attempt >= attempts:
                raise
        except Exception:
            if attempt >= attempts:
                raise
        await _sleep(delay)
        delay = min(delay * backoff, max_interval)
    raise AssertionError("unreachable")
