# ReviewPilot

A local-first, AI-assisted GitHub PR review workstation. ReviewPilot provides intelligent code review suggestions powered by Claude and Pydantic AI, with a modern React frontend, a Python FastAPI backend, and Temporal orchestrating the analysis workflows.

It's a personal, single-user tool meant to run on your own machine — see [Security / scope](#security--scope) below
before running it anywhere else.

![AI-reviewed PR diff with inline findings](images/pr-diff-with-ai-review.png)

## Quick Start

### Prerequisites

- Node.js (LTS) and pnpm
- Python 3.11+
- PostgreSQL 15+
- Docker and Docker Compose (for Temporal)
- `uv` package manager for Python
- [GitHub CLI](https://cli.github.com/) (`gh`), already authenticated: `gh auth login`
- [Claude CLI](https://docs.claude.com/en/docs/claude-code) (`claude`), already authenticated: `claude auth login`

  ReviewPilot shells out to both CLIs for their already-authenticated credentials — it never stores a GitHub token or
  an API key itself (see [docs/security.md](docs/security.md)).

### Installation

```bash
# Install frontend dependencies
pnpm install

# Install backend dependencies (from backend directory)
cd backend && uv sync
cd ..

# Copy environment template
cp .env.example .env.local
# Edit .env.local with your configuration
```

### Running the Application

1. **Start infrastructure** (PostgreSQL and Temporal):
   ```bash
   docker compose up -d
   ```

2. **Apply database migrations**:
   ```bash
   cd backend && uv run alembic upgrade head
   cd ..
   ```

3. **Start development servers** (all three in parallel):
   ```bash
   pnpm dev
   ```

   Or start them individually:
   ```bash
   # Terminal 1 - Frontend
   pnpm dev:frontend

   # Terminal 2 - Backend FastAPI
   pnpm dev:backend

   # Terminal 3 - Temporal worker
   pnpm dev:worker
   ```

4. **Verify everything is running**:
   - Frontend: http://localhost:5173
   - Backend health: http://localhost:8000/health
   - Temporal UI: http://localhost:8081

5. **Start your first review**: open http://localhost:5173 and paste a GitHub PR URL
   (e.g. `https://github.com/owner/repo/pull/123`) into the box at the top — that creates a review ticket and kicks
   off analysis.

### Testing

```bash
# Run all tests
pnpm test

# Run frontend tests only
pnpm --filter frontend test

# Run backend tests only
cd backend && uv run pytest
```

### Type Checking and Linting

```bash
# Type check everything
pnpm typecheck

# Lint everything
pnpm lint
```

## Project Structure

```
review-pilot/
├── apps/
│   └── frontend/           # React + Vite + TypeScript
├── backend/                # Python FastAPI + SQLAlchemy
├── docs/                   # Architecture and development documentation
├── docker-compose.yml      # PostgreSQL and Temporal infrastructure
└── package.json            # Monorepo configuration
```

## Documentation

- [Architecture](./docs/architecture.md) - System design and component overview
- [Development Guide](./docs/development.md) - Setup, commands, and workflows
- [Database Schema](./docs/database.md) - Models, migrations, and schema design
- [Temporal Workflows](./docs/temporal.md) - Workflow design and testing
- [AI Providers](./docs/ai-providers.md) - Pydantic AI and Claude CLI integration
- [Security](./docs/security.md) - Credential handling and secure practices

## Stopping Infrastructure

```bash
# Stop and remove containers
docker compose down -v

# Or just stop without removing data
docker compose stop
```

## Security / scope

ReviewPilot has **no authentication** and is built to run on `localhost` for one person (see
[docs/security.md](docs/security.md) for the full rundown). Don't expose the backend (`:8000`), frontend (`:5173`),
or Temporal UI (`:8081`) to an untrusted network or the internet:

- It acts on GitHub **as you** — it posts review comments and submits Approve/Request-Changes/Comment reviews using
  your own `gh` CLI session. Anyone who can reach the API can trigger those actions under your GitHub identity.
- It runs the `claude` CLI against the code you point it at, using your authenticated Claude session.

## License

MIT — see [LICENSE](LICENSE).
