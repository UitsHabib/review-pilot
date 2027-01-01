# ReviewPilot Architecture

## Overview

ReviewPilot is a local-first, AI-assisted GitHub PR review workstation with two runtime components plus an optional desktop shell:

1. **Frontend**: React + Vite + TypeScript + Tailwind (dark sage/amber theme)
2. **Backend**: Python FastAPI + SQLAlchemy + SQLite, with in-process `asyncio` background jobs
3. **Desktop shell** (optional): Electron app that bundles the built frontend and a PyInstaller-frozen backend

## Component Architecture

### Frontend (apps/frontend)
- Vite development server on http://localhost:5173
- TypeScript with strict mode for type safety
- Context API + useReducer for state management
- SWR for data fetching with configurable retry behavior
- Feature-based organization (review-ticket, AI providers, etc.)
- In the packaged desktop app the frontend is served by the local backend on the same origin

### Backend (backend)
- FastAPI application on http://localhost:8000 (health at `/health`)
- SQLite database in `~/Library/Application Support/ReviewPilot/reviewpilot.db` (macOS)
- SQLAlchemy 2 async sessions via `aiosqlite`
- In-process asyncio tasks for ingestion, analysis, understanding and findings (no Temporal, no separate worker)
- Repositories layer abstracts database access
- Pydantic schemas for request/response validation
- Structured JSON logging for debugging
- Serves the built frontend when `RP_STATIC_DIR` is set (desktop packaging)

## Communication Flow

```
Frontend (Vite or bundled)
    ↓ HTTP/JSON
FastAPI Backend
    ├→ Repositories → SQLite
    └→ In-process task runner → Activities (GitHub CLI, AI CLI, DB)
```

## Data Model

### Core Entities

- **ReviewTicket**: Top-level review request (pr_url, status, priority, pipeline states)
- **FileReview**: Per-file analysis (file_path, risk_score, importance, diff, review state)
- **PRCommit**, **ReviewFinding**, **ReviewStep**, **ReviewComment**: PR details and reviewer workflow state
- **AIConversation**, **AIProvider**, **AIUsage**: AI chat/provider configuration and usage accounting
- **RepositorySetting**: Remembered local clone path per repository
- **WorkflowExecution**: Execution record for ingestion jobs

### Relationships

- ReviewTicket 1→N FileReview, PRCommit, ReviewFinding, ReviewStep, ReviewComment, AIUsage
- ReviewTicket 1→N AIConversation, WorkflowExecution
- FileReview 1→N AIConversation

## Key Design Decisions

1. **SQLite for local storage**: zero external services, migrations run automatically on launch
2. **In-process background tasks**: pipelines persist status in the database and are retried from the UI after restart
3. **GitHub CLI integration**: avoids OAuth tokens, leverages existing `gh` auth
4. **Context API for state**: simple, no extra dependencies, adequate for a single-user app
5. **Repositories pattern**: database abstraction, easy to test, maintainable
6. **Structured logging**: JSON format supports debugging
7. **Desktop packaging**: Electron + PyInstaller + electron-updater (GitHub Releases)

## Scalability Considerations

- Single user/local machine by design
- SQLite WAL mode allows the background jobs to write while the UI polls
- Bounded concurrency for AI calls (`ANALYSIS_CONCURRENCY`)
- SWR deduplication and polling intervals tuned for local use

## Security Model

- GitHub credentials in `gh` CLI (backend-only)
- Claude/Copilot CLI authentication (backend-only)
- CORS configured for the local Vite dev server only
- Subprocess execution with no shell interpolation
- Don't expose the backend or frontend to an untrusted network (no authentication)
