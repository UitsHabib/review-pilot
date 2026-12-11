from dataclasses import dataclass

from review_pilot.analysis.hunks import Hunk
from review_pilot.analysis.parsing import MalformedOutputError, _load_object

SEVERITIES = ("high", "medium", "low")
CATEGORIES = ("bug", "edge_case", "missing_test", "security", "gap")
MAX_FINDINGS_PER_CALL = 15
MAX_TITLE_CHARS = 140
MAX_DESCRIPTION_CHARS = 1500
MAX_SUGGESTION_CHARS = 800

HunksByPath = dict[str, list[Hunk]]


@dataclass
class ParsedFinding:
    file_path: str
    start_line: int
    end_line: int
    severity: str
    category: str
    title: str
    description: str
    suggestion: str


def _clean(value: object, limit: int) -> str:
    return value.strip()[:limit] if isinstance(value, str) else ""


def _int(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def _anchor(hunks: list[Hunk], start: int | None, end: int | None) -> tuple[int, int] | None:
    """Keep the AI's lines when they touch a hunk, else snap to the nearest hunk."""
    if not hunks:
        return None
    if start is not None:
        end = end if end is not None and end >= start else start
        if any(start <= h.end_line and end >= h.start_line for h in hunks):
            return start, end
        nearest = min(hunks, key=lambda h: min(abs(start - h.start_line), abs(start - h.end_line)))
    else:
        nearest = hunks[0]
    return nearest.start_line, nearest.end_line


def parse_findings(raw: str, hunks_by_path: HunksByPath) -> list[ParsedFinding]:
    """Validate untrusted model output; an empty list is a valid answer.

    Findings for unknown files or without a title and description are dropped; lines
    that miss the diff are snapped to the nearest hunk so the UI can always show code.
    """
    data = _load_object(raw)
    items = data.get("findings")
    if not isinstance(items, list):
        raise MalformedOutputError("'findings' must be a list")
    found: list[ParsedFinding] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        path = item.get("file")
        title = _clean(item.get("title"), MAX_TITLE_CHARS)
        description = _clean(item.get("description"), MAX_DESCRIPTION_CHARS)
        if not isinstance(path, str) or path not in hunks_by_path or not title or not description:
            continue
        anchor = _anchor(hunks_by_path[path], _int(item.get("start_line")), _int(item.get("end_line")))
        if anchor is None:
            continue
        severity = str(item.get("severity", "")).strip().lower()
        category = str(item.get("category", "")).strip().lower().replace("-", "_").replace(" ", "_")
        found.append(
            ParsedFinding(
                file_path=path,
                start_line=anchor[0],
                end_line=anchor[1],
                severity=severity if severity in SEVERITIES else "medium",
                category=category if category in CATEGORIES else "bug",
                title=title,
                description=description,
                suggestion=_clean(item.get("suggestion"), MAX_SUGGESTION_CHARS),
            )
        )
    return found[:MAX_FINDINGS_PER_CALL]
