import asyncio

from review_pilot.core import event_loop


def test_run_uses_a_selector_event_loop() -> None:
    """psycopg's async mode refuses the proactor loop, the default on Windows."""

    async def running_loop() -> asyncio.AbstractEventLoop:
        return asyncio.get_running_loop()

    assert isinstance(event_loop.run(running_loop()), asyncio.SelectorEventLoop)
