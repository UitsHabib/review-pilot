import json
import math
from dataclasses import dataclass
from typing import Any

from review_pilot.models import FileImportance

MAX_RATIONALE_CHARS = 600
MAX_SUMMARY_CHARS = 2000
MAX_AREAS = 8
MAX_AREA_CHARS = 80


class MalformedOutputError(ValueError):
    """The model output could not be parsed into the expected structure."""


@dataclass
class FileAnalysis:
    importance: FileImportance
    risk_score: float
    rationale: str


@dataclass
class PRSummary:
    summary: str
    areas: list[str]


def _load_object(raw: str) -> dict[str, Any]:
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        raise MalformedOutputError("no JSON object in output")
    try:
        data = json.loads(raw[start : end + 1])
    except json.JSONDecodeError as exc:
        raise MalformedOutputError(f"invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise MalformedOutputError("JSON output is not an object")
    return data


def _text(value: Any, field: str, limit: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise MalformedOutputError(f"'{field}' must be a non-empty string")
    return value.strip()[:limit]


def parse_file_analysis(raw: str) -> FileAnalysis:
    """Validate untrusted model output; scores are clamped to [0, 1]."""
    data = _load_object(raw)

    importance_raw = data.get("importance")
    try:
        importance = FileImportance(str(importance_raw).strip().lower())
    except ValueError as exc:
        raise MalformedOutputError(f"invalid importance: {importance_raw!r}") from exc

    score = data.get("risk_score")
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
        raise MalformedOutputError(f"invalid risk_score: {score!r}")

    return FileAnalysis(
        importance=importance,
        risk_score=min(1.0, max(0.0, float(score))),
        rationale=_text(data.get("rationale"), "rationale", MAX_RATIONALE_CHARS),
    )


def parse_pr_summary(raw: str) -> PRSummary:
    data = _load_object(raw)
    areas_raw = data.get("areas", [])
    if not isinstance(areas_raw, list):
        raise MalformedOutputError("'areas' must be a list")
    areas = [a.strip()[:MAX_AREA_CHARS] for a in areas_raw if isinstance(a, str) and a.strip()]
    return PRSummary(
        summary=_text(data.get("summary"), "summary", MAX_SUMMARY_CHARS),
        areas=areas[:MAX_AREAS],
    )
