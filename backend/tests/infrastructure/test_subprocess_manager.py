import asyncio
import os
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from review_pilot.providers.ai.subprocess_manager import subprocess_manager


@pytest.fixture(params=["asyncio subprocess", "worker thread"])
def run_command(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> Any:
    """`run_command`, natively and then on an event loop that can't spawn subprocesses."""
    if request.param == "worker thread":

        async def unsupported(*args: object, **kwargs: object) -> None:
            raise NotImplementedError  # as SelectorEventLoop does on Windows

        monkeypatch.setattr(asyncio, "create_subprocess_exec", unsupported)
    return subprocess_manager.run_command


def python(code: str) -> list[str]:
    return [sys.executable, "-c", code]


async def test_output_and_exit_code_are_returned(run_command: Any) -> None:
    code = "import sys; print('out'); print('err', file=sys.stderr); sys.exit(3)"
    result = await run_command(python(code))

    assert (result.stdout.strip(), result.stderr.strip(), result.exit_code) == ("out", "err", 3)


async def test_stdin_is_passed_through(run_command: Any) -> None:
    result = await run_command(
        python("import sys; print(sys.stdin.read().upper())"), stdin_text="hello"
    )

    assert (result.stdout.strip(), result.exit_code) == ("HELLO", 0)


async def test_env_is_merged_over_the_base_env(
    run_command: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RP_INHERITED", "inherited")
    monkeypatch.setenv("CLAUDE_AMBIENT", "stripped")
    names = ("RP_INHERITED", "RP_EXTRA", "CLAUDE_AMBIENT")

    result = await run_command(
        python(f"import os; print([os.environ.get(name) for name in {names}])"),
        env={"RP_EXTRA": "extra"},
    )

    assert result.stdout.strip() == "['inherited', 'extra', None]"


async def test_cwd_is_used(run_command: Any, tmp_path: Path) -> None:
    result = await run_command(python("import os; print(os.getcwd())"), cwd=str(tmp_path))

    assert os.path.samefile(result.stdout.strip(), tmp_path)


async def test_timeout_raises(run_command: Any) -> None:
    started = time.monotonic()

    with pytest.raises(TimeoutError, match="exceeded timeout of 1s"):
        await run_command(python("import time; time.sleep(60)"), timeout=1)

    assert time.monotonic() - started < 15
