import asyncio
import sys
from collections.abc import Coroutine
from typing import Any, TypeVar

T = TypeVar("T")


def run(main: Coroutine[Any, Any, T]) -> T:
    """`asyncio.run`, on a selector event loop on Windows.

    psycopg's async mode refuses the proactor loop, which is the default there. A selector loop
    can't spawn subprocesses on Windows, so `SubprocessManager` runs them in a thread instead.
    """
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with asyncio.Runner(loop_factory=loop_factory) as runner:
        return runner.run(main)
