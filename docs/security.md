# Security Practices

## Credential Handling

### GitHub Authentication

**Strategy**: Use `gh` CLI authentication (backend-only)

**Implementation**:
- User runs `gh auth login` once to authenticate
- gh CLI stores credentials securely in OS keychain
- Backend uses gh CLI via subprocess (no credentials in app)
- Application never touches GitHub tokens

**Benefits**:
- No secrets in .env files
- No credential rotation needed
- Leverages existing gh authentication
- Credentials stay in secure OS storage

**Example**:
```python
# Backend code (safe)
result = await subprocess_manager.run_command(
    ["gh", "pr", "view", pr_url, "--json", "title"],
)
# gh CLI automatically uses authenticated user from keychain
```

### Claude Authentication

**Strategy**: Use `claude` CLI authentication (backend-only)

**Implementation**:
- User runs `claude auth login` once
- CLI stores credentials securely
- Backend calls claude CLI via subprocess
- Application never handles API keys

**Example**:
```python
# Backend code (safe)
result = await subprocess_manager.run_command(
    ["claude", "api", "messages", "create", "--prompt", text],
)
# claude CLI uses authenticated API key from secure storage
```

### Database Credentials

**Configuration**:
```bash
# .env.local (NEVER commit)
DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/review_pilot
```

**Security**:
- .gitignore prevents committing .env.local
- .env.example shows template without secrets
- Pydantic Settings validates on startup
- Connection pooling limits connection count
- Credentials only in backend process memory

### Frontend - No Secrets

**Rule**: Frontend (React app) must NEVER contain:
- API keys
- Database credentials
- GitHub tokens
- Claude API keys

**All sensitive operations** happen in backend FastAPI:
- API calls to external services
- Database access
- Credential usage

**Frontend** can safely:
- Call backend HTTP endpoints
- Display public data
- Accept user input

## Subprocess Safety

### Command Injection Prevention

**Safe** (always use in ReviewPilot):
```python
# Commands as list (no shell injection)
result = await subprocess_manager.run_command(
    ["gh", "pr", "view", pr_url, "--json", "title"],
)
```

**Unsafe** (never do this):
```python
# Never use shell=True or string concatenation
result = await subprocess_manager.run_command(
    f"gh pr view {pr_url}",  # VULNERABLE!
    shell=True,
)
```

### Implementation Details

SubprocessManager enforces safety:
```python
async def run_command(self, cmd: list[str], ...) -> ProcessResult:
    if not isinstance(cmd, list) or not cmd:
        raise ValueError("Command must be a non-empty list")
    # cmd is passed directly to exec, no shell interpretation
    process = await asyncio.create_subprocess_exec(*cmd, ...)
```

**Result**: Each argument is passed as-is, shell metacharacters are literal.

### Path Validation

**Git Operations** (future):
```python
# When accessing Git repositories
def validate_repo_path(path: str) -> bool:
    # Ensure path is within allowed directory
    if not os.path.isabs(path) or ".." in path:
        return False
    # Ensure path exists
    return os.path.isdir(path)
```

## HTTP Security

### CORS Configuration

**Configured for localhost only**:
```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

**Protection**:
- Frontend (Vite) on 5173 only
- Production deploys must update this
- Prevents CSRF from other origins
- Do not use `allow_origins=["*"]` in production

### HTTPS (Future)

For production:
- Use TLS/SSL for all HTTP endpoints
- Enforce HTTPS with HSTS headers
- Use certificate validation

### Input Validation

**Pydantic Schemas** validate all inputs:
```python
class ReviewTicketCreate(BaseModel):
    pr_url: str  # Must be valid string
    priority: str = "standard"  # Enum validation

@router.post("/review-tickets")
async def create_ticket(ticket: ReviewTicketCreate):
    # Pydantic validates pr_url format, priority enum
    # Invalid inputs return 400 Bad Request
```

## Environment Variables

### Safe Storage

**Local Development**:
- Use `.env.local` (in .gitignore)
- Copy from `.env.example`
- Never commit `.env.local`

**CI/CD** (future):
- Use GitHub Actions secrets
- Never print secrets in logs
- Use separate tokens per environment

### Validation at Startup

```python
class Settings(BaseSettings):
    database_url: str  # Required
    temporal_host: str  # Required
    
    def __init__(self, **data):
        super().__init__(**data)
        self._validate_required_vars()

# If DATABASE_URL is missing or empty:
# → Exception raised at app startup
# → Fail-fast with clear error message
```

## Logging and Debugging

### No Credentials in Logs

**Safe**:
```python
logger.info(f"Fetching PR from {pr_url}")  # OK - public PR URL
logger.info(f"GitHub analysis completed")  # OK - no secrets
```

**Unsafe** (never log):
```python
logger.info(f"GitHub token: {token}")  # NEVER!
logger.info(f"Database: {settings.database_url}")  # NEVER!
```

### Structured Logging

JSON format allows audit trails:
```json
{
  "timestamp": "2024-12-10T10:00:00",
  "level": "INFO",
  "logger": "review_pilot.api",
  "message": "Ticket created: 550e8400-e29b-41d4-a716-446655440000"
}
```

**Security audit**: Review logs for:
- Unusual activity patterns
- Failed auth attempts (future)
- Error rates and types

## Data Security

### In-Transit

**HTTP vs HTTPS**:
- Local dev: HTTP OK (no credentials in transit)
- Production: HTTPS required

**Example**:
```python
# Frontend calls backend
fetch("http://localhost:8000/health")  # OK locally

# Production:
fetch("https://api.example.com/health")  # Required for prod
```

### At Rest

**Database Encryption** (future):
- Enable PostgreSQL encryption at rest
- Encrypt sensitive columns (future with more sensitive data)
- Use TDE for disk-level encryption

**File Encryption** (if storing sensitive data):
- Encrypt PR review comments before storage
- Decrypt only when needed

### Storage Limitations

**What's stored**:
- PR metadata (URL, author, files) - public
- File reviews and risk scores - analysis results
- Workflow execution status - non-sensitive

**What's NOT stored**:
- GitHub credentials - managed by gh CLI
- Claude API keys - managed by claude CLI
- User passwords - not applicable (gh auth)

## Access Control

### Local Development

**No authentication** in Phase 1:
- Application runs locally
- Only accessible to developer
- No multi-user/multi-tenant concerns

**Future** (Phase 3+):
- Add user authentication (OAuth2, JWT)
- Implement role-based access control
- Audit logging of sensitive operations

### Principle of Least Privilege

**FastAPI Routes**:
- Routes only expose necessary data
- ReviewTicket endpoints return only review data
- No admin endpoints to modify system config

**Repositories**:
- Each repository handles single entity type
- No cross-entity privileges

## Vulnerable Dependencies

### Scanning

Regularly check for vulnerabilities:
```bash
# Frontend
npm audit

# Backend
pip-audit
```

### Updating Dependencies

```bash
# Frontend
npm update  # or pnpm update

# Backend
uv pip install --upgrade <package>
```

## Testing for Security

### SQL Injection Tests

```python
def test_sql_injection_in_pr_url(client):
    # Repository uses SQLAlchemy ORM (parameterized queries)
    # Input is never interpreted as SQL
    response = client.post("/review-tickets", json={
        "pr_url": "'; DROP TABLE review_tickets; --"
    })
    # Should create ticket with literal URL value
    assert response.status_code == 200
```

### Path Traversal Tests

```python
# If file operations implemented:
def test_path_traversal_blocked():
    # Path validation prevents:
    path = "../../../etc/passwd"
    # validate_repo_path(path) → False
```

### XSS Prevention

Frontend escapes all user input:
```tsx
// React auto-escapes by default
<div>{ticket.title}</div>  // Safe

// Never use dangerouslySetInnerHTML unless necessary
// <div dangerouslySetInnerHTML={{ __html: user_input }} />  // Dangerous!
```

## Incident Response (Future)

For Phase 2+:
- Security incident response plan
- Log retention and audit trails
- Intrusion detection monitoring
- Regular security audits

## Compliance Considerations

### Data Privacy

- ReviewPilot processes public PR data (GitHub)
- Respects GitHub's Terms of Service
- Doesn't store excessive user data
- Future: add privacy policy, consent forms

### Code of Conduct

- Responsible disclosure for security issues
- Fix vulnerabilities before public disclosure
- Maintain transparent security updates

## Checklist

### Before Production Deployment

- [ ] Enable HTTPS/TLS
- [ ] Update CORS to production origins
- [ ] Use separate database with strong password
- [ ] Enable database encryption at rest
- [ ] Implement user authentication
- [ ] Add rate limiting
- [ ] Enable audit logging
- [ ] Scan dependencies for vulnerabilities
- [ ] Security code review
- [ ] Penetration testing
- [ ] Privacy policy and terms

### During Development

- [ ] Never commit secrets
- [ ] Use .env.local for credentials
- [ ] Validate all inputs
- [ ] Escape all outputs
- [ ] Use parameterized queries (ORMs)
- [ ] Log security-relevant events
- [ ] Run dependency vulnerability scans
- [ ] Keep dependencies updated

## Resources

- [OWASP Top 10](https://owasp.org/www-project-top-ten/)
- [FastAPI Security](https://fastapi.tiangolo.com/advanced/security/)
- [SQLAlchemy Security](https://docs.sqlalchemy.org/en/20/dialects/postgresql.html)
- [React Security](https://react.dev/learn#avoiding-an-xss-attack)
- [GitHub Security Best Practices](https://github.com/security)
