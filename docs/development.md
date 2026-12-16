# Development Guide

## Prerequisites

- **Node.js**: LTS (18+)
- **pnpm**: 8.0+
- **Python**: 3.11+
- **PostgreSQL**: 15+
- **Docker & Docker Compose**: Latest
- **gh CLI**: Installed and authenticated (`gh auth login`)
- **Claude CLI**: Installed and authenticated (`claude auth login`)
- **uv**: Python package manager

## Initial Setup

1. **Clone and install dependencies**:
   ```bash
   git clone <repo-url>
   cd review-pilot
   pnpm install
   cd backend && uv sync && cd ..
   ```

2. **Configure environment**:
   ```bash
   cp .env.example .env.local
   # Edit .env.local with local PostgreSQL credentials if needed
   ```

   `.env.local` is read from the repo root or from `backend/` (which wins if both exist), whatever
   directory a command runs from. Environment variables override both.

   `DATABASE_URL` uses the psycopg 3 driver (`postgresql+psycopg://`). `postgresql+asyncpg://` and
   bare `postgresql://` URLs are converted to it at startup, with a warning. Only the scheme
   changes: asyncpg-only query options such as `ssl=` are not translated (psycopg uses `sslmode=`).

3. **Start infrastructure**:
   ```bash
   docker compose up -d
   # Wait for services to start (check with: docker compose ps)
   ```

4. **Apply database migrations**:
   ```bash
   cd backend && uv run alembic upgrade head && cd ..
   ```

## Development Commands

### Frontend Development
```bash
pnpm dev:frontend
# Starts Vite dev server on http://localhost:5173
```

### Backend Development
```bash
pnpm dev:backend
# Starts FastAPI with auto-reload on http://localhost:8000
```

### Temporal Worker
```bash
pnpm dev:worker
# Starts Temporal worker daemon (run in separate terminal)
```

### All-in-One Development
```bash
pnpm dev
# Starts frontend, backend, and worker with concurrent output
# Press Ctrl+C to stop all three services
```

## Testing

### Frontend Tests
```bash
pnpm --filter frontend test          # Run all tests
pnpm --filter frontend test:ui       # Open Vitest UI
pnpm --filter frontend coverage      # Generate coverage report
```

### Backend Tests
```bash
cd backend
uv run pytest                         # Run all tests
uv run pytest tests/api/             # Run API tests only
uv run pytest -v -s                  # Verbose with output
uv run pytest --co                   # List tests without running
```

### Combined Test Run
```bash
pnpm test
# Runs frontend and backend tests
```

## Type Checking and Linting

### Frontend
```bash
pnpm --filter frontend typecheck    # TypeScript strict mode check
pnpm --filter frontend lint         # ESLint + Prettier check
```

### Backend
```bash
cd backend
uv run mypy src/                     # Type checking
uv run ruff check .                  # Linting
```

### Combined
```bash
pnpm typecheck                       # All type checks
pnpm lint                            # All linting
```

## Database Migrations

### Create New Migration
```bash
cd backend
uv run alembic revision --autogenerate -m "description of changes"
# Review the generated migration in alembic/versions/
```

### Apply Migrations
```bash
cd backend
uv run alembic upgrade head          # Apply all pending
uv run alembic upgrade +1            # Apply next migration
```

### Rollback Migrations
```bash
cd backend
uv run alembic downgrade -1          # Rollback one migration
uv run alembic downgrade base        # Rollback all migrations
```

## Infrastructure Management

### Start Services
```bash
docker compose up -d
# PostgreSQL: localhost:5432
# Temporal: localhost:8081 (UI), localhost:7233 (gRPC)
```

### View Logs
```bash
docker compose logs -f postgres     # PostgreSQL logs
docker compose logs -f temporal     # Temporal logs
docker compose logs                 # All services
```

### Stop Services
```bash
docker compose stop                 # Stop without removing
docker compose down -v              # Stop and remove (keeps data)
docker compose down -v --remove-orphans  # Complete cleanup
```

## Development Workflow

1. Create feature branch: `git checkout -b feature/my-feature`
2. Make changes in frontend, backend, or both
3. Run tests: `pnpm test`
4. Run type checking: `pnpm typecheck`
5. Run linting: `pnpm lint`
6. Create commit: `git commit -m "Description"`
7. Create PR and address review feedback

## SWR Configuration

Frontend data fetching uses SWR with these defaults:
- **revalidateOnFocus**: false (don't refetch when window regains focus)
- **revalidateOnReconnect**: true (refetch when network reconnects)
- **dedupingInterval**: 60000 (1 minute, deduplicate identical requests)
- **shouldRetryOnError**: true (automatically retry failed requests)

To customize:
```typescript
const { data, error, isLoading, mutate } = useSWR(
  key,
  fetcher,
  {
    revalidateOnFocus: false,
    revalidateOnReconnect: true,
    dedupingInterval: 60000,
    shouldRetryOnError: true,
  }
);
```

## Troubleshooting

### "Command gh not found"
Install: `brew install gh` (macOS), or see https://cli.github.com/ for other platforms
Authenticate: `gh auth login`

### "Command claude not found"
Install: `brew install anthropic/brew/claude`
Authenticate: `claude auth login`

### "PostgreSQL connection refused"
Check: `docker compose ps` → postgres should be "healthy"
Reset: `docker compose down -v && docker compose up -d`

### "Temporal server unreachable"
Check: http://localhost:8081 in browser
Wait: Temporal takes 10-15s to fully startup
Logs: `docker compose logs temporal | tail -20`

### "TypeError: Cannot find module '@...'/"
Clear cache and reinstall:
```bash
pnpm install
cd backend && uv sync && cd ..
```

## Debugging

### Backend with Debugger
```bash
cd backend
uv run python -m debugpy.adapter --listen 5678 -- -m uvicorn review_pilot.main:app --reload
```

### View Temporal Workflows
Open: http://localhost:8081
Namespaces → default → Workflows

### Database Inspection
```bash
# Using psql (if installed)
psql postgresql://user:password@localhost:5432/review_pilot
# \dt           # List tables
# SELECT * FROM review_tickets;
```

## Performance Profiling

### Frontend
```bash
pnpm --filter frontend build
# Check bundle size in dist/
```

### Backend
```bash
cd backend
# Add Prometheus metrics in future versions
```
