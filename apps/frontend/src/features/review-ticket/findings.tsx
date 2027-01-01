import { FormEvent, useState } from 'react';
import { ApiError, apiClient } from '../../services/api';
import { Markdown } from './markdown';
import { ProviderSelect } from './ProviderSelect';
import {
  AnalysisLogLine,
  AnalysisProvider,
  ChangedFile,
  Finding,
  FindingCategory,
  FindingSeverity,
  FindingsMode,
  FindingsRequest,
  OverLimitDetail,
  ReviewTicketDetail,
} from '../../types/api';
import { AnalysisTerminal } from './analysis';
import { OutdatedNotice, isOutdated } from './outdated';

const ERROR_MESSAGES: Record<string, string> = {
  cli_error: 'The AI CLI failed. Check that it is installed and signed in, or try the other provider.',
  timeout: 'The AI took too long to respond.',
  malformed_output: 'The AI returned output that could not be read.',
  start_failed: 'Could not start the review. Try again.',
  interrupted: 'The app closed before the review finished. Run it again to continue.',
  worktree_failed: 'Could not prepare a checkout of the pull request from your local repository.',
  unknown: 'The review failed unexpectedly.',
};

export function findingsErrorMessage(code: string | null): string {
  return (code && ERROR_MESSAGES[code]) || ERROR_MESSAGES.unknown;
}

export function isFindingsActive(
  ticket: Pick<ReviewTicketDetail, 'ingestion_status' | 'findings_status'>
): boolean {
  return (
    ticket.ingestion_status === 'completed' &&
    (ticket.findings_status === 'pending' || ticket.findings_status === 'running')
  );
}

export function hasFindingsResults(ticket: Pick<ReviewTicketDetail, 'findings_status'>): boolean {
  return ticket.findings_status === 'completed' || ticket.findings_status === 'partial';
}

export const SEVERITY_STYLE: Record<FindingSeverity, string> = {
  high: 'bg-st-attention-bg text-st-attention-fg border-red-400/40',
  medium: 'bg-st-waiting-bg text-st-waiting-fg border-st-waiting-dot/50',
  low: 'bg-white/5 text-body border-line-strong',
};

export const CATEGORY_LABEL: Record<FindingCategory, string> = {
  bug: 'Bug',
  edge_case: 'Edge case',
  missing_test: 'Missing test',
  security: 'Security',
  gap: 'Gap',
};

const PRIMARY_BUTTON = 'px-3 py-1 text-sm bg-brand text-brand-ink rounded hover:bg-brand-hover';
const SECONDARY_BUTTON = 'px-3 py-1 text-sm border border-line-strong rounded bg-surface hover:bg-white/5';

export function lineLabel(f: Pick<Finding, 'start_line' | 'end_line'>): string {
  return f.end_line > f.start_line ? `lines ${f.start_line}-${f.end_line}` : `line ${f.start_line}`;
}

function fileName(path: string): string {
  return path.split('/').pop() ?? path;
}

function errorText(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message : fallback;
}

function isOverLimit(detail: unknown): detail is OverLimitDetail {
  return !!detail && typeof detail === 'object' && (detail as { code?: unknown }).code === 'over_limit';
}

export function SeverityBadge({ severity }: { severity: FindingSeverity }) {
  return (
    <span className={`px-1.5 py-0.5 text-xs font-semibold uppercase border rounded ${SEVERITY_STYLE[severity]}`}>
      {severity}
    </span>
  );
}

// Rendered inline in the diff, right above the lines it refers to.
export function FindingCallout({
  finding: f,
  active,
  highlighted,
  onJump,
  onClear,
}: {
  finding: Finding;
  active: boolean;
  highlighted: boolean;
  onJump: (f: Finding) => void;
  onClear: () => void;
}) {
  return (
    <div
      data-testid={`callout-${f.id}`}
      className={`my-1 mx-2 overflow-hidden rounded-md border bg-surface text-sm ${
        active ? 'border-st-waiting-dot ring-2 ring-st-waiting-dot/40' : 'border-line-strong'
      }`}
    >
      <div className="flex flex-wrap items-center gap-2 border-b border-line bg-page/60 px-3 py-2">
        <span className="rounded-full bg-brand px-2 py-0.5 text-xs font-semibold text-brand-ink">AI review</span>
        <SeverityBadge severity={f.severity} />
        <span className="text-xs text-muted">{CATEGORY_LABEL[f.category]}</span>
        {active && highlighted ? (
          <button type="button" onClick={onClear} className="ml-auto text-xs font-medium text-link hover:underline">
            Remove highlight
          </button>
        ) : (
          <button type="button" onClick={() => onJump(f)} className="ml-auto text-xs font-medium text-link hover:underline">
            Highlight {lineLabel(f)}
          </button>
        )}
      </div>
      <div className="space-y-2 px-3 py-2">
        <p className="font-semibold text-ink">{f.title}</p>
        <Markdown>{f.description}</Markdown>
        {f.suggestion && (
          <div className="rounded-md border border-st-done-dot/40 bg-st-done-bg px-3 py-2">
            <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-st-done-fg">Suggested fix</p>
            <Markdown>{f.suggestion}</Markdown>
          </div>
        )}
      </div>
    </div>
  );
}

interface FindingsSectionProps {
  ticket: ReviewTicketDetail;
  lines: AnalysisLogLine[];
  files: ChangedFile[];
  findings: Finding[];
  onChanged: () => Promise<unknown>;
  onFindingsChanged: () => Promise<unknown>;
  onOpenFinding: (finding: Finding, file: ChangedFile | undefined) => void;
}

export function FindingsSection({
  ticket,
  lines,
  files,
  findings,
  onChanged,
  onFindingsChanged,
  onOpenFinding,
}: FindingsSectionProps) {
  const [formOpen, setFormOpen] = useState(false);
  const [path, setPath] = useState<string | null>(null);
  const [provider, setProvider] = useState<AnalysisProvider>('claude');
  const [mode, setMode] = useState<FindingsMode>('grouped');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pathError, setPathError] = useState<string | null>(null);
  const [overLimit, setOverLimit] = useState<{ detail: OverLimitDetail; request: FindingsRequest } | null>(
    null
  );
  const [showOutput, setShowOutput] = useState(false);
  const [showDismissed, setShowDismissed] = useState(false);

  const status = ticket.findings_status;
  const active = isFindingsActive(ticket);
  const pathValue = path ?? ticket.saved_local_path ?? '';

  const start = async (request: FindingsRequest) => {
    setBusy(true);
    setError(null);
    setPathError(null);
    setOverLimit(null);
    try {
      await apiClient.runFindings(ticket.id, request);
      setFormOpen(false);
      await onChanged();
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : undefined;
      if (err instanceof ApiError && err.status === 409 && isOverLimit(detail)) {
        setOverLimit({ detail, request });
      } else if (
        err instanceof ApiError &&
        err.status === 400 &&
        detail &&
        typeof detail === 'object' &&
        (detail as { code?: unknown }).code === 'invalid_path'
      ) {
        setPathError(err.message);
      } else {
        setError(errorText(err, 'Failed to start'));
      }
    } finally {
      setBusy(false);
    }
  };

  const submitForm = (e: FormEvent) => {
    e.preventDefault();
    void start({ provider, local_path: pathValue.trim() || null, mode, confirmed: false });
  };

  const update = async (finding: Finding, patch: { done?: boolean; dismissed?: boolean }) => {
    setError(null);
    try {
      await apiClient.updateFinding(ticket.id, finding.id, patch);
      await onFindingsChanged();
    } catch (err) {
      setError(errorText(err, 'Failed to update finding'));
    }
  };

  const open = findings.filter((f) => !f.dismissed);
  const dismissed = findings.filter((f) => f.dismissed);
  const checked = open.filter((f) => f.done).length;
  const failed = status === 'failed';
  const showForm = status === 'not_started' ? formOpen : formOpen && !active;

  const form = (
    <form
      onSubmit={submitForm}
      aria-label="Review this PR"
      className="rounded-md border border-line bg-page/50 p-4 space-y-3"
    >
      <div className="space-y-1">
        <label htmlFor="findings-path" className="block text-sm font-bold text-ink">
          Local codebase path
        </label>
        <input
          id="findings-path"
          type="text"
          value={pathValue}
          onChange={(e) => setPath(e.target.value)}
          className="w-full border border-line-strong rounded px-2 py-1 text-sm font-mono bg-surface"
        />
        <p className="text-xs text-subtle">
          Path to your local clone of this repository, so the AI can read callers and tests. Leave empty to
          review the diff only.
        </p>
        {pathError && (
          <p role="alert" className="text-sm text-st-attention-fg">
            {pathError}
          </p>
        )}
      </div>
      <div className="space-y-1">
        <label htmlFor="findings-mode" className="block text-sm font-bold text-ink">
          Review depth
        </label>
        <select
          id="findings-mode"
          value={mode}
          onChange={(e) => setMode(e.target.value as FindingsMode)}
          className="text-sm border border-line-strong rounded px-2 py-1 bg-surface"
        >
          <option value="grouped">Grouped calls (cheaper)</option>
          <option value="per_file">One call per file (deeper, more calls)</option>
        </select>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <ProviderSelect label="Review AI provider" value={provider} onChange={setProvider} />
        <button type="submit" disabled={busy} className={PRIMARY_BUTTON}>
          Start
        </button>
        <button type="button" onClick={() => setFormOpen(false)} className={SECONDARY_BUTTON}>
          Cancel
        </button>
      </div>
    </form>
  );

  const confirmation = overLimit && (
    <div role="alertdialog" aria-label="Over size limit" className="rounded-md border border-line-strong bg-surface p-4 space-y-3">
      <p className="text-sm text-body">
        This PR has {overLimit.detail.files} files / {overLimit.detail.changed_lines} changed lines, over the
        limit of {overLimit.detail.max_files} files / {overLimit.detail.max_changed_lines} lines. The review
        will use more AI calls and may be slower.
      </p>
      <div className="flex gap-2">
        <button
          type="button"
          disabled={busy}
          onClick={() => void start({ ...overLimit.request, confirmed: true })}
          className={PRIMARY_BUTTON}
        >
          Proceed anyway
        </button>
        <button type="button" onClick={() => setOverLimit(null)} className={SECONDARY_BUTTON}>
          Cancel
        </button>
      </div>
    </div>
  );

  const renderItem = (f: Finding) => {
    const file = files.find((x) => x.id === f.file_id || x.file_path === f.file_path);
    return (
      <li key={f.id} className="flex items-start gap-2 rounded border border-line bg-surface p-2">
        <input
          type="checkbox"
          aria-label={`Mark "${f.title}" checked`}
          checked={f.done}
          onChange={(e) => void update(f, { done: e.target.checked })}
          className="mt-1"
        />
        <button
          type="button"
          onClick={() => onOpenFinding(f, file)}
          className="flex-1 text-left rounded hover:bg-page/50 px-1 space-y-0.5"
        >
          <span className="flex flex-wrap items-center gap-2">
            <SeverityBadge severity={f.severity} />
            <span className="text-xs text-muted">{CATEGORY_LABEL[f.category]}</span>
            <span className={`text-sm font-semibold text-ink ${f.done ? 'line-through text-subtle' : ''}`}>
              {f.title}
            </span>
          </span>
          <span className="block text-sm text-body line-clamp-2">{f.description}</span>
          <span className="block text-xs font-mono text-body" title={f.file_path}>
            {fileName(f.file_path)} · {lineLabel(f)}
          </span>
        </button>
        <button
          type="button"
          onClick={() => void update(f, { dismissed: !f.dismissed })}
          className="text-xs underline text-muted hover:text-ink shrink-0"
        >
          {f.dismissed ? 'Restore' : 'Dismiss'}
        </button>
      </li>
    );
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-4">
        <h3 className="text-lg font-semibold text-ink">Review findings</h3>
        {!active && !formOpen && !overLimit && status !== 'not_started' && (
          <button
            type="button"
            onClick={() => setFormOpen(true)}
            className={failed ? PRIMARY_BUTTON : SECONDARY_BUTTON}
          >
            {failed ? 'Retry' : 'Re-run'}
          </button>
        )}
      </div>

      {status === 'not_started' && !formOpen && !overLimit && (
        <div className="space-y-2">
          <p className="text-sm text-muted">
            Optional. The AI reads the changed code and flags bugs, gaps and edge cases. Click a finding to
            jump to the exact lines in the diff.
          </p>
          <button type="button" onClick={() => setFormOpen(true)} className={PRIMARY_BUTTON}>
            Review this PR
          </button>
        </div>
      )}

      {failed && (
        <div role="alert" className="bg-st-attention-bg border border-red-400/30 rounded-lg p-3 text-sm text-st-attention-fg">
          {findingsErrorMessage(ticket.findings_error)}
        </div>
      )}
      {status === 'partial' && (
        <p className="text-sm text-muted">
          The review finished with problems, so some files may be missing. {findingsErrorMessage(ticket.findings_error)}
        </p>
      )}
      {hasFindingsResults(ticket) && !active && isOutdated(ticket.findings_head_sha, ticket.head_sha) && (
        <OutdatedNotice what="review" />
      )}
      {error && <p className="text-sm text-st-attention-fg">{error}</p>}

      {showForm && !overLimit && form}
      {confirmation}

      {active && (
        <div className="space-y-2">
          <p role="status" className="text-sm text-muted">
            Reviewing the PR… {findings.length} finding(s) so far
          </p>
          <AnalysisTerminal lines={lines} running />
        </div>
      )}

      {hasFindingsResults(ticket) && findings.length === 0 && !active && (
        <p className="text-sm text-muted">No problems found.</p>
      )}

      {open.length > 0 && (
        <section aria-label="Findings" className="space-y-2">
          <p className="text-xs font-bold text-body">
            {checked} of {open.length} checked
          </p>
          <ul className="space-y-2">{open.map(renderItem)}</ul>
        </section>
      )}

      {dismissed.length > 0 && (
        <div className="space-y-2">
          <button
            type="button"
            aria-expanded={showDismissed}
            onClick={() => setShowDismissed((v) => !v)}
            className="text-sm underline text-link"
          >
            {showDismissed ? 'Hide' : 'Show'} {dismissed.length} dismissed
          </button>
          {showDismissed && <ul className="space-y-2 opacity-70">{dismissed.map(renderItem)}</ul>}
        </div>
      )}

      {!active && lines.length > 0 && status !== 'not_started' && (
        <div className="space-y-2">
          <button
            type="button"
            aria-expanded={showOutput}
            onClick={() => setShowOutput((v) => !v)}
            className="text-sm underline text-link"
          >
            {showOutput ? 'Hide review output' : 'Show review output'}
          </button>
          {showOutput && <AnalysisTerminal lines={lines} running={false} />}
        </div>
      )}
    </div>
  );
}

interface FindingsPanelProps {
  ticketId: string;
  files: ChangedFile[];
  findings: Finding[];
  onChanged: () => Promise<unknown>;
  onSelectFinding: (finding: Finding, file: ChangedFile | undefined) => void;
}

// Sidebar list shown beside the diffs when you arrive from the Review tab.
export function FindingsPanel({ ticketId, files, findings, onChanged, onSelectFinding }: FindingsPanelProps) {
  const open = findings.filter((f) => !f.dismissed);
  if (open.length === 0) return null;
  const done = open.filter((f) => f.done).length;

  const toggle = async (finding: Finding, value: boolean) => {
    await apiClient.updateFinding(ticketId, finding.id, { done: value });
    await onChanged();
  };

  return (
    <section aria-label="Review findings" className="rounded-md border border-line bg-surface p-3 space-y-2">
      <div className="flex items-center justify-between gap-2">
        <h4 className="text-xs font-bold uppercase tracking-wider text-ink">Review findings</h4>
        <span className="text-xs font-bold text-body">
          {done} of {open.length} done
        </span>
      </div>
      <ol className="space-y-2">
        {open.map((finding) => {
          const file = files.find((f) => f.id === finding.file_id || f.file_path === finding.file_path);
          return (
            <li key={finding.id} className="flex items-start gap-2">
              <input
                type="checkbox"
                aria-label={`Mark "${finding.title}" done in sidebar`}
                checked={finding.done}
                onChange={(e) => void toggle(finding, e.target.checked)}
                className="mt-1"
              />
              <button
                type="button"
                onClick={() => onSelectFinding(finding, file)}
                className="flex-1 text-left rounded hover:bg-white/5 px-1"
              >
                <span className="flex items-center gap-1">
                  <SeverityBadge severity={finding.severity} />
                  <span className={`text-sm font-semibold text-ink ${finding.done ? 'line-through text-subtle' : ''}`}>
                    {finding.title}
                  </span>
                </span>
                <span className="block text-xs font-mono text-body" title={finding.file_path}>
                  {finding.file_path.split('/').pop()}
                </span>
              </button>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
