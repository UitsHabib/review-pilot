# Background Workflow Design

ReviewPilot runs its pipelines as in-process `asyncio` tasks inside the FastAPI backend. There is no external workflow
server or separate worker process — matching the rest of the local-first app.

## Orchestration

- `workflows/runner.py` keeps a map of `workflow_id -> asyncio.Task` and exposes `start`, `is_running` and `shutdown`.
- `workflows/client.py` exposes `workflow_client` with the four entry points: PR ingestion, file analysis, PR
  understanding and findings review.
- `workflows/definitions/` holds the orchestration functions and their input/result dataclasses.
- `workflows/activities/` holds the actual work (GitHub CLI calls, LLM calls, persistence). Activities are plain async
  functions; `workflows/retry.py` applies bounded retries with the same backoff shapes the workflows used before.

## Persistence and recovery

Every stage writes its status to the ticket (`ingestion_status`, `analysis_status`, `understanding_status`,
`findings_status`) and logs progress to `analysis_logs`, so the UI polls the database exactly as before.

On backend startup (`workflows/recovery.py`):

- any ticket left `pending`/`running` by a previous process is marked `failed` with error code `interrupted`,
- any workflow execution left `PENDING`/`RUNNING` is marked `FAILED`,
- stale git worktrees are swept.

The user can retry from the UI; completed files are preserved by the existing re-plan logic (`failed_only` / skip rules).
