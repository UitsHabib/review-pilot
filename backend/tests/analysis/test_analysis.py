import pytest

from review_pilot.analysis.parsing import (
    MalformedOutputError,
    parse_file_analysis,
    parse_pr_summary,
)
from review_pilot.analysis.prompts import (
    FileStat,
    build_file_prompt,
    build_summary_prompt,
    truncate_diff,
)
from review_pilot.analysis.skip_rules import skip_reason
from review_pilot.models import FileImportance


def _prompt(**overrides: object) -> str:
    args: dict[str, object] = {
        "title": "Add billing",
        "description": "Charges customers",
        "commit_messages": ["feat: charge\n\nbody"],
        "file_path": "src/billing.py",
        "change_type": "modified",
        "diff": "@@ -1 +1 @@\n-a\n+b",
        "diff_truncated": False,
        "max_diff_bytes": 1000,
    }
    args.update(overrides)
    return build_file_prompt(**args)  # type: ignore[arg-type]


def test_file_prompt_contains_context_and_rubric() -> None:
    prompt = _prompt()
    assert "Add billing" in prompt
    assert "Charges customers" in prompt
    assert "feat: charge" in prompt and "body" not in prompt
    assert "src/billing.py" in prompt
    assert "Importance" in prompt
    assert "The full diff is shown." in prompt
    assert "untrusted" in prompt


def test_file_prompt_truncates_diff_and_notes_it() -> None:
    prompt = _prompt(diff="x" * 5000, max_diff_bytes=100)
    assert "x" * 100 in prompt and "x" * 101 not in prompt
    assert "TRUNCATED" in prompt


def test_prompt_notes_upstream_truncation() -> None:
    assert "TRUNCATED" in _prompt(diff_truncated=True)


def test_truncate_diff_respects_utf8_boundaries() -> None:
    text, truncated = truncate_diff("é" * 10, 5)
    assert truncated and text == "éé"


def test_summary_prompt_lists_files() -> None:
    prompt = build_summary_prompt(
        title="T",
        description=None,
        commit_messages=[],
        files=[FileStat("a.py", "added", 3, 0)],
    )
    assert "a.py (added, +3/-0)" in prompt


def test_parse_file_analysis_accepts_fenced_json() -> None:
    raw = (
        'Sure!\n```json\n{"importance": "High", "risk_score": 0.7, '
        '"rationale": " Touches auth. "}\n```'
    )
    result = parse_file_analysis(raw)
    assert result.importance == FileImportance.HIGH
    assert result.risk_score == 0.7
    assert result.rationale == "Touches auth."


@pytest.mark.parametrize(("score", "expected"), [(5, 1.0), (-2, 0.0), (1, 1.0), (0, 0.0)])
def test_risk_score_is_clamped(score: int, expected: float) -> None:
    raw = f'{{"importance": "low", "risk_score": {score}, "rationale": "r"}}'
    assert parse_file_analysis(raw).risk_score == expected


@pytest.mark.parametrize(
    "raw",
    [
        "not json",
        "[1, 2]",
        '{"importance": "urgent", "risk_score": 0.1, "rationale": "r"}',
        '{"importance": "low", "risk_score": "high", "rationale": "r"}',
        '{"importance": "low", "risk_score": true, "rationale": "r"}',
        '{"importance": "low", "risk_score": NaN, "rationale": "r"}',
        '{"importance": "low", "risk_score": 0.1, "rationale": ""}',
        '{"importance": "low", "risk_score": 0.1}',
    ],
)
def test_parse_file_analysis_rejects_malformed(raw: str) -> None:
    with pytest.raises(MalformedOutputError):
        parse_file_analysis(raw)


def test_parse_pr_summary_validates_and_limits_areas() -> None:
    raw = '{"summary": "Adds billing.", "areas": ["Billing", 3, "  ", "API"]}'
    summary = parse_pr_summary(raw)
    assert summary.summary == "Adds billing."
    assert summary.areas == ["Billing", "API"]
    with pytest.raises(MalformedOutputError):
        parse_pr_summary('{"areas": []}')


@pytest.mark.parametrize(
    "path",
    [
        "poetry.lock",
        "Cargo.lock",
        "package-lock.json",
        "web/pnpm-lock.yaml",
        "static/app.min.js",
        "static/app.MIN.css",
        "vendor/lib/x.py",
        "web/node_modules/x/index.js",
        "api/schema.generated.ts",
    ],
)
def test_skip_rules_skip_generated_lock_and_vendored(path: str) -> None:
    assert skip_reason(path, "@@ diff") is not None


def test_skip_rules_skip_files_without_diff_but_not_normal_files() -> None:
    assert skip_reason("logo.png", None) is not None
    assert skip_reason("logo.png", "  \n") is not None
    assert skip_reason("src/vendor_utils.py", "@@ diff") is None
    assert skip_reason("src/app.py", "@@ diff") is None
