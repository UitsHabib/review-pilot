"""Single source of truth for the importance and risk rubric (see docs/ai-analysis.md)."""

RUBRIC = """\
Importance (how much reviewer attention the file deserves):
- critical: auth, security, payments, data migrations, secrets, core business rules where a bug causes data loss or outages.
- high: core application logic, public APIs, database schema, concurrency or error handling.
- medium: ordinary feature code, UI behaviour, configuration with limited blast radius.
- low: docs, comments, formatting, tests-only changes, trivial renames.

Risk score (0.0 to 1.0, likelihood and impact of a defect in this change):
- 0.0-0.2: mechanical or cosmetic change.
- 0.2-0.5: contained logic change with clear intent.
- 0.5-0.8: non-trivial logic, many branches, touches shared code or external systems.
- 0.8-1.0: large or subtle change in critical code, weak tests, or hard-to-reverse effects.
Importance and risk are INDEPENDENT axes; do not let one dictate the other.
Importance is about the file's role (how sensitive or central it is), whatever the change.
Risk is about this specific diff (size, complexity, branching, missing tests, hard to reverse).
Example: a one-line tweak in an auth file is critical importance but low risk; a large, intricate rewrite of a helper or test utility can be low importance but high risk.
If the diff was truncated, you have not seen all of it: do not give an unusually low score."""
