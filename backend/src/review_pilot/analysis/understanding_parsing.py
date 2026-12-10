from dataclasses import dataclass, field
from typing import Any

from review_pilot.analysis.hunks import Hunk
from review_pilot.analysis.parsing import MalformedOutputError, _load_object, _text

MAX_WHY_CHARS = 1500
MAX_ITEM_CHARS = 500
MAX_EXPECTATIONS = 12
MAX_LIST_ITEMS = 10
MAX_STEPS = 60
MAX_RANGES_PER_STEP = 6
STATUSES = ("met", "partial", "missing")

HunksByPath = dict[str, list[Hunk]]


@dataclass
class Intent:
    why: str
    expectations: list[str]
    assumptions: list[str]


@dataclass
class FileRole:
    path: str
    role: str
    contribution: str


@dataclass
class Evidence:
    file_path: str
    start_line: int
    end_line: int
    note: str


@dataclass
class CoverageItem:
    id: str
    status: str
    note: str
    evidence: list[Evidence] = field(default_factory=list)


@dataclass
class Coverage:
    items: list[CoverageItem]
    gaps: list[str]
    assumptions: list[str]


@dataclass
class PathStep:
    file_path: str
    title: str
    reason: str
    note: str
    ranges: list[tuple[int, int]]


def _string_list(value: Any, field_name: str, limit: int = MAX_LIST_ITEMS) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise MalformedOutputError(f"'{field_name}' must be a list")
    items = [v.strip()[:MAX_ITEM_CHARS] for v in value if isinstance(v, str) and v.strip()]
    return items[:limit]


def _list_of_objects(value: Any, field_name: str) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise MalformedOutputError(f"'{field_name}' must be a list")
    return [v for v in value if isinstance(v, dict)]


def parse_intent(raw: str) -> Intent:
    data = _load_object(raw)
    expectations = _string_list(data.get("expectations"), "expectations", MAX_EXPECTATIONS)
    if not expectations:
        raise MalformedOutputError("'expectations' must not be empty")
    return Intent(
        why=_text(data.get("why"), "why", MAX_WHY_CHARS),
        expectations=expectations,
        assumptions=_string_list(data.get("assumptions"), "assumptions"),
    )


def parse_file_roles(raw: str, allowed_paths: set[str]) -> list[FileRole]:
    data = _load_object(raw)
    roles: list[FileRole] = []
    for item in _list_of_objects(data.get("files"), "files"):
        path = item.get("path")
        if not isinstance(path, str) or path not in allowed_paths:
            continue
        try:
            roles.append(
                FileRole(
                    path=path,
                    role=_text(item.get("role"), "role", MAX_ITEM_CHARS),
                    contribution=_text(item.get("contribution"), "contribution", MAX_ITEM_CHARS),
                )
            )
        except MalformedOutputError:
            continue
    if not roles:
        raise MalformedOutputError("no valid file entries")
    return roles


def _range(hunks_by_path: HunksByPath, path: Any, hunk_id: Any) -> tuple[int, int] | None:
    if not isinstance(path, str) or not isinstance(hunk_id, str):
        return None
    for hunk in hunks_by_path.get(path, []):
        if hunk.id == hunk_id.strip().lower():
            return hunk.start_line, hunk.end_line
    return None


def parse_coverage(raw: str, expectation_ids: set[str], hunks_by_path: HunksByPath) -> Coverage:
    """Statuses are validated; evidence pointing at files or hunks that do not exist is dropped."""
    data = _load_object(raw)
    items: dict[str, CoverageItem] = {}
    for entry in _list_of_objects(data.get("expectations"), "expectations"):
        key = entry.get("id")
        status = str(entry.get("status", "")).strip().lower()
        if key not in expectation_ids or status not in STATUSES or key in items:
            continue
        evidence: list[Evidence] = []
        raw_evidence = entry.get("evidence")
        for ev in raw_evidence if isinstance(raw_evidence, list) else []:
            if not isinstance(ev, dict):
                continue
            span = _range(hunks_by_path, ev.get("file"), ev.get("hunk"))
            if span is None:
                continue
            note = ev.get("note")
            evidence.append(
                Evidence(
                    file_path=ev["file"],
                    start_line=span[0],
                    end_line=span[1],
                    note=note.strip()[:MAX_ITEM_CHARS] if isinstance(note, str) else "",
                )
            )
        note = entry.get("note")
        items[key] = CoverageItem(
            id=key,
            status=status,
            note=note.strip()[:MAX_ITEM_CHARS] if isinstance(note, str) else "",
            evidence=evidence[:6],
        )
    if not items:
        raise MalformedOutputError("no valid expectation entries")
    return Coverage(
        items=list(items.values()),
        gaps=_string_list(data.get("gaps"), "gaps"),
        assumptions=_string_list(data.get("assumptions"), "assumptions"),
    )


def parse_review_path(raw: str, hunks_by_path: HunksByPath) -> list[PathStep]:
    data = _load_object(raw)
    steps: list[PathStep] = []
    for entry in _list_of_objects(data.get("steps"), "steps"):
        path = entry.get("file")
        if not isinstance(path, str) or path not in hunks_by_path:
            continue
        raw_hunks = entry.get("hunks")
        hunk_ids: list[Any] = raw_hunks if isinstance(raw_hunks, list) else []
        ranges: list[tuple[int, int]] = []
        for hunk_id in hunk_ids:
            span = _range(hunks_by_path, path, hunk_id)
            if span is not None and span not in ranges:
                ranges.append(span)
        try:
            steps.append(
                PathStep(
                    file_path=path,
                    title=_text(entry.get("title"), "title", 120),
                    reason=_text(entry.get("reason"), "reason", MAX_ITEM_CHARS),
                    note=str(entry.get("note") or "").strip()[:MAX_ITEM_CHARS],
                    ranges=ranges[:MAX_RANGES_PER_STEP],
                )
            )
        except MalformedOutputError:
            continue
    if not steps:
        raise MalformedOutputError("no valid review steps")
    return steps[:MAX_STEPS]
