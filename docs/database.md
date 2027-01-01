# Database Schema and Migrations

## Overview

ReviewPilot stores data in SQLite (async SQLAlchemy via `aiosqlite`).

- macOS: `~/Library/Application Support/ReviewPilot/reviewpilot.db`
- other: `~/.local/share/reviewpilot/reviewpilot.db`
- override: `RP_DATABASE_URL=sqlite+aiosqlite:////absolute/path/reviewpilot.db`

The SQLite engine enables `PRAGMA foreign_keys=ON`, WAL journal mode, `busy_timeout=5000` and `synchronous=NORMAL`.

## Tables

### review_tickets
| Column | Purpose |
|--------|---------|
| id | UUID primary key |
| pr_url / github_pr_id / repository / title / author | PR identity and metadata |
| status | not-started, understanding, reviewing, waiting, completed |
| priority | P0–P4 |
| ingestion_status / ingestion_error | PR import pipeline state |
| analysis_status / analysis_error / analysis_summary / analysis_areas | AI file analysis state |
| understanding_status / understanding_error / understanding_brief | PR understanding state |
| findings_status / findings_error / findings_mode | AI review findings state |
| *_head_sha | PR head each run was produced against |
| created_at / started_at / completed_at | timestamps |

### file_reviews
Per-file diff and analysis results (`ticket_id` FK cascade, unique `(ticket_id, file_path)`): file_path, status,
risk_score, importance, reviewed_at, change_type, additions, deletions, previous_path, diff, diff_truncated,
rationale, role, contribution, analysis_status, analysis_error.

### Other tables
- `pr_commits`: commits of each ticket (unique `(ticket_id, sha)`)
- `analysis_logs`: live pipeline output lines per ticket
- `review_findings`: AI findings pinned to file/line ranges
- `review_steps`: suggested reading order
- `review_comments`: draft comments and GitHub posting state
- `ai_conversations`, `ai_providers`, `ai_usage`: AI chat/provider config and usage accounting
- `repository_settings`: remembered local clone paths
- `workflow_executions`: ingestion execution records

All ticket-owned tables cascade on ticket delete (SQLite foreign keys enabled). Timestamps are naive UTC.

## Migrations

Alembic revisions live in `backend/alembic/versions/` and are written to work on SQLite.

```bash
cd backend
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "describe change"
```

Migrations also run in-process on backend startup (`review_pilot.migrate.run_migrations`).

## Testing

Backend tests use an in-memory SQLite database created from the SQLAlchemy models (`tests/conftest.py`), so no
external services are needed. `tests/db/` checks the schema and migration helpers.

## Migrating from PostgreSQL

If you have data from the earlier PostgreSQL/Temporal version, copy it into a fresh SQLite database:

```bash
cd backend
RP_SOURCE_DATABASE_URL=postgresql+psycopg://user:password@127.0.0.1:54330/review_pilot \
  uv run --with 'psycopg[binary]' python scripts/migrate_from_postgres.py
```

The script copies every row preserving ids, then verifies every table matches row-for-row.

## Backups

Stop the app and copy the SQLite file:

```bash
cp ~/Library/Application\ Support/ReviewPilot/reviewpilot.db ~/Desktop/reviewpilot-backup.db
```

SQLite writes WAL files while the app is running; copying after quitting is simplest and safest.
