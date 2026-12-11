import re
from collections.abc import Sequence

from review_pilot.analysis.hunks import describe_hunks, parse_hunks
from review_pilot.analysis.prompts import _clip, truncate_diff
from review_pilot.analysis.understanding_prompts import (
    _CODEBASE,
    _DIFF_ONLY,
    _GUARD,
    _JSON_ONLY,
    FileDiffInput,
)

_HUNK_START = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)")
MAX_EXPECTATIONS_SHOWN = 12


def number_diff(diff: str) -> str:
    """Prefix each new-file line of a unified diff with `L<n>` so the AI can cite exact lines."""
    out: list[str] = []
    line_no = 0
    for line in diff.splitlines():
        header = _HUNK_START.match(line)
        if header:
            line_no = int(header.group(1))
            out.append(line)
        elif line.startswith("-") or line.startswith("\\"):
            out.append(f"      {line}")
        elif line_no:
            out.append(f"L{line_no:<5}{line}")
            line_no += 1
        else:
            out.append(line)
    return "\n".join(out)


def build_findings_prompt(
    *,
    title: str,
    description: str | None,
    why: str,
    expectations: Sequence[str],
    files: Sequence[FileDiffInput],
    max_diff_bytes: int,
    codebase: bool,
) -> str:
    blocks = []
    for f in files:
        text, truncated = truncate_diff(f.diff, max_diff_bytes, f.diff_truncated)
        note = " (diff TRUNCATED)" if truncated else ""
        hunks = describe_hunks(parse_hunks(text))
        blocks.append(f"File: {f.path} ({f.change_type}){note}\nChanged ranges: {hunks}\n{number_diff(text)}")
    joined = "\n\n".join(blocks)
    intent = ""
    if why:
        shown = "\n".join(f"- {e}" for e in list(expectations)[:MAX_EXPECTATIONS_SHOWN])
        intent = f"Why the PR exists: {why}\nExpected behaviour:\n{shown or '(none)'}\n"
    return f"""You are a meticulous senior engineer reviewing a pull request. Find real problems in the code CHANGED by this PR.
{_CODEBASE if codebase else _DIFF_ONLY}

Report only issues you can point at in the changed code: bugs, unhandled edge cases (null/empty values, bounds, concurrency, error paths), missing validation, security problems, behaviour the PR intends but does not deliver, and important missing tests. Do not report style nits, naming, or speculative concerns. If the code looks correct, return an empty list.
For each finding:
- file: exactly one of the file paths below.
- start_line / end_line: the line numbers in the NEW version of the file (the L<number> prefixes) that contain the problem. Keep the range tight (usually 1-10 lines).
- severity: "high" (will break or is unsafe), "medium" (likely wrong in some cases), or "low" (minor gap).
- category: one of "bug", "edge_case", "missing_test", "security", "gap".
- title: under 12 words.
- description: what goes wrong, when, and why, referring to the specific code (2-4 sentences).
- suggestion: how to fix it (1-2 sentences).

PR title: {_clip(title, 300)}
PR description: {_clip(description or '(none)', 1500)}
{intent}
{_GUARD}

<pr-data>
{joined}
</pr-data>

{_JSON_ONLY}
{{"findings": [{{"file": "...", "start_line": 1, "end_line": 1, "severity": "high", "category": "bug", "title": "...", "description": "...", "suggestion": "..."}}]}}"""
