# ReviewPilot

A local-first, AI-assisted GitHub PR review workstation. ReviewPilot provides intelligent code review suggestions powered by Claude and Pydantic AI, with a modern React frontend and Python FastAPI backend.

## Quick Start

### Prerequisites

- Node.js (LTS) and pnpm
- Python 3.11+
- PostgreSQL 15+
- Docker and Docker Compose (for Temporal)
- `gh` CLI (GitHub) and `claude` CLI installed and authenticated
- `uv` package manager for Python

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

## License

MIT
