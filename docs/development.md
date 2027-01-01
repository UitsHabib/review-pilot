# Development Guide

## Prerequisites

- **Node.js**: LTS (18+)
- **pnpm**: 8.0+
- **Python**: 3.11+
- **gh CLI**: Installed and authenticated (`gh auth login`)
- **Claude CLI** (and/or Copilot CLI): Installed and authenticated
- **uv**: Python package manager

No database server, Docker, or Temporal server is required.

## Initial Setup

1. **Clone and install dependencies**:
   ```bash
   git clone <repo-url>
   cd review-pilot
   pnpm install
   cd backend && uv sync && cd ..
   ```

2. **Optional configuration**:
   ```bash
   cp .env.example .env.example.backup   # reference only; all settings have defaults
   ```
   Backend overrides use the `RP_` prefix (e.g. `RP_LOG_LEVEL=DEBUG`) in `backend/.env.local`.

The SQLite database is created automatically in `~/Library/Application Support/ReviewPilot/reviewpilot.db`
(macOS) or `~/.local/share/reviewpilot/reviewpilot.db` (elsewhere), and migrations run when the backend starts.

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

### All-in-One Development
```bash
pnpm dev
# Starts frontend and backend together
```

## Testing

### Frontend Tests
```bash
pnpm --filter frontend test --run
pnpm --filter frontend test:ui
pnpm --filter frontend coverage
```

### Backend Tests
```bash
cd backend
uv run pytest
uv run pytest tests/api/
uv run pytest -v -s
uv run pytest --co
```

### Combined Test Run
```bash
pnpm test
```

## Type Checking and Linting

```bash
pnpm --filter frontend typecheck
pnpm --filter frontend lint

cd backend
uv run mypy src/
uv run ruff check .
```

## Database Migrations

```bash
cd backend
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "describe change"
```

Migrations are portable SQLite-compatible Alembic revisions. The backend also runs `upgrade head` automatically
on startup.

## Desktop App

```bash
cd desktop
npm install
npm run dist:dir   # .app only in desktop/release/mac-arm64/
npm run dist       # .dmg + .zip in desktop/release/
```

See [../desktop/README.md](../desktop/README.md) for packaging and auto-update details.

## Troubleshooting

### Database issues
The database file lives in the per-user data directory above. Back it up by copying the `.db` file. Reset by moving
that file aside; the next launch recreates the schema.

### "GitHub CLI not available"
Ensure `gh` is on your PATH and run `gh auth login`.

### AI CLI errors
Check the CLI is installed and logged in, or configure a custom command in the **AI providers** dialog. In the
packaged Mac app, CLIs are looked up in common install locations plus your PATH.

### Background job appears stuck
If the app quits while a job is running, the next launch marks it failed with the `interrupted` error; retry from the
ticket UI (completed work is kept where applicable).
