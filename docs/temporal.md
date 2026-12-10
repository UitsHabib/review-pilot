# Temporal Workflows

## Overview

ReviewPilot uses Temporal for durable, long-running PR analysis workflows. Workflows survive process restarts, retries, and timeouts automatically.

## Architecture

### Components

1. **Temporal Server**: Orchestration engine (runs in Docker)
2. **Temporal Worker**: Executes workflows and activities (separate Python process)
3. **Temporal Client**: Initiates workflows from FastAPI

### Communication

```
FastAPI (temporal_client.start_pr_analysis_workflow)
    ↓ (gRPC)
Temporal Server (persist workflow state, manage execution)
    ↓ (gRPC)
Temporal Worker (execute workflow logic and activities)
    ↓
GitHub Service Activity (fetch PR metadata via gh CLI)
    ↓ (results)
Temporal Server (persist activity results)
    ↓
FastAPI (get workflow status)
```

## Workflows

### PRAnalysisWorkflow

**Purpose**: Analyze a GitHub PR to extract metadata and prepare for review.

**Input**: `pr_url` (string)

**Output**: `PRAnalysisResult`
```python
@dataclass
class PRAnalysisResult:
    pr_url: str
    title: str
    author: str
    pr_number: int
    repository: str
    files_count: int
    commits_count: int
```

**Execution Flow**:
1. Accept PR URL as input
2. Execute `fetch_pr_metadata` activity with 5-minute timeout
3. Activity calls `gh pr view` to fetch metadata
4. Return structured result with PR details

**Retry Policy**:
- Initial interval: 1 second
- Maximum interval: 1 minute
- Maximum attempts: 3

**Example**:
```python
result = await workflow.execute_activity(
    fetch_pr_metadata,
    "https://github.com/owner/repo/pull/123",
    start_to_close_timeout=timedelta(minutes=5),
    retry_policy=retry_policy,
)
```

## Activities

### fetch_pr_metadata

**Purpose**: Fetch GitHub PR information using gh CLI.

**Input**: `pr_url` (string)

**Output**: `GitHubPRMetadata`
```python
@dataclass
class GitHubPRMetadata:
    title: str
    author: str
    pr_number: int
    repository: str
    files: list[str]
    commits: list[str]
```

**Implementation**:
- Uses `subprocess_manager` for subprocess execution
- Runs: `gh pr view <url> --json title,author,number,repository,files,commits`
- Timeout: 60 seconds
- Error handling: Raises RuntimeError on gh CLI failure

**Testing**:
```python
# Mock subprocess_manager in tests
@pytest.fixture
def mock_subprocess_manager(mocker):
    return mocker.patch('review_pilot.providers.ai.subprocess_manager')

# Activity tests use WorkflowEnvironment
async def test_fetch_pr_metadata():
    async with WorkflowEnvironment.start_time_skipping() as env:
        client = env.client
        handle = await client.execute_workflow(
            fetch_pr_metadata,
            "https://github.com/owner/repo/pull/1",
        )
        result = await handle.result()
        assert result.title == "..."
```

## Worker Configuration

### Process Management

**Start Worker**:
```bash
pnpm dev:worker
# Or manually:
cd backend && uv run python -m review_pilot.workflows.workers.main
```

**Graceful Shutdown**:
- Receives SIGTERM signal
- Calls `worker.close()` to stop accepting new work
- Allows in-flight activities to complete
- Cleans up connections
- Exits cleanly (exit code 0)

**Restart Recovery**:
- Worker connects to Temporal server
- Resumes any in-progress workflows
- Retries failed activities per retry policy
- No manual intervention needed

### Configuration

```python
Worker(
    client,
    task_queue="default",
    workflows=[PRAnalysisWorkflow],
    activities=[fetch_pr_metadata],
    max_concurrent_activities=4,  # Limit concurrent activities
    namespace="default",
)
```

## Monitoring

### Temporal Web UI

Access at: http://localhost:8081

**Features**:
- View running and completed workflows
- Inspect workflow execution history
- View activity results and errors
- Replay failed workflows for debugging

**Navigation**:
1. Namespaces → default
2. Workflows tab → see all workflows
3. Click workflow ID to view details
4. Event History shows step-by-step execution

### Logging

Worker logs JSON events:
```json
{
  "timestamp": "2024-12-10T10:00:00",
  "level": "INFO",
  "logger": "temporalworker",
  "message": "Starting Temporal worker..."
}
```

## Development Workflow

### Add New Workflow

1. **Create workflow definition** in `workflows/definitions/`:
   ```python
   @workflow.defn
   class MyWorkflow:
       @workflow.run
       async def run(self, input: str) -> Result:
           # Workflow logic
           pass
   ```

2. **Register in worker** (`workflows/workers/main.py`):
   ```python
   self.worker = Worker(
       ...,
       workflows=[MyWorkflow, PRAnalysisWorkflow],
       ...
   )
   ```

3. **Add client method** (`workflows/client.py`):
   ```python
   async def start_my_workflow(self, input: str) -> str:
       workflow_id = str(uuid.uuid4())
       await self.client.execute_workflow(
           MyWorkflow.run,
           input,
           id=workflow_id,
           task_queue="default",
       )
       return workflow_id
   ```

4. **Test the workflow** using WorkflowEnvironment

### Add New Activity

1. **Create activity** in `workflows/activities/`:
   ```python
   async def my_activity(input: str) -> Result:
       # Activity logic
       pass
   ```

2. **Register in worker**:
   ```python
   self.worker = Worker(
       ...,
       activities=[my_activity, fetch_pr_metadata],
       ...
   )
   ```

3. **Call from workflow**:
   ```python
   result = await workflow.execute_activity(
       my_activity,
       input,
       start_to_close_timeout=timedelta(minutes=5),
       retry_policy=retry_policy,
   )
   ```

## Testing Patterns

### Unit Test Activity

```python
@pytest.mark.asyncio
async def test_fetch_pr_metadata(mocker):
    mocker.patch(
        'review_pilot.workflows.activities.github_service.subprocess_manager.run_command',
        return_value=ProcessResult(
            stdout='{"title": "Test PR", ...}',
            stderr='',
            exit_code=0,
        )
    )
    
    result = await fetch_pr_metadata("https://github.com/owner/repo/pull/1")
    assert result.title == "Test PR"
```

### Test Workflow

```python
@pytest.mark.asyncio
async def test_pr_analysis_workflow():
    async with WorkflowEnvironment.start_time_skipping() as env:
        # Mock activities
        env.worker.activities = [mock_fetch_pr_metadata]
        
        client = env.client
        handle = await client.execute_workflow(
            PRAnalysisWorkflow.run,
            "https://github.com/owner/repo/pull/1",
        )
        result = await handle.result()
        assert result.files_count > 0
```

### Test Durability

```python
@pytest.mark.integration
async def test_workflow_survives_restart():
    # Start workflow
    handle = await client.execute_workflow(
        PRAnalysisWorkflow.run,
        "https://github.com/owner/repo/pull/1",
    )
    
    # Stop worker gracefully
    await worker.close()
    
    # Restart worker
    worker = Worker(...)
    await worker.start()
    
    # Workflow continues and completes
    result = await handle.result()
    assert result.pr_number == 1
```

## Troubleshooting

### "Connection refused: Temporal server"

Check if Temporal is running:
```bash
docker compose ps temporal
# Should show: temporal ... (healthy)
```

Restart:
```bash
docker compose down temporal
docker compose up -d temporal
# Wait 10-15 seconds for startup
```

### "Activity timeout"

Workflow logs show exceeded timeout. Increase timeout:
```python
await workflow.execute_activity(
    fetch_pr_metadata,
    pr_url,
    start_to_close_timeout=timedelta(minutes=10),  # Increased from 5
)
```

### "Workflow stuck in RUNNING"

1. Check Temporal UI for hung activity
2. Cancel workflow via CLI:
   ```bash
   tctl workflow cancel --workflow_id=<id>
   ```
3. Restart worker to resume other workflows

### "Activity results missing"

Activity may have timed out but succeeded. Check:
1. Temporal UI → workflow details → event history
2. Activity logs (check Docker logs)
3. Increase activity timeout if activity is legitimately slow

## Production Considerations

For Phase 2+:
- Multiple task queues for priority workflows
- Activity heartbeats for long-running tasks
- Workflow versioning for safe code updates
- Dead letter queue for unrecoverable failures
- Metrics and alerts on workflow duration/failures
- Temporal server clustering for HA
