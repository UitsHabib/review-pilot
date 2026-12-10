# ReviewPilot Architecture

## Overview

ReviewPilot is a local-first, AI-assisted GitHub PR review workstation with three main components:

1. **Frontend**: React + Vite + TypeScript
2. **Backend**: Python FastAPI with SQLAlchemy
3. **Worker**: Temporal workflow executor for async PR analysis

## Component Architecture

### Frontend (apps/frontend)
- Vite development server on http://localhost:5173
- TypeScript with strict mode for type safety
- Context API + useReducer for state management
- SWR for data fetching with configurable retry behavior
- Feature-based organization (review-ticket, ai-conversation, etc.)

### Backend (backend)
- FastAPI application on http://localhost:8000
- PostgreSQL for persistent storage
- Repositories layer abstracts database access
- Pydantic schemas for request/response validation
- Structured JSON logging for debugging

### Worker (backend worker process)
- Standalone Temporal worker process
- Executes PR analysis workflows
- Runs in separate process from FastAPI
- Graceful SIGTERM shutdown for clean workflow completion

## Communication Flow

```
Frontend (Vite)
    ↓ HTTP/JSON
FastAPI Backend
    ├→ Repositories → PostgreSQL
    └→ Temporal Client → Workflow Initiation
                            ↓
                        Temporal Worker
                            ├→ GitHub Service Activity
                            └→ AI Analysis Activities
```

## Data Model

### Core Entities

- **ReviewTicket**: Top-level review request (pr_url, status, priority)
- **FileReview**: Per-file analysis (file_path, risk_score, importance)
- **AIConversation**: Chat history and analysis results
- **WorkflowExecution**: Temporal workflow tracking

### Relationships

- ReviewTicket 1→N FileReview
- ReviewTicket 1→N AIConversation
- ReviewTicket 1→N WorkflowExecution
- FileReview 1→N AIConversation

## Key Design Decisions

1. **Temporal for async workflows**: Durable execution, easy restarts, Temporal UI for monitoring
2. **GitHub CLI integration**: Avoids OAuth tokens, leverages existing gh auth
3. **Context API for state**: Simple, no extra dependencies, adequate for MVP
4. **Repositories pattern**: Database abstraction, easy to test, maintainable
5. **Structured logging**: JSON format supports future observability, easier debugging
6. **Separate worker process**: Decouples request handling from long-running workflows

## Scalability Considerations

- Single Temporal namespace/task queue (MVP)
- Connection pooling on PostgreSQL (20 connections, 0 overflow)
- SWR deduplication at 1-minute intervals
- Worker concurrency: 4 max concurrent activities

## Security Model

- GitHub credentials in gh CLI (backend-only)
- Claude CLI authentication (backend-only)
- CORS configured for localhost:5173 only
- Subprocess execution with no shell interpolation
- Environment variables validated at startup
