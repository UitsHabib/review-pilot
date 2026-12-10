# Ticket 0002: PR Metadata and Diff Ingestion

**Status:** Not Started
**Priority:** High
**Created:** 2026-12-10
**Assignee:** ReviewPilot Team
**Depends on:** 0001 (Project Bootstrap)

## Objective

Make review tickets carry real PR data. Today a ticket is created with empty title, author and repository, and the `PRAnalysisWorkflow` result is never saved. This ticket persists the PR metadata and diffs fetched from GitHub, drives the ticket status from the workflow, and shows the data in the UI.

## Context

- `POST /review-tickets` creates a ticket with placeholder values and starts `PRAnalysisWorkflow`.
- The workflow's `fetch_pr_metadata` activity (via `gh pr view`) returns title, author, files and commits, but nothing writes them back.
- Ticket status stays `not-started`, and workflow start failures are swallowed silently.
- All later features (AI analysis, file ordering, risk scoring) depend on having real PR data and diffs.

## Scope

### 1. Persist PR metadata
- After the workflow fetches metadata, update the ticket: `title`, `author`, `repository`, `github_pr_id`.
- Store the PR description, additions and deletions, and the head commit SHA.
- Add an Alembic migration for any new columns.

### 2. Ingest changed files and diffs
- Fetch changed files with per-file status (added, modified, deleted, renamed), additions and deletions.
- Fetch the diff for each file.
- Persist one `file_reviews` row per changed file, with the diff stored or retrievable.
- Fetch commits (SHA, message, author).

### 3. Ticket status and workflow tracking
- Move ticket status `not-started` -> `understanding` when the workflow starts, and set `started_at`.
- Update the `workflow_executions` record (`run_id`, status) as the workflow progresses.
- On workflow failure, record the failure on the workflow execution and surface it on the ticket.

### 4. Error handling and retry
- Log workflow start failures instead of swallowing them.
- Add `POST /review-tickets/{id}/refresh` to re-run ingestion for an existing ticket.
- Return clear errors for invalid or inaccessible PR URLs (not found, no `gh` auth, rate limited).

### 5. API
- `GET /review-tickets/{id}` returns metadata and ingestion status.
- `GET /review-tickets/{id}/files` returns changed files with stats.
- `GET /review-tickets/{id}/files/{file_id}/diff` returns the file diff.

### 6. Frontend
- Ticket list shows title, repository, author and status, with polling or refresh while a ticket is ingesting.
- Ticket detail shows PR description, stats, commits and the changed-file list.
- Basic diff viewer for a selected file with syntax highlighting and added/removed line styling.
- Loading, error and retry states.

## Out of Scope

- AI analysis, business summaries, file ordering and risk scoring.
- Posting comments back to GitHub.
- Filtering, sorting and labels.
- Detecting new commits after the initial ingestion.

## Acceptance Criteria

- [ ] Creating a ticket for a valid PR URL ends with title, author, repository and PR number populated.
- [ ] Ticket status moves from `not-started` to `understanding` while ingesting, and a failure is visible on the ticket.
- [ ] All changed files are stored with status, additions and deletions, and their diffs can be retrieved.
- [ ] Re-creating a ticket for the same PR URL does not create duplicates or duplicate file rows.
- [ ] Workflow start and activity failures are logged and retryable via the refresh endpoint.
- [ ] Invalid, private-without-access and nonexistent PR URLs return clear errors.
- [ ] The UI shows metadata, commits, files and a diff viewer for a real PR.
- [ ] Backend unit tests cover the activity (mocked `gh`), the ingestion persistence and the new endpoints.
- [ ] Frontend tests cover the list, detail and diff viewer states.
- [ ] CI (mypy, ruff, pytest, frontend typecheck, lint, build and tests) passes.

## Technical Notes

- Reuse `subprocess_manager` and the `gh` CLI for GitHub access; no new GitHub token handling.
- Keep activities idempotent so Temporal retries are safe (upsert files by ticket and path).
- Large diffs: cap or truncate per-file diff size, and flag truncation in the API.
- The workflow sandbox needs `review_pilot` imports passed through, as the worker already configures.
