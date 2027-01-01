# AI Provider Integration

## Overview

ReviewPilot abstracts AI analysis through a `BaseAgent` interface and resolves providers by key:

- `claude` (built-in): runs the authenticated `claude` CLI in headless mode with read-only tools
  (`Read,Grep,Glob`) when a local codebase worktree is available, or with no tools for diff-only analysis.
- `copilot` (built-in): runs the authenticated `copilot` CLI with read-only tools (`view glob grep`).
- User-defined providers (AI providers dialog): extra accounts of a built-in kind (different command/env) or
  **custom** CLIs (`{prompt}` substitution or prompt on stdin; response read from stdout as JSON).

No API keys are stored by ReviewPilot; authentication happens through each CLI's own login flow.

## Provider selection

The **AI providers** dialog lets you list, add, edit, test and remove providers. Each run records which provider
was used, and every run can choose its provider in the UI. The provider key is stored on usage rows.

## Custom CLI providers

`CustomCLIAgent` runs a command line supplied by the user:

- `{prompt}` in the command is replaced by the prompt.
- Without `{prompt}`, the prompt is written to stdin.
- The CLI's stdout must contain the expected JSON response.

Each provider has a **Test** button that runs a tiny prompt through the configured command.

## Error handling

Provider failures are surfaced in the UI and recorded on the ticket (`cli_error`, `timeout`, `malformed_output`,
etc.). Malformed JSON output is retried once where the pipeline supports it. Usage (Claude USD / Copilot AIC and
tokens) is extracted
from the CLI's native output and stored per call in `ai_usage`.
