# ReviewPilot

A local-first, AI-assisted GitHub PR review workstation. ReviewPilot provides intelligent code review suggestions powered by your
authenticated Claude / Copilot CLIs, with a dark React frontend, a Python FastAPI backend, and a distributable macOS desktop app.

It's a personal, single-user tool meant to run on your own machine — see [Security / scope](#security--scope) below
before running it anywhere else.

![AI-reviewed PR diff with inline findings](images/pr-diff-with-ai-review.png)

## Quick Start

### Prerequisites

- Node.js (LTS) and pnpm
- Python 3.11+ and `uv` (Python package manager)
- [GitHub CLI](https://cli.github.com/) (`gh`), already authenticated: `gh auth login`
- [Claude CLI](https://docs.claude.com/en/docs/claude-code) (`claude`), already authenticated: `claude auth login`
  (GitHub Copilot CLI is also supported and can be added as an AI provider)

ReviewPilot shells out to both CLIs for their already-authenticated credentials — it never stores a GitHub token or
an API key itself (see [docs/security.md](docs/security.md)).

Data is stored locally in SQLite at `~/Library/Application Support/ReviewPilot/reviewpilot.db` on macOS
(`~/.local/share/reviewpilot/reviewpilot.db` elsewhere). No PostgreSQL, Temporal, Docker or separate worker process is needed:
migrations run automatically on launch and background jobs run inside the backend process.

### Installation

```bash
# Install frontend dependencies
pnpm install

# Install backend dependencies (from backend directory)
cd backend && uv sync
cd ..
```

### Running the Application

1. **Start the backend** (migrations run automatically at startup):
   ```bash
   pnpm dev:backend
   ```

2. **Start the frontend** in another terminal:
   ```bash
   pnpm dev:frontend
   ```

   Or start both together:
   ```bash
   pnpm dev
   ```

3. **Verify everything is running**:
   - Frontend: http://localhost:5173
   - Backend health: http://localhost:8000/health

4. **Start your first review**: open http://localhost:5173 and paste a GitHub PR URL
   (e.g. `https://github.com/owner/repo/pull/123`) into the box at the top — that creates a review ticket and kicks
   off analysis.

### Testing

```bash
# Run all tests
pnpm test

# Run frontend tests only
pnpm --filter frontend test --run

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

## Mac app

A distributable desktop build is in `desktop/` — an Electron shell that bundles the built frontend, a
PyInstaller-packaged backend, and runs it on a random localhost port with a single-instance lock. It uses the same
database (`~/Library/Application Support/ReviewPilot/reviewpilot.db`); migrations run automatically on launch.

Requirements to build (Apple Silicon macOS): Node 20+, `uv`, and the Xcode Command Line Tools.

```bash
cd desktop
npm install
npm run dist          # builds frontend + backend and writes desktop/release/ReviewPilot-<version>-arm64.dmg (+ .zip)
```

`npm run dist:dir` builds only the `.app` (in `desktop/release/mac-arm64/`). `npm start` runs the desktop shell
against the local backend venv + `apps/frontend/dist` (run `pnpm build` first).

The produced app is **ad-hoc signed** so it runs locally on the build Mac. Distributing it to other Macs without
Gatekeeper warnings requires an Apple Developer ID certificate and notarization, which are not configured yet.
The app looks for `gh` / `claude` / `copilot` in common install locations (`/opt/homebrew/bin`, `~/.local/bin`,
nvm dirs, etc.); if a CLI lives somewhere else, set its full path in **AI providers**.

The desktop app checks GitHub Releases for updates on launch (and via **Check for Updates…** in the app menu). Pushing
a tag like `v0.1.1` runs `.github/workflows/release-macos.yml`, which builds and publishes the DMG/zip plus the
`latest-mac.yml` update feed. Silent installs require Developer ID signing + notarization; unsigned builds fall back
to opening the release download page. See `desktop/README.md`.

## Migrating existing data from PostgreSQL

Existing ReviewPilot data can be moved from PostgreSQL to SQLite without losing ids or rows:

```bash
cd backend
uv run --with 'psycopg[binary]' python scripts/migrate_from_postgres.py
```

Run it against an empty SQLite target (the default path above). Every table is copied and verified row-for-row.

## Project Structure

```
review-pilot/
├── apps/
│   └── frontend/           # React + Vite + TypeScript + Tailwind
├── backend/                # Python FastAPI + SQLAlchemy + SQLite
├── desktop/                # Electron shell, PyInstaller build and auto-update
├── docs/                   # Architecture and development documentation
└── package.json            # Monorepo configuration
```

## Documentation

- [Architecture](./docs/architecture.md) - System design and component overview
- [Development Guide](./docs/development.md) - Setup, commands, and workflows
- [Database Schema](./docs/database.md) - Models, migrations, and schema design
- [Background jobs](./docs/workflows.md) - In-process workflow design and testing
- [AI Providers](./docs/ai-providers.md) - Claude and Copilot CLI integration
- [Security](./docs/security.md) - Credential handling and secure practices

## Security / scope

ReviewPilot has **no authentication** and is built to run on `localhost` for one person (see
[docs/security.md](docs/security.md) for the full rundown). Don't expose the backend (`:8000`) or frontend (`:5173`)
to an untrusted network or the internet:

- It acts on GitHub **as you** — it posts review comments and submits Approve/Request-Changes/Comment reviews using
  your own `gh` CLI session. Anyone who can reach the API can trigger those actions under your GitHub identity.
- It runs the `claude` / `copilot` CLI against the code you point it at, using your authenticated session.

## License

MIT — see [LICENSE](LICENSE).
