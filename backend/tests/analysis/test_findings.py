import json

import pytest

from review_pilot.analysis.findings_parsing import parse_findings
from review_pilot.analysis.findings_prompts import number_diff
from review_pilot.analysis.hunks import parse_hunks
from review_pilot.analysis.parsing import MalformedOutputError

DIFF = "@@ -1,2 +10,3 @@ def f():\n a\n-b\n+c\n+d\n"
HUNKS = {"a.py": parse_hunks(DIFF)}


def _raw(*items: dict) -> str:
    return json.dumps({"findings": list(items)})


def _item(**over: object) -> dict:
    return {
        "file": "a.py", "start_line": 11, "end_line": 12, "severity": "high",
        "category": "bug", "title": "Boom", "description": "It breaks", "suggestion": "Fix", **over,
    }


def test_number_diff_labels_new_file_lines_only() -> None:
    lines = number_diff(DIFF).splitlines()
    assert lines[1].startswith("L10") and lines[1].endswith(" a")
    assert lines[2].strip() == "-b"
    assert lines[3].startswith("L11") and lines[4].startswith("L12")


def test_empty_findings_is_valid() -> None:
    assert parse_findings(_raw(), HUNKS) == []


def test_keeps_valid_finding_and_lines() -> None:
    [f] = parse_findings(_raw(_item()), HUNKS)
    assert (f.file_path, f.start_line, f.end_line, f.severity, f.category) == ("a.py", 11, 12, "high", "bug")


def test_drops_unknown_files_and_incomplete_items_and_normalises_enums() -> None:
    found = parse_findings(
        _raw(_item(file="nope.py"), _item(title=""), _item(severity="??", category="Edge case")),
        HUNKS,
    )
    assert len(found) == 1
    assert (found[0].severity, found[0].category) == ("medium", "edge_case")


def test_lines_outside_the_diff_snap_to_nearest_hunk() -> None:
    [f] = parse_findings(_raw(_item(start_line=500, end_line=501)), HUNKS)
    assert (f.start_line, f.end_line) == (10, 12)
    [g] = parse_findings(_raw(_item(start_line=None, end_line=None)), HUNKS)
    assert (g.start_line, g.end_line) == (10, 12)


def test_non_list_findings_is_malformed() -> None:
    with pytest.raises(MalformedOutputError):
        parse_findings('{"findings": "none"}', HUNKS)
