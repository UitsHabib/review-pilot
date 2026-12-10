import json

import pytest

from review_pilot.analysis.hunks import parse_hunks
from review_pilot.analysis.parsing import MalformedOutputError
from review_pilot.analysis.understanding_parsing import (
    parse_coverage,
    parse_intent,
    parse_review_path,
)

DIFF = "@@ -1,2 +10,3 @@ def f():\n a\n+b\n c\n@@ -40 +50,2 @@\n+x\n+y\n"


def _hunks() -> dict:
    return {"a.py": parse_hunks(DIFF)}


def test_hunks_use_new_file_ranges() -> None:
    hunks = parse_hunks(DIFF)
    assert [(h.id, h.start_line, h.end_line) for h in hunks] == [("h1", 10, 12), ("h2", 50, 51)]


def test_intent_requires_expectations() -> None:
    with pytest.raises(MalformedOutputError):
        parse_intent(json.dumps({"why": "w", "expectations": []}))
    intent = parse_intent(json.dumps({"why": "w", "expectations": ["a"], "assumptions": ["x"]}))
    assert intent.expectations == ["a"]


def test_coverage_maps_hunks_and_drops_invented_evidence() -> None:
    raw = json.dumps(
        {
            "expectations": [
                {
                    "id": "e1",
                    "status": "met",
                    "note": "n",
                    "evidence": [
                        {"file": "a.py", "hunk": "h2", "note": "real"},
                        {"file": "a.py", "hunk": "h9", "note": "fake hunk"},
                        {"file": "zzz.py", "hunk": "h1", "note": "fake file"},
                    ],
                },
                {"id": "e1", "status": "missing"},
                {"id": "e7", "status": "met"},
                {"id": "e2", "status": "bogus"},
            ],
            "gaps": ["no tests"],
        }
    )
    coverage = parse_coverage(raw, {"e1", "e2"}, _hunks())
    assert len(coverage.items) == 1
    item = coverage.items[0]
    assert item.status == "met"
    assert [(e.start_line, e.end_line) for e in item.evidence] == [(50, 51)]
    assert coverage.gaps == ["no tests"]


def test_review_path_validates_files_and_hunks() -> None:
    raw = json.dumps(
        {
            "steps": [
                {"file": "a.py", "hunks": ["h1", "h9"], "title": "T", "reason": "R", "note": "N"},
                {"file": "ghost.py", "hunks": [], "title": "T", "reason": "R"},
            ]
        }
    )
    steps = parse_review_path(raw, _hunks())
    assert len(steps) == 1 and steps[0].ranges == [(10, 12)]
    with pytest.raises(MalformedOutputError):
        parse_review_path('{"steps": []}', _hunks())
