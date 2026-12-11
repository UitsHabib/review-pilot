# AI Provider Integration

## Overview

ReviewPilot abstracts AI analysis through a `BaseAgent` interface. Multiple providers can be implemented and swapped without changing business logic.

## BaseAgent Interface

```python
class BaseAgent(ABC):
    @abstractmethod
    async def analyze(self, prompt: str, context: str | None = None) -> AnalysisResult:
        """Analyze code and return structured result."""
        pass

    @abstractmethod
    async def check_availability(self) -> bool:
        """Check if the agent is available and functional."""
        pass
```

## Implemented Providers

### PydanticAIAgent

**Status**: Available (placeholder implementation)

**Configuration**:
- No external authentication required
- Installed as Python package dependency

**Availability Check**:
```python
async def check_availability(self) -> bool:
    try:
        import pydantic_ai
        return True
    except ImportError:
        return False
```

**Usage**:
```python
agent = PydanticAIAgent()
if await agent.check_availability():
    result = await agent.analyze(
        prompt="Review this code for security issues",
        context=code_snippet
    )
    print(result.content)
```

### ClaudeAIAgent

**Status**: Available

**Prerequisites**:
- Claude CLI installed: `brew install anthropic/brew/claude`
- Authenticated: `claude auth login`

**Configuration**:
```python
# In .env.local
CLAUDE_CLI_PATH=/usr/local/bin/claude  # or just 'claude' if in PATH
```

**Availability Check**:
```python
async def check_availability(self) -> bool:
    try:
        result = await subprocess_manager.run_command(
            [self.cli_path, "--version"],
            timeout=10,
        )
        return result.exit_code == 0
    except Exception:
        return False
```

**Usage**:
```python
agent = ClaudeAIAgent()
if await agent.check_availability():
    result = await agent.analyze(
        prompt="Review this code for performance issues",
        context=code_snippet
    )
    print(result.content)
```

**Subprocess Execution**:
- Uses `subprocess_manager` for safe execution
- Command: `claude api messages create --prompt <prompt>`
- Timeout: 300 seconds (5 minutes)
- Output: Captured from subprocess stdout
- Errors: Returned as RuntimeError with stderr message

## Provider Abstraction

### SubprocessManager

Handles safe subprocess execution for CLI tools.

```python
class SubprocessManager:
    async def run_command(
        self,
        cmd: list[str],
        timeout: int = 300,
        cwd: str | None = None,
    ) -> ProcessResult:
        """Run command with timeout and proper cleanup."""
```

**Safety Features**:
- Commands must be passed as `list[str]` (no shell injection)
- SIGTERM sent on timeout for graceful shutdown
- Stdout and stderr captured separately
- Returns exit code for error handling

**Example**:
```python
result = await subprocess_manager.run_command(
    ["/usr/local/bin/gh", "pr", "view", pr_url, "--json", "title"],
    timeout=60,
)
```

## Startup Validation

Backend FastAPI startup validates AI provider availability:

```python
@app.on_event("startup")
async def startup() -> None:
    # Check Claude CLI
    claude_agent = ClaudeAIAgent()
    if not await claude_agent.check_availability():
        raise Exception(
            "Claude CLI not available. Install via 'brew install anthropic/brew/claude' "
            "and authenticate with 'claude auth login'"
        )
    # Pydantic AI is a library, always available if installed
    logger.info("All startup checks passed")
```

**Validation Strategy**:
- **Eager** (startup): gh CLI and Claude CLI availability
- **Lazy** (on first use): Temporal server, PostgreSQL connectivity

## Adding New Providers

### Template

```python
from review_pilot.providers.ai.interfaces import BaseAgent, AnalysisResult
from review_pilot.providers.ai.subprocess_manager import subprocess_manager

class CustomAIAgent(BaseAgent):
    def __init__(self) -> None:
        self.name = "custom-ai"
        # Initialize provider-specific config

    async def analyze(
        self, prompt: str, context: str | None = None
    ) -> AnalysisResult:
        """Analyze code using custom provider."""
        combined_prompt = f"{context}\n{prompt}" if context else prompt
        
        # Call custom provider (via subprocess, API, library, etc.)
        try:
            result = await self._call_custom_provider(combined_prompt)
            return AnalysisResult(
                content=result,
                metadata={"provider": self.name},
            )
        except Exception as e:
            raise RuntimeError(f"Custom analysis failed: {str(e)}")

    async def check_availability(self) -> bool:
        """Check if custom provider is available."""
        try:
            # Custom availability check logic
            return await self._verify_provider()
        except Exception:
            return False
```

### Integration Steps

1. **Create provider file** in `src/review_pilot/providers/ai/<name>_agent.py`
2. **Implement BaseAgent interface** with analyze() and check_availability()
3. **Add to __init__.py** for export
4. **Register in startup validation** if CLI-based
5. **Add tests** in `tests/providers/`
6. **Document** in this file

### Example: Copilot CLI (Future)

```python
class CopilotAIAgent(BaseAgent):
    def __init__(self) -> None:
        self.name = "copilot-cli"
        self.cli_path = settings.copilot_cli_path

    async def analyze(self, prompt: str, context: str | None = None) -> AnalysisResult:
        combined_prompt = f"{context}\n{prompt}" if context else prompt
        result = await subprocess_manager.run_command(
            [self.cli_path, "analyze", combined_prompt],
            timeout=300,
        )
        if result.exit_code != 0:
            raise RuntimeError(f"Copilot error: {result.stderr}")
        return AnalysisResult(content=result.stdout, metadata={"provider": self.name})

    async def check_availability(self) -> bool:
        try:
            result = await subprocess_manager.run_command(
                [self.cli_path, "--version"],
                timeout=10,
            )
            return result.exit_code == 0
        except Exception:
            return False
```

## AI Usage Tracking

Every `agent.analyze()` call returns `AnalysisResult.usage` (`providers/ai/usage.py`) in the CLI's native units: Claude reports USD and tokens (from `--output-format json`), Copilot reports AIC, premium requests and tokens (from `--usage-output-file`). The two are never converted or summed together.

The summary, per-file analysis and understanding activities store one `ai_usage` row per call (including malformed-output retries). `GET /review-tickets/{id}/usage` returns per-provider totals and the per-call list, shown as the collapsible "AI usage" panel on the ticket. Usage is best-effort: a call whose usage cannot be read is stored as `unavailable`/`partial` and the ticket is flagged `incomplete`.

## Usage in Workflows

Agents typically run in Temporal activities, not HTTP handlers:

```python
# In a workflow activity
async def analyze_code_activity(code: str) -> AnalysisResult:
    agent = ClaudeAIAgent()  # or PydanticAIAgent(), etc.
    
    if not await agent.check_availability():
        raise RuntimeError("AI provider unavailable")
    
    result = await agent.analyze(
        prompt="Identify security vulnerabilities",
        context=code
    )
    return result
```

## Configuration

### Environment Variables

```bash
# .env.local
CLAUDE_CLI_PATH=claude                    # Path to Claude CLI
# COPILOT_CLI_PATH=gh                    # Future: GitHub Copilot

# Provider selection (future enhancement)
# PREFERRED_PROVIDER=claude               # or pydantic-ai
```

### Runtime Selection

For Phase 2+, provider selection can be:
- Per workflow (choose based on code complexity)
- Per user (preferences)
- Per prompt (different tools for different tasks)

## Testing

### Mock Provider

```python
@pytest.fixture
def mock_claude_agent(mocker):
    mock = mocker.patch('review_pilot.providers.ai.ClaudeAIAgent')
    mock.return_value.analyze = mocker.AsyncMock(
        return_value=AnalysisResult(
            content="Mock analysis result",
            metadata={"provider": "mock"}
        )
    )
    mock.return_value.check_availability = mocker.AsyncMock(return_value=True)
    return mock

async def test_code_analysis_with_mock_agent(mock_claude_agent):
    agent = mock_claude_agent.return_value
    result = await agent.analyze("test code")
    assert "Mock" in result.content
```

### Test Availability Checks

```python
@pytest.mark.asyncio
async def test_claude_unavailable(mocker):
    mocker.patch(
        'review_pilot.providers.ai.subprocess_manager.run_command',
        side_effect=TimeoutError("CLI timeout")
    )
    
    agent = ClaudeAIAgent()
    available = await agent.check_availability()
    assert available is False
```

## Performance Considerations

### Subprocess Overhead
- Each analysis spawns a process (~100ms startup)
- Consider caching for repeated prompts
- Future: Consider persistent agent processes

### Timeout Values
- Claude CLI: 300s (5 minutes) - allows for model inference
- GitHub CLI: 60s - metadata fetching is fast
- Adjust based on observed latency

### Concurrency
- Worker allows 4 concurrent activities
- Multiple analyses can run in parallel
- Monitor subprocess resource usage

## Troubleshooting

### "Claude CLI not available"

```bash
# Verify installation
which claude
claude --version

# Re-authenticate if needed
claude auth login

# Restart backend
pnpm dev:backend
```

### "Subprocess timeout"

If analysis takes longer than timeout:
```python
# Increase timeout in agent implementation
await subprocess_manager.run_command(
    cmd,
    timeout=600,  # Increased to 10 minutes
)
```

### "Provider analysis failed"

Check:
1. Provider CLI is working standalone
2. Subprocess manager logs (JSON logs)
3. Activity logs in Temporal UI
4. Test availability check: `await agent.check_availability()`

## Future Enhancements

- **OpenAI Integration**: GPT-4 for code analysis
- **Local Models**: LLaMA, Mistral running locally
- **Provider Fallback**: Try Claude, fallback to Pydantic AI
- **Cost Optimization**: Use cheaper models for simple tasks
- **Streaming**: Stream analysis results as they arrive
- **Caching**: Cache analyses for identical code snippets
