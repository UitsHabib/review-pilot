# Ticket 0003: AI File Analysis, Risk Scoring and Review Order

**Status:** Implemented
**Priority:** High
**Created:** 2026-12-10
**Assignee:** ReviewPilot Team
**Depends on:** 0002 (PR Metadata and Diff Ingestion)

## Objective

Help a reviewer know where to look first. After a PR is ingested, analyse it with the Claude CLI to produce a business summary of the change, plus an importance level and a risk score for every changed file. Use those results to order the file list and flag risky files in the UI.

## Context

- Ingestion (0002) stores PR metadata, commits, files and diffs, but the ticket stops at `understanding`.
- `file_reviews` already has `importance` and `risk_score` columns that nothing populates, and the ticket status enum already has `reviewing`.
- `providers/ai` already contains `claude_agent.py`, `interfaces.py` and `subprocess_manager.py`; the AI provider and its subprocess handling are the integration point.
- Diffs can be large or truncated (`diff_truncated`), and PRs can contain hundreds of files, so analysis must be bounded and resumable.

## Scope

### 1. Analysis workflow
- Extend `PRAnalysisWorkflow` (or add a child workflow) that runs after ingestion completes successfully.
- Generate a PR-level summary: what the change does in business terms, plus the main areas touched.
- Analyse each file and return `importance` (low, medium, high, critical), a `risk_score` (0.0 to 1.0) and a one or two sentence rationale.
- Process files in bounded batches, with a configurable concurrency and per-call timeout.
- Activities must be idempotent: re-running analysis overwrites results rather than duplicating them.

### 2. Prompting and AI provider
- Build prompts from PR title, description, commit messages and the file diff (truncated to a configured size).
- Require structured JSON output and validate it; retry once on malformed output, then mark the file as failed.
- Skip analysis, with a default low importance, for generated or lock files (`*.lock`, `package-lock.json`, `pnpm-lock.yaml`, minified and vendored files) and for binary files with no diff.
- Reuse `subprocess_manager` and the existing provider interface; no new credential handling.

### 3. Persistence
- Store the PR summary on the ticket (Alembic migration for new columns).
- Store per-file `importance`, `risk_score`, a rationale, and an analysis status (pending, completed, failed, skipped) with an error code.
- Add an analysis status and error code on the ticket, separate from `ingestion_status`.

### 4. Ticket status
- Move the ticket from `understanding` to `reviewing` when analysis completes.
- A failed or partial analysis leaves the ticket usable: ingested data stays visible and the failure is shown with a retry action.

### 5. API
- `GET /review-tickets/{id}` includes the summary and analysis status.
- `GET /review-tickets/{id}/files` returns importance, risk score and analysis status, with a `sort` parameter (`path`, `risk`, `importance`).
- `POST /review-tickets/{id}/analyze` re-runs analysis for the ticket, or for failed files only.

### 6. Frontend
- Show the PR summary on the Description tab, with a loading state while analysing.
- Files changed tab: risk and importance badges in the file tree and in each diff header, and a sort control (path, risk, importance).
- Show the rationale for a file in its diff header, collapsed by default.
- Show a progress indicator ("Analysing 12 of 48 files") and polling until analysis finishes.
- Show analysis failure with a retry action.

## Out of Scope

- Asking free-form questions about code (conversation interface).
- Posting comments or reviews back to GitHub.
- Analysing new commits pushed after ingestion.
- Manual overriding of importance or risk scores.
- Expanding hidden context lines in the diff viewer.

## Acceptance Criteria

- [ ] After ingestion, the ticket receives a business summary and every non-skipped file receives importance, risk score and rationale.
- [ ] Ticket status moves to `reviewing` when analysis completes.
- [ ] Generated, lock and binary files are skipped with a default low importance and are marked `skipped`.
- [ ] Malformed AI output is retried once, then recorded as a per-file failure without failing the whole analysis.
- [ ] Re-running analysis does not duplicate data and can target only failed files.
- [ ] The file list can be sorted by risk and importance, and badges render in the tree and diff headers.
- [ ] A PR with hundreds of files completes within the configured concurrency and timeout limits.
- [ ] Analysis failures are logged, visible on the ticket and retryable.
- [ ] Backend unit tests cover prompt building, output validation, skip rules, activity idempotency (mocked Claude CLI) and the new endpoints.
- [ ] Frontend tests cover sorting, badges, progress and failure states.
- [ ] CI (mypy, ruff, pytest, frontend typecheck, lint, build and tests) passes.

## Technical Notes

- Keep AI output and prompts out of Temporal history, as with diffs in 0002: activities read diffs from the database and write results back directly, returning only counts.
- Cap diff size sent to the model and note truncation in the prompt so scores are not overconfident.
- Make batch size, concurrency, per-call timeout and max diff bytes settings in `core/config`.
- Define the importance and risk rubric in one place (prompt plus a short doc) so scores are consistent across files.
- Treat model output as untrusted: validate and clamp scores, and never execute or render it as HTML.
