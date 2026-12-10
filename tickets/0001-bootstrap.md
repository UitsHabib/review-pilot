# Ticket 0001: Project Bootstrap

**Status:** In Progress  
**Priority:** Critical  
**Created:** 2026-12-10  
**Assignee:** ReviewPilot Team

## Objective

Establish the foundational architecture, tech stack, and development infrastructure for ReviewPilot — a local-first, AI-assisted GitHub PR review workstation.

## Context

ReviewPilot is a desktop application designed to streamline code reviews by integrating AI analysis, intelligent file ordering, GitHub synchronization, and comprehensive tracking. See [`../purpose.md`](../purpose.md) for the complete feature specification.

## MVP Scope

The initial release will focus on:

1. **Core PR Management**
   - GitHub PR URL input and metadata extraction
   - PR information display (title, author, description, commits)
   - Diff viewer with syntax highlighting
   - Basic file navigation

2. **AI Integration**
   - Claude CLI integration for code analysis
   - Basic file importance scoring
   - Risk assessment per file
   - Simple code question answering

3. **Local-First Architecture**
   - Electron-based desktop application
   - Local backend server for GitHub API and Git operations
   - SQLite for review ticket persistence
   - No remote backend dependencies

4. **GitHub Integration**
   - OAuth authentication
   - PR metadata fetching
   - Comment posting (basic)
   - Review submission (Approve/Request Changes)

## Architecture

### Tech Stack

**Frontend:**
- React 18+ (UI framework)
- TypeScript (type safety)
- Tailwind CSS (styling)
- Vite (build tool)
- SWR (data fetching)

**Desktop:**
- Electron (desktop framework)
- Electron Forge (build & packaging)

**Backend:**
- Node.js + Express (local HTTP server)
- TypeScript (type safety)
- SQLite + Prisma (data persistence)
- Octokit (GitHub API)

**AI Integration:**
- Child process subprocess calls to Claude CLI
- Future: GitHub Copilot CLI support

**Development:**
- Node.js 18+
- npm/pnpm (package management)
- Git (version control)

### Project Structure

```
review-pilot/
├── packages/
│   ├── desktop/              # Electron main process & IPC
│   │   ├── main/
│   │   ├── preload/
│   │   └── forge.config.js
│   ├── frontend/             # React application
│   │   ├── src/
│   │   ├── public/
│   │   └── vite.config.ts
│   ├── backend/              # Express server
│   │   ├── src/
│   │   ├── api/
│   │   ├── services/
│   │   ├── db/
│   │   └── cli/
│   └── shared/               # Shared types & utilities
│       └── types/
├── docs/
│   ├── architecture.md
│   ├── api.md
│   └── development.md
├── tickets/
├── pnpm-workspace.yaml
├── tsconfig.json
└── package.json
```

### Core Data Models

```typescript
// Review Ticket
interface ReviewTicket {
  id: string;
  prUrl: string;
  githubPrId: number;
  repository: string;
  title: string;
  author: string;
  status: 'not-started' | 'understanding' | 'reviewing' | 'waiting' | 'completed';
  priority: 'urgent' | 'high' | 'standard' | 'low';
  createdAt: Date;
  startedAt?: Date;
  completedAt?: Date;
}

// File Review
interface FileReview {
  id: string;
  ticketId: string;
  filePath: string;
  status: 'not-reviewed' | 'reviewed' | 'needs-attention' | 'skipped';
  riskScore: number;
  importance: 'critical' | 'high' | 'medium' | 'low';
  reviewedAt?: Date;
}

// AI Conversation
interface AiConversation {
  id: string;
  ticketId: string;
  fileId?: string;
  codeSelection?: string;
  messages: Message[];
  createdAt: Date;
}
```

### Communication Flow

```
Frontend (React)
    ↓ IPC
Electron Main Process
    ↓ HTTP
Backend (Express)
    ├── GitHub API (Octokit)
    ├── Git Operations
    ├── Database (SQLite)
    └── Claude CLI (subprocess)
```

## Development Phases

### Phase 1: Foundation (Weeks 1-2)
- [ ] Project scaffolding with monorepo setup
- [ ] Backend Express server with basic routing
- [ ] Frontend React app with main layout
- [ ] Electron app with IPC communication
- [ ] SQLite schema and Prisma setup
- [ ] GitHub authentication flow

### Phase 2: PR Management (Weeks 3-4)
- [ ] PR URL input and metadata extraction
- [ ] GitHub PR fetching and storage
- [ ] Diff viewer component
- [ ] File list and navigation
- [ ] Review ticket lifecycle (create, update, complete)

### Phase 3: AI Integration (Weeks 5-6)
- [ ] Claude CLI subprocess integration
- [ ] File importance analysis
- [ ] Risk scoring per file
- [ ] Code question answering interface
- [ ] Conversation history management

### Phase 4: GitHub Integration (Weeks 7-8)
- [ ] Comment posting to GitHub
- [ ] Review submission (Approve/Request Changes/Comment)
- [ ] Comment syncing and display
- [ ] PR status synchronization

### Phase 5: Polish & Launch (Week 9)
- [ ] Error handling and recovery
- [ ] Performance optimization
- [ ] Security review
- [ ] Documentation
- [ ] Packaging and distribution

## Key Setup Instructions

### Prerequisites
```bash
# Required
- Node.js 18+
- Git
- Claude CLI (installed and authenticated)
- GitHub account with token

# Optional
- GitHub Copilot CLI
```

### Initial Setup
```bash
# Clone repository
git clone https://github.com/UitsHabib/review-pilot.git
cd review-pilot

# Install dependencies
pnpm install

# Configure environment
cp .env.example .env.local
# Edit .env.local with:
# - GITHUB_TOKEN
# - CLAUDE_CLI_PATH
```

### Development Commands
```bash
# Install workspace dependencies
pnpm install

# Start development
pnpm dev:desktop   # Electron with hot reload
pnpm dev:backend   # Express server
pnpm dev:frontend  # Vite dev server

# Build for production
pnpm build:desktop
pnpm build:backend

# Run tests
pnpm test

# Type checking
pnpm typecheck
```

## Critical Decisions

### 1. Monorepo with pnpm workspaces
- **Rationale:** Allows independent but coordinated development of frontend, backend, and desktop components
- **Alternative considered:** Separate repositories (rejected - too fragmented)

### 2. Local backend instead of web app
- **Rationale:** Better security, no network dependency, full access to Git and CLI
- **Alternative considered:** Electron renderer process (rejected - better separation of concerns)

### 3. Claude CLI over API calls
- **Rationale:** User controls their own token spending, works offline, better security
- **Alternative considered:** Direct API calls (rejected - cost visibility poor)

### 4. SQLite for persistence
- **Rationale:** Zero external dependency, simple backup/restore, sufficient for local use
- **Alternative considered:** PostgreSQL (rejected - overkill, adds infra burden)

### 5. Prisma ORM
- **Rationale:** Strong TypeScript support, automated migrations, easy schema changes
- **Alternative considered:** Raw SQL (rejected - more error-prone, less maintainable)

## Success Criteria

- ✅ Application launches without errors
- ✅ Can authenticate with GitHub
- ✅ Can fetch PR metadata and diff
- ✅ Diff viewer renders correctly with syntax highlighting
- ✅ Can send code selections to Claude CLI
- ✅ Can post comments to GitHub
- ✅ Runs entirely on localhost with no remote dependencies
- ✅ Review tickets persist across sessions

## Blockers & Risks

| Risk | Impact | Mitigation |
|------|--------|-----------|
| Claude CLI compatibility | High | Test early with both Claude and Copilot CLIs |
| Electron learning curve | Medium | Use Electron Forge templates, reference examples |
| GitHub API rate limits | Medium | Implement caching, batch requests where possible |
| Diff parsing complexity | Medium | Use library (e.g., `diff-match-patch`), handle edge cases |
| IPC communication bugs | High | Comprehensive IPC testing, type-safe message passing |

## Dependencies to Install

```json
{
  "frontend": [
    "react@18",
    "react-dom@18",
    "typescript",
    "tailwindcss",
    "vite",
    "swr"
  ],
  "backend": [
    "express",
    "typescript",
    "@prisma/client",
    "octokit",
    "dotenv"
  ],
  "desktop": [
    "electron",
    "electron-squirrel-startup"
  ],
  "shared": [
    "typescript"
  ]
}
```

## Next Steps

1. Create monorepo structure with pnpm workspaces
2. Set up TypeScript configuration across packages
3. Initialize backend Express server
4. Initialize frontend React app with Vite
5. Create Electron scaffolding with Electron Forge
6. Set up Prisma schema and SQLite database
7. Implement GitHub OAuth flow
8. Create basic diff viewer component

## References

- [ReviewPilot Purpose & Features](../purpose.md)
- [Electron Documentation](https://www.electronjs.org/docs)
- [Prisma Documentation](https://www.prisma.io/docs/)
- [Octokit Documentation](https://octokit.github.io/rest.js/)
- [Claude CLI Documentation](https://github.com/anthropics/claude-cli)

---

**Last Updated:** 2026-12-10  
**Updated By:** Claude Haiku 4.5
