# AI File Analysis

Analysis is **opt-in**. Ingestion never starts it; a ticket stays `analysis_status = not_started` until the user clicks "Run AI analysis", which calls `POST /review-tickets/{id}/analyze` (optionally `{"failed_only": true}`) and starts `FileAnalysisWorkflow`.

While it runs, activities write progress lines (commands, results, Claude output snippets) to `analysis_logs`. The UI shows them in a terminal panel by polling `GET /review-tickets/{id}/analysis-log?after=<last id>`. Each new run replaces the previous log. Sorting by risk/importance and the badges appear only once analysis has completed.

## Flow

1. `prepare_analysis`: marks analysis `running`, applies skip rules, resets files to `pending` and plans batches.
2. `analyze_pr_summary`: stores a business summary and main areas on the ticket.
3. `analyze_file_batch` (sequential batches, concurrent calls inside a batch): scores each file.
4. `finalize_analysis`: sets `completed`, `partial` or `failed` and moves the ticket to `reviewing` (not on `failed`).

Prompts, diffs and model output never enter Temporal history; activities read from and write to the database and return only counts.

## Rubric

Defined once in `backend/src/review_pilot/analysis/rubric.py` and embedded in every file prompt.

- Importance: `critical` (auth, security, payments, migrations, data-loss risk), `high` (core logic, public APIs, schema, concurrency), `medium` (ordinary feature or UI code), `low` (docs, formatting, tests-only, trivial renames).
- Risk score `0.0`-`1.0`: `<0.2` mechanical, `0.2-0.5` contained logic, `0.5-0.8` non-trivial or shared code, `>0.8` large or subtle change in critical code.
- Truncated diffs are flagged in the prompt so scores are not overconfident.

## Output handling

Model output is untrusted: it must be a JSON object, `importance` must be a known value, `risk_score` a finite number (clamped to 0-1) and text is length-limited. Malformed output is retried once, then the file is `failed` (`malformed_output`). Timeouts (`timeout`) and CLI errors (`cli_error`) are not retried. A failed file never fails the whole analysis.

## Skipped files

`*.lock`, `package-lock.json`, `pnpm-lock.yaml`, minified (`*.min.js/css`), generated (`*.generated.*`, `*_pb2.py`), vendored directories (`vendor`, `node_modules`, `third_party`) and files with no textual diff are marked `skipped` with `low` importance and risk `0.0`.

## Settings

`ANALYSIS_BATCH_SIZE` (10), `ANALYSIS_CONCURRENCY` (4), `ANALYSIS_TIMEOUT_SECONDS` (120, per Claude call), `ANALYSIS_MAX_DIFF_BYTES` (30000).
