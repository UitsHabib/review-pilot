import re
from dataclasses import dataclass

_HUNK_HEADER = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@ ?(.*)$")


@dataclass
class Hunk:
    id: str
    start_line: int
    end_line: int
    context: str


def parse_hunks(diff: str | None) -> list[Hunk]:
    """Hunks of a unified diff with their new-file line ranges, ids `h1`, `h2`, ..."""
    hunks: list[Hunk] = []
    for line in (diff or "").splitlines():
        match = _HUNK_HEADER.match(line)
        if not match:
            continue
        start = int(match.group(1))
        length = int(match.group(2)) if match.group(2) is not None else 1
        end = start + max(length, 1) - 1
        hunks.append(Hunk(f"h{len(hunks) + 1}", start, end, match.group(3).strip()))
    return hunks


def describe_hunks(hunks: list[Hunk], limit: int = 12) -> str:
    shown = hunks[:limit]
    text = "; ".join(
        f"{h.id} lines {h.start_line}-{h.end_line}" + (f" ({h.context[:60]})" if h.context else "")
        for h in shown
    )
    if len(hunks) > limit:
        text += f"; … and {len(hunks) - limit} more"
    return text or "(no hunks)"
