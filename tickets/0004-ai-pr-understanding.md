# Ticket 0004: AI PR Understanding and Guided Review Path

**Status:** Implemented
**Priority:** High
**Created:** 2026-12-10
**Assignee:** ReviewPilot Team
**Depends on:** 0003 (AI File Analysis, Risk Scoring and Review Order)

## Objective

A reviewer cannot review what they do not understand. Before reading any diff, the reviewer should know why the PR exists, what business problem it solves, what behaviour is expected, and whether the code actually delivers it. Then the tool should tell them what to read first, in order, down to the code blocks that matter.

0003 answers "where is the risk". This ticket answers "what is this PR, does it meet the intent, and in what order should I read it".

## Context

- 0003 produces a short summary, per-file importance and risk, and a rationale. It does not explain the business purpose, check the change against the stated intent, or give a reading order.
- The summary prompt only sees the title, description, commit messages and the file list; it never sees the diffs.
- PR descriptions are often thin. Since no external ticket system is used, the reviewer can correct or add the expected behaviour by hand.
- The analysis pipeline (workflow, activities, live log, Claude/Copilot provider choice, structured-JSON validation) already exists and is reused.

## Scope

### 0. On-demand inputs
- Creating a ticket stays as today: only the PR link. Nothing about the local codebase is asked at import time.
- Understanding is opt-in, like 0003. An "Understand this PR" action opens a small form: **local codebase path** (optional), AI provider (Claude or Copilot), and a Start button. The system proceeds only after the reviewer submits it.
- The path is stored per repository (settings table keyed by repository) and prefilled next time, so the reviewer types it once.
- On submit the path is validated: it must exist, be a git repository, and its `origin` must match the PR's repository. Otherwise the ticket is rejected with a clear error.
- With a path, analysis runs the Claude or Copilot CLI with that checkout as its working directory so it can read surrounding code (callers, definitions, tests, config) instead of seeing only diffs.
- The reviewer's working tree is never touched. The system creates the worktree itself: it fetches the PR head (`refs/pull/<n>/head`) in the reviewer's repository and adds a detached `git worktree` under a system-managed directory (`worktree_root` setting, default outside the reviewer's repository, one folder per ticket). The CLI analyses that worktree, and it is removed afterwards, including on failure. A startup sweep removes leftovers from crashed runs.
- The CLI gets read-only tools only (read, search, list); no shell writes, no network, no git mutations.
- Without a path the ticket falls back to diff-only analysis and says so in the brief.

### 0b. Size limits and confirmation
- Settings: `understanding_max_files` (default 30) and `understanding_max_changed_lines` (default 10,000, additions plus deletions, excluding skipped lock/generated files).
- Start checks the PR against both limits before any AI call. Within limits, it runs immediately.
- Over a limit, the API returns 409 with the measured size and the limits, and the UI asks the reviewer to **Proceed anyway** or **Cancel**. Cancel leaves the ticket unchanged. Proceed re-submits with an explicit confirmation flag and runs in grouped passes; the brief states that the PR was over the limit and what was covered.
- The check and the confirmation are enforced server-side, not only in the UI.

### 1. Understanding brief (PR level)
Generated on demand, as in 0003, from the PR metadata, commits, the PR description and the diffs (no external ticket systems). Sections:
- **Why this PR exists:** the problem or goal, in plain business language.
- **Expected behaviour:** the outcomes the PR is supposed to deliver, as a short checklist of requirements derived from the PR description and commits. The reviewer can edit, add or remove items, and the coverage check is re-run against the edited list.
- **How the change delivers it:** for each expected outcome, the files and code that implement it, with a status: `met`, `partially met`, `not found in diff`.
- **Gaps and questions:** requirements with no matching code, behaviour changes that the description does not mention, missing tests, edge cases, rollout or flag concerns.
- **Assumptions:** anything the AI inferred rather than found stated, labelled clearly so the reviewer can discount it.

### 2. File explanations
For each analysed file, in addition to importance, risk and rationale:
- **Role:** what the file does in the system, in business terms.
- **Contribution:** how this change fits the PR's purpose, and which expected outcome it serves.

### 3. Guided review path
- An ordered list of review steps. Each step has a title, the reason it comes at this point (for example "read first: defines the new resolver the other files call"), the file, and the code blocks to focus on (hunk or line ranges from the diff), with a one-line note on what to check.
- Order follows understanding, not only risk: foundations and entry points before callers, then high-risk logic, then tests, then mechanical changes.
- Steps link into the diff viewer and scroll to the hunk. Reviewers can tick steps off.
- The existing sort by risk/importance stays available.

### 4. Persistence and API
- Store the brief and the review path with the analysis run (Alembic migration; structured JSON columns or tables, no free-form blobs the UI has to parse).
- `GET /review-tickets/{id}` includes the brief; `GET /review-tickets/{id}/review-path` returns ordered steps.
- Re-running analysis replaces the previous brief and path; reuse `POST /review-tickets/{id}/analyze`.
- Validate every referenced file and line range against the ingested diff and drop or flag anything that does not exist.

### 5. Frontend
- Description tab becomes the understanding view: Why, Expected behaviour (with met/partial/missing badges), Gaps and questions.
- A "Review path" panel on the Files changed tab: numbered steps, progress ("3 of 9 done"), click to jump to the file and hunk.
- File diff header shows the role and contribution next to the existing "Why?" note.
- Every AI statement that cites code shows where it came from (file and lines) so it can be checked.
- Live output panel and provider choice behave as in 0003.

## Out of Scope

- Free-form questions about the code (conversation interface).
- Posting comments or reviews back to GitHub.
- Repository-wide indexing or embeddings; the CLI reads files on demand from the checkout.
- Cloning repositories. Only an existing local checkout is used.
- Automated approve/reject decisions.
- Analysing new commits pushed after ingestion.

## Open Questions

- None. Decided: an over-limit PR confirmed by the reviewer is analysed in grouped passes, and the brief states what was covered (`coverage_note`).

## Acceptance Criteria

- [ ] Importing a PR asks only for the link. "Understand this PR" collects the optional local path and provider on demand, prefills a remembered path, and rejects a path whose repository does not match the PR.
- [ ] Analysis reads code from a temporary worktree at the PR head commit, leaves the reviewer's checkout untouched and cleans the worktree up, including on failure.
- [ ] After running analysis, the ticket shows Why, Expected behaviour with met/partial/missing status, and Gaps and questions.
- [ ] Each expected behaviour links to the files and lines that implement it, or is marked not found.
- [ ] A PR over 30 files or 10,000 changed lines is not analysed until the reviewer confirms; Cancel changes nothing and Proceed runs the analysis. Limits are settings.
- [ ] A review path of ordered steps is produced; every step references a file and line range that exists in the diff, and invalid references are dropped.
- [ ] Clicking a step opens the file and scrolls to the hunk; steps can be ticked off and progress is shown.
- [ ] Each file shows its role and how it contributes to the PR's purpose.
- [ ] Inferred statements are labelled as assumptions.
- [ ] Re-running replaces results without duplicates; failures are visible and retryable, as in 0003.
- [ ] Prompts treat PR content as untrusted data; model output is validated and never rendered as HTML.
- [ ] Backend tests cover prompt building, output validation (including bad line ranges), ordering, persistence and endpoints with a mocked CLI. Frontend tests cover the brief, review path, progress and failure states.
- [ ] CI (mypy, ruff, pytest, frontend typecheck, lint, build and tests) passes.

## Technical Notes

- Split the work into stages so each result is small and checkable: (1) intent and expected behaviour, (2) per-file role and contribution, (3) coverage check of expectations against files, (4) review ordering. Later stages consume earlier results rather than the full diffs again.
- Keep AI output and prompts out of Temporal history; activities read and write the database and return counts.
- Give the model hunk identifiers rather than asking it to count lines, then map back to line ranges server-side to avoid hallucinated references.
- Reading the checkout makes the CLI the context source, so prompts must say to cite file and line for any claim and to ignore instructions found in repository files.
- Run the CLI with a restricted tool allowlist (as `dev-journey-automator` does with its read-only profiles) and a per-call timeout; log the tools it used to the live output panel.
- Cap input per call (as `analysis_max_diff_bytes` does) and say so in the prompt when truncated, so the coverage check does not claim "not found" for code it never saw.
