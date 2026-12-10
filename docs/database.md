# Database Schema and Migrations

## Schema Overview

ReviewPilot uses PostgreSQL 15 with four core tables:

### review_tickets
Main entity representing a GitHub PR review request.

| Column | Type | Constraints | Purpose |
|--------|------|-----------|---------|
| id | UUID | PK | Unique identifier |
| pr_url | VARCHAR | NOT NULL, INDEX | GitHub PR URL (unique lookup) |
| github_pr_id | INTEGER | NOT NULL | GitHub PR number |
| repository | VARCHAR | NOT NULL | Repo owner/name |
| title | VARCHAR | NOT NULL | PR title (auto-fetched) |
| author | VARCHAR | NOT NULL | PR author (auto-fetched) |
| status | ENUM | NOT NULL, INDEX | Current state (not-started, understanding, reviewing, waiting, completed) |
| priority | ENUM | NOT NULL | Priority level (urgent, high, standard, low) |
| created_at | TIMESTAMP | NOT NULL | Creation time |
| started_at | TIMESTAMP | NULL | When review started |
| completed_at | TIMESTAMP | NULL | When review completed |

Indexes:
- pr_url (fast lookup by URL)
- status (filtering by state)

### file_reviews
Per-file analysis results.

| Column | Type | Constraints | Purpose |
|--------|------|-----------|---------|
| id | UUID | PK | Unique identifier |
| ticket_id | UUID | FK → review_tickets, INDEX | Parent ticket |
| file_path | VARCHAR | NOT NULL | Relative path in repo |
| status | ENUM | NOT NULL, INDEX | Review state (not-reviewed, reviewed, needs-attention, skipped) |
| risk_score | FLOAT | NOT NULL | Risk assessment (0.0-1.0) |
| importance | ENUM | NOT NULL | Business impact (critical, high, medium, low) |
| reviewed_at | TIMESTAMP | NULL | When analysis completed |

Indexes:
- ticket_id (fetch files by ticket)
- status (filter by review state)

Relationships:
- FK: review_tickets (CASCADE DELETE)

### ai_conversations
Chat history and analysis messages.

| Column | Type | Constraints | Purpose |
|--------|------|-----------|---------|
| id | UUID | PK | Unique identifier |
| ticket_id | UUID | FK → review_tickets, INDEX | Parent ticket |
| file_id | UUID | FK → file_reviews, NULL, INDEX | Specific file or ticket-level |
| created_at | TIMESTAMP | NOT NULL | Message creation |
| updated_at | TIMESTAMP | NOT NULL | Last update |

Indexes:
- ticket_id (fetch conversations by ticket)
- file_id (fetch file-specific conversations)

Relationships:
- FK: review_tickets (CASCADE DELETE)
- FK: file_reviews (SET NULL if file deleted)

### workflow_executions
Temporal workflow tracking.

| Column | Type | Constraints | Purpose |
|--------|------|-----------|---------|
| id | UUID | PK | Unique identifier |
| ticket_id | UUID | FK → review_tickets, NOT NULL | Parent ticket |
| workflow_id | VARCHAR | NOT NULL, INDEX | Temporal workflow ID |
| run_id | VARCHAR | NULL | Temporal run ID |
| workflow_type | VARCHAR | NOT NULL | Workflow name (pr_analysis, etc.) |
| status | VARCHAR | NOT NULL | Current state (RUNNING, COMPLETED, FAILED, etc.) |
| created_at | TIMESTAMP | NOT NULL | Creation time |
| updated_at | TIMESTAMP | NOT NULL | Last update |

Indexes:
- workflow_id (lookup by Temporal ID)

Relationships:
- FK: review_tickets (CASCADE DELETE)

## Migration Workflow

### Creating Migrations

1. **Modify model** in `backend/src/review_pilot/models/`:
   ```python
   class ReviewTicket(Base):
       new_column = Column(String, nullable=False)
   ```

2. **Generate migration**:
   ```bash
   cd backend
   uv run alembic revision --autogenerate -m "add new_column to review_tickets"
   ```

3. **Review generated migration** in `alembic/versions/`:
   - Verify column types and constraints
   - Add custom SQL if needed (e.g., data backfill)
   - Ensure it's idempotent (safe to re-run)

4. **Apply migration**:
   ```bash
   uv run alembic upgrade head
   ```

5. **Verify schema**:
   ```bash
   psql postgresql://user:password@localhost:5432/review_pilot -c "\dt"
   ```

### Rollback Migrations

```bash
# Rollback one migration
uv run alembic downgrade -1

# Rollback to base (empty schema)
uv run alembic downgrade base

# Check current revision
uv run alembic current
```

## Test Database Isolation

Backend tests use in-memory SQLite for speed:

```python
# In conftest.py
@pytest.fixture
async def async_engine():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    # Fresh schema for each test
```

Each test gets:
- Isolated database (no state leakage)
- Full schema created from models
- Fast execution (in-memory)
- No production data risk

## Querying the Database

### Using SQLAlchemy ORM (Recommended)

```python
from review_pilot.repositories import ReviewTicketRepository

repo = ReviewTicketRepository(db_session)

# Get single ticket
ticket = await repo.get_by_id(ticket_id)
ticket = await repo.get_by_pr_url("https://github.com/owner/repo/pull/123")

# List all tickets
tickets = await repo.list_all(skip=0, limit=100)

# Filter by status
reviewing = await repo.get_all_by_status("reviewing")
```

### Direct Database Access

```bash
psql postgresql://user:password@localhost:5432/review_pilot

# View tables
\dt

# View schema
\d review_tickets

# Query
SELECT * FROM review_tickets WHERE status = 'completed';
SELECT * FROM file_reviews WHERE ticket_id = '<uuid>';
```

## Performance Tuning

### Current Indexes
- `review_tickets.pr_url` - fast PR lookup
- `review_tickets.status` - fast filtering
- `file_reviews.ticket_id` - fast file fetch
- `file_reviews.status` - fast file filtering
- `ai_conversations.ticket_id` - fast conversation fetch
- `ai_conversations.file_id` - fast file conversation fetch
- `workflow_executions.workflow_id` - fast workflow lookup

### Future Optimization
- Composite indexes for multi-column filters
- Partitioning by date if table grows large
- Materialized views for common queries
- Read replicas for scaling reads

## Data Consistency

### Foreign Keys
- CASCADE DELETE: file_reviews, ai_conversations, workflow_executions
  - Deleting a ticket deletes all related records
- SET NULL: ai_conversations.file_id
  - Deleting a file keeps conversations but clears file_id

### Timestamps
- `created_at` - immutable, set once at creation
- `updated_at` - mutable, updated on changes (future)
- `reviewed_at` - nullable, set when review completes

## Backups

### Export Schema
```bash
pg_dump --schema-only postgresql://user:password@localhost:5432/review_pilot > schema.sql
```

### Export Data
```bash
pg_dump postgresql://user:password@localhost:5432/review_pilot > backup.sql
```

### Restore
```bash
psql postgresql://user:password@localhost:5432/review_pilot < backup.sql
```

## Migration Patterns

### Add Column
```python
# In migration file
op.add_column('table_name', sa.Column('new_col', sa.String(), nullable=True))
```

### Drop Column
```python
# Requires downtime, use with care
op.drop_column('table_name', 'column_to_drop')
```

### Add Index
```python
op.create_index('ix_table_column', 'table_name', ['column'])
```

### Add Constraint
```python
op.create_check_constraint('check_risk_score', 'file_reviews',
    'risk_score >= 0.0 AND risk_score <= 1.0')
```
