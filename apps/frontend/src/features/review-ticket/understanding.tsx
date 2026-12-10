import { FormEvent, useState } from 'react';
import useSWR from 'swr';
import { ApiError, apiClient } from '../../services/api';
import {
  AnalysisLogLine,
  AnalysisProvider,
  Brief,
  ChangedFile,
  Evidence,
  Expectation,
  ExpectationStatus,
  OverLimitDetail,
  ReviewStep,
  ReviewTicketDetail,
  UnderstandRequest,
} from '../../types/api';
import { AnalysisTerminal } from './analysis';

const ERROR_MESSAGES: Record<string, string> = {
  cli_error: 'The AI CLI failed. Check that it is installed and signed in, or try the other provider.',
  timeout: 'The AI took too long to respond.',
  malformed_output: 'The AI returned output that could not be read.',
  start_failed: 'Could not start the analysis. Is the workflow service running?',
  worktree_failed: 'Could not prepare a checkout of the pull request from your local repository.',
  unknown: 'Understanding the PR failed unexpectedly.',
};

export function understandingErrorMessage(code: string | null): string {
  return (code && ERROR_MESSAGES[code]) || ERROR_MESSAGES.unknown;
}

export function isUnderstandingActive(
  ticket: Pick<ReviewTicketDetail, 'ingestion_status' | 'understanding_status'>
): boolean {
  return (
    ticket.ingestion_status === 'completed' &&
    (ticket.understanding_status === 'pending' || ticket.understanding_status === 'running')
  );
}

export function hasUnderstandingResults(
  ticket: Pick<ReviewTicketDetail, 'understanding_status'>
): boolean {
  return ticket.understanding_status === 'completed' || ticket.understanding_status === 'partial';
}

const STATUS_BADGE: Record<ExpectationStatus, { label: string; style: string }> = {
  met: { label: 'Met', style: 'bg-green-100 text-green-800 border-green-300' },
  partial: { label: 'Partially met', style: 'bg-yellow-100 text-yellow-800 border-yellow-300' },
  missing: { label: 'Not found in diff', style: 'bg-red-100 text-red-800 border-red-300' },
  unchecked: { label: 'Unchecked', style: 'bg-slate-100 text-slate-700 border-slate-300' },
};

const SUBHEADING = 'text-xs font-bold uppercase tracking-wider text-slate-900';
const PRIMARY_BUTTON = 'px-3 py-1 text-sm bg-slate-900 text-white rounded hover:bg-slate-700';
const SECONDARY_BUTTON = 'px-3 py-1 text-sm border border-slate-300 rounded bg-white hover:bg-slate-100';

function evidenceLabel(e: Evidence): string {
  const end = e.end_line !== null && e.end_line !== e.start_line ? `-${e.end_line}` : '';
  return `${e.file_path}:${e.start_line}${end}`;
}

function BulletList({ items, label }: { items: string[]; label: string }) {
  return (
    <ul aria-label={label} className="space-y-1.5">
      {items.map((item, i) => (
        <li key={i} className="flex gap-2 text-sm text-slate-700">
          <span aria-hidden className="text-slate-400 select-none">
            •
          </span>
          <span>{item}</span>
        </li>
      ))}
    </ul>
  );
}

const STATUS_ORDER: Record<ExpectationStatus, number> = { missing: 0, partial: 1, unchecked: 2, met: 3 };

function ExpectationItem({
  expectation,
  onOpenEvidence,
}: {
  expectation: Expectation;
  onOpenEvidence: (e: Evidence) => void;
}) {
  const badge = STATUS_BADGE[expectation.status];
  const [open, setOpen] = useState(expectation.status !== 'met');
  const hasDetail = expectation.evidence.length > 0 || !!expectation.note;
  return (
    <li className="py-2">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="w-full flex items-start gap-2 text-left"
      >
        <span aria-hidden className="text-slate-500 select-none w-3 mt-0.5">
          {open ? '▾' : '▸'}
        </span>
        <span
          className={`px-1.5 py-0.5 rounded-full border text-[11px] font-bold leading-none whitespace-nowrap mt-0.5 ${badge.style}`}
        >
          {badge.label}
        </span>
        <span className="text-sm font-bold text-slate-900">{expectation.text}</span>
        {expectation.edited && <span className="text-xs text-slate-500">(edited)</span>}
      </button>
      {open && hasDetail && (
        <div className="ml-5 mt-2 space-y-2">
          {expectation.note && <p className="text-sm text-slate-700">{expectation.note}</p>}
          {expectation.evidence.length > 0 && (
            <ul aria-label="Evidence" className="flex flex-wrap gap-1.5">
              {expectation.evidence.map((e, i) => (
                <li key={i}>
                  <button
                    type="button"
                    title={e.note || 'Open in diff'}
                    onClick={() => onOpenEvidence(e)}
                    className="px-1.5 py-0.5 rounded bg-slate-100 border border-slate-300 font-mono text-xs text-blue-800 hover:bg-slate-200"
                  >
                    {evidenceLabel(e)}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </li>
  );
}

function StatusBar({ brief }: { brief: Brief }) {
  const count = (st: ExpectationStatus) => brief.expectations.filter((e) => e.status === st).length;
  const parts: { label: string; n: number; style: string }[] = [
    { label: 'met', n: count('met'), style: 'text-green-800' },
    { label: 'partial', n: count('partial'), style: 'text-yellow-800' },
    { label: 'missing', n: count('missing'), style: 'text-red-800' },
    { label: 'unchecked', n: count('unchecked'), style: 'text-slate-600' },
    { label: brief.gaps.length === 1 ? 'gap' : 'gaps', n: brief.gaps.length, style: 'text-slate-800' },
  ].filter((p) => p.n > 0);
  return (
    <p aria-label="Summary" className="text-sm font-bold flex flex-wrap gap-x-2">
      {parts.map((p, i) => (
        <span key={p.label} className={p.style}>
          {p.n} {p.label}
          {i < parts.length - 1 && <span className="text-slate-400 font-normal"> ·</span>}
        </span>
      ))}
    </p>
  );
}

function GapList({ gaps }: { gaps: string[] }) {
  const [ticked, setTicked] = useState<Set<number>>(new Set());
  return (
    <ul aria-label="Gaps" className="space-y-1.5">
      {gaps.map((gap, i) => (
        <li key={i} className="flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            aria-label={`Mark gap ${i + 1} handled`}
            checked={ticked.has(i)}
            onChange={() =>
              setTicked((prev) => {
                const next = new Set(prev);
                if (!next.delete(i)) next.add(i);
                return next;
              })
            }
            className="mt-1"
          />
          <span className={ticked.has(i) ? 'text-slate-500 line-through' : 'text-slate-800'}>{gap}</span>
        </li>
      ))}
    </ul>
  );
}

interface Draft {
  key: number;
  id?: string;
  text: string;
}

function ExpectationEditor({
  expectations,
  busy,
  onSave,
  onCancel,
}: {
  expectations: Expectation[];
  busy: boolean;
  onSave: (items: { id?: string; text: string }[], recheck: boolean) => void;
  onCancel: () => void;
}) {
  const [drafts, setDrafts] = useState<Draft[]>(() =>
    expectations.map((e, i) => ({ key: i, id: e.id, text: e.text }))
  );
  const [nextKey, setNextKey] = useState(expectations.length);

  const items = () =>
    drafts
      .filter((d) => d.text.trim())
      .map((d) => ({ ...(d.id ? { id: d.id } : {}), text: d.text.trim() }));

  return (
    <div className="space-y-2">
      <ul className="space-y-2">
        {drafts.map((d, i) => (
          <li key={d.key} className="flex items-center gap-2">
            <input
              type="text"
              aria-label={`Expectation ${i + 1}`}
              value={d.text}
              onChange={(e) =>
                setDrafts((prev) =>
                  prev.map((p) => (p.key === d.key ? { ...p, text: e.target.value } : p))
                )
              }
              className="flex-1 border border-slate-300 rounded px-2 py-1 text-sm"
            />
            <button
              type="button"
              aria-label={`Delete expectation ${i + 1}`}
              onClick={() => setDrafts((prev) => prev.filter((p) => p.key !== d.key))}
              className={SECONDARY_BUTTON}
            >
              Delete
            </button>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => {
            setDrafts((prev) => [...prev, { key: nextKey, text: '' }]);
            setNextKey((k) => k + 1);
          }}
          className={SECONDARY_BUTTON}
        >
          Add expectation
        </button>
        <button type="button" disabled={busy} onClick={() => onSave(items(), false)} className={PRIMARY_BUTTON}>
          Save
        </button>
        <button type="button" disabled={busy} onClick={() => onSave(items(), true)} className={PRIMARY_BUTTON}>
          Save &amp; re-check
        </button>
        <button type="button" disabled={busy} onClick={onCancel} className={SECONDARY_BUTTON}>
          Cancel
        </button>
      </div>
    </div>
  );
}

function BriefView({
  brief,
  busy,
  ticketId,
  files,
  pathEnabled,
  onSaveExpectations,
  onOpenEvidence,
  onSelectStep,
}: {
  brief: Brief;
  busy: boolean;
  ticketId: string;
  files: ChangedFile[];
  pathEnabled: boolean;
  onSaveExpectations: (items: { id?: string; text: string }[], recheck: boolean) => Promise<boolean>;
  onOpenEvidence: (e: Evidence) => void;
  onSelectStep: (step: ReviewStep, file: ChangedFile | undefined) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [showAssumptions, setShowAssumptions] = useState(false);
  const sorted = [...brief.expectations].sort((a, b) => STATUS_ORDER[a.status] - STATUS_ORDER[b.status]);
  return (
    <div className="space-y-5">
      {(!brief.codebase_used || brief.coverage_note) && (
        <p className="text-xs text-slate-600 bg-slate-50 border border-slate-200 rounded px-2 py-1">
          {brief.coverage_note ?? 'Analysed from the diff only'}
        </p>
      )}
      <section aria-label="Why this PR exists" className="rounded-md border border-slate-200 bg-white p-4 space-y-2">
        <h4 className={SUBHEADING}>Why this PR exists</h4>
        <p className="text-sm text-slate-800">{brief.why}</p>
        <StatusBar brief={brief} />
      </section>

      <ReviewPathPanel
        ticketId={ticketId}
        files={files}
        enabled={pathEnabled}
        onSelectStep={onSelectStep}
        title="Start here"
      />

      <section aria-label="Expected behaviour" className="rounded-md border border-slate-200 bg-white p-4 space-y-2">
        <div className="flex items-center justify-between gap-2">
          <h4 className={SUBHEADING}>Expected behaviour</h4>
          {!editing && (
            <button type="button" onClick={() => setEditing(true)} className={SECONDARY_BUTTON}>
              Edit
            </button>
          )}
        </div>
        {editing ? (
          <ExpectationEditor
            expectations={brief.expectations}
            busy={busy}
            onCancel={() => setEditing(false)}
            onSave={async (items, recheck) => {
              if (await onSaveExpectations(items, recheck)) setEditing(false);
            }}
          />
        ) : sorted.length === 0 ? (
          <p className="text-sm text-slate-600">No expectations were identified.</p>
        ) : (
          <ul className="divide-y divide-slate-200">
            {sorted.map((e) => (
              <ExpectationItem key={e.id} expectation={e} onOpenEvidence={onOpenEvidence} />
            ))}
          </ul>
        )}
      </section>

      {brief.gaps.length > 0 && (
        <section aria-label="Gaps and questions" className="rounded-md border border-slate-200 bg-white p-4 space-y-2">
          <h4 className={SUBHEADING}>Gaps to raise</h4>
          <GapList gaps={brief.gaps} />
        </section>
      )}

      {brief.assumptions.length > 0 && (
        <section aria-label="Assumptions" className="space-y-1">
          <button
            type="button"
            aria-expanded={showAssumptions}
            onClick={() => setShowAssumptions((v) => !v)}
            className="text-sm font-bold text-slate-600 hover:text-slate-900"
          >
            {showAssumptions ? '▾' : '▸'} AI inferences ({brief.assumptions.length})
          </button>
          {showAssumptions && (
            <div className="rounded-md bg-slate-50 border border-slate-200 p-3 space-y-1">
              <p className="text-xs text-slate-500">Not stated in the PR. Discount as needed.</p>
              <BulletList items={brief.assumptions} label="Assumptions list" />
            </div>
          )}
        </section>
      )}
    </div>
  );
}

function errorText(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message : fallback;
}

function isOverLimit(detail: unknown): detail is OverLimitDetail {
  return !!detail && typeof detail === 'object' && (detail as { code?: unknown }).code === 'over_limit';
}

interface UnderstandingSectionProps {
  ticket: ReviewTicketDetail;
  lines: AnalysisLogLine[];
  files: ChangedFile[];
  onChanged: () => Promise<unknown>;
  onOpenEvidence: (e: Evidence) => void;
  onSelectStep: (step: ReviewStep, file: ChangedFile | undefined) => void;
}

export function UnderstandingSection({
  ticket,
  lines,
  files,
  onChanged,
  onOpenEvidence,
  onSelectStep,
}: UnderstandingSectionProps) {
  const [formOpen, setFormOpen] = useState(false);
  const [path, setPath] = useState<string | null>(null);
  const [provider, setProvider] = useState<AnalysisProvider>('claude');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pathError, setPathError] = useState<string | null>(null);
  const [overLimit, setOverLimit] = useState<{
    detail: OverLimitDetail;
    request: UnderstandRequest;
  } | null>(null);
  const [showOutput, setShowOutput] = useState(false);

  const status = ticket.understanding_status;
  const active = isUnderstandingActive(ticket);
  const pathValue = path ?? ticket.saved_local_path ?? '';

  const start = async (request: UnderstandRequest) => {
    setBusy(true);
    setError(null);
    setPathError(null);
    setOverLimit(null);
    try {
      await apiClient.understandTicket(ticket.id, request);
      setFormOpen(false);
      await onChanged();
      return true;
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
      return false;
    } finally {
      setBusy(false);
    }
  };

  const submitForm = (e: FormEvent) => {
    e.preventDefault();
    void start({
      provider,
      local_path: pathValue.trim() || null,
      confirmed: false,
      recheck: false,
    });
  };

  const saveExpectations = async (items: { id?: string; text: string }[], recheck: boolean) => {
    setBusy(true);
    setError(null);
    try {
      await apiClient.saveExpectations(ticket.id, items);
      await onChanged();
    } catch (err) {
      setError(errorText(err, 'Failed to save expectations'));
      setBusy(false);
      return false;
    }
    setBusy(false);
    if (recheck) {
      await start({
        provider,
        local_path: ticket.saved_local_path,
        confirmed: false,
        recheck: true,
      });
    }
    return true;
  };

  const form = (
    <form
      onSubmit={submitForm}
      aria-label="Understand this PR"
      className="rounded-md border border-slate-200 bg-slate-50 p-4 space-y-3"
    >
      <div className="space-y-1">
        <label htmlFor="understand-path" className="block text-sm font-bold text-slate-900">
          Local codebase path
        </label>
        <input
          id="understand-path"
          type="text"
          value={pathValue}
          onChange={(e) => setPath(e.target.value)}
          className="w-full border border-slate-300 rounded px-2 py-1 text-sm font-mono bg-white"
        />
        <p className="text-xs text-slate-500">
          Path to your local clone of this repository. Leave empty to analyse the diff only.
        </p>
        {pathError && (
          <p role="alert" className="text-sm text-red-700">
            {pathError}
          </p>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <select
          aria-label="Understanding AI provider"
          value={provider}
          onChange={(e) => setProvider(e.target.value as AnalysisProvider)}
          className="text-sm border border-slate-300 rounded px-2 py-1 bg-white"
        >
          <option value="claude">Claude</option>
          <option value="copilot">Copilot</option>
        </select>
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
    <div role="alertdialog" aria-label="Over size limit" className="rounded-md border border-slate-300 bg-white p-4 space-y-3">
      <p className="text-sm text-slate-800">
        This PR has {overLimit.detail.files} files / {overLimit.detail.changed_lines} changed lines,
        over the limit of {overLimit.detail.max_files} files / {overLimit.detail.max_changed_lines}{' '}
        lines. Analysis may be shallower and slower.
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

  const showForm = status === 'not_started' ? formOpen : formOpen && !active;
  const showBrief = hasUnderstandingResults(ticket) && ticket.understanding_brief;
  const failed = status === 'failed';

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-4">
        <h3 className="text-lg font-semibold text-slate-900">Understanding</h3>
        {!active && !formOpen && !overLimit && status !== 'not_started' && (
          <div className="flex gap-2">
            {failed && (
              <button type="button" onClick={() => setFormOpen(true)} className={PRIMARY_BUTTON}>
                Retry
              </button>
            )}
            {!failed && (
              <button type="button" onClick={() => setFormOpen(true)} className={SECONDARY_BUTTON}>
                Re-run
              </button>
            )}
          </div>
        )}
      </div>

      {status === 'not_started' && !formOpen && !overLimit && (
        <div className="space-y-2">
          <p className="text-sm text-slate-600">
            Optional. The AI explains why this PR exists, checks the change against the expected
            behaviour, and suggests an order to read the files in.
          </p>
          <button type="button" onClick={() => setFormOpen(true)} className={PRIMARY_BUTTON}>
            Understand this PR
          </button>
        </div>
      )}

      {failed && (
        <div role="alert" className="bg-red-50 border border-red-200 rounded-lg p-3 text-sm text-red-700">
          {understandingErrorMessage(ticket.understanding_error)}
        </div>
      )}
      {status === 'partial' && (
        <p className="text-sm text-slate-600">
          Understanding finished with problems. {understandingErrorMessage(ticket.understanding_error)}
        </p>
      )}
      {error && <p className="text-sm text-red-700">{error}</p>}

      {showForm && !overLimit && form}
      {confirmation}

      {active && (
        <div className="space-y-2">
          <p role="status" className="text-sm text-slate-600">
            Understanding the PR…
          </p>
          <AnalysisTerminal lines={lines} running />
        </div>
      )}

      {showBrief && ticket.understanding_brief && (
        <BriefView
          brief={ticket.understanding_brief}
          busy={busy}
          ticketId={ticket.id}
          files={files}
          pathEnabled={hasUnderstandingResults(ticket)}
          onSaveExpectations={saveExpectations}
          onOpenEvidence={onOpenEvidence}
          onSelectStep={onSelectStep}
        />
      )}

      {!active && lines.length > 0 && status !== 'not_started' && (
        <div className="space-y-2">
          <button
            type="button"
            aria-expanded={showOutput}
            onClick={() => setShowOutput((v) => !v)}
            className="text-sm underline text-blue-700"
          >
            {showOutput ? 'Hide understanding output' : 'Show understanding output'}
          </button>
          {showOutput && <AnalysisTerminal lines={lines} running={false} />}
        </div>
      )}
    </div>
  );
}

function fileName(path: string): string {
  return path.split('/').pop() ?? path;
}

interface ReviewPathPanelProps {
  title?: string;
  ticketId: string;
  files: ChangedFile[];
  enabled: boolean;
  onSelectStep: (step: ReviewStep, file: ChangedFile | undefined) => void;
}

export function ReviewPathPanel({
  title = 'Review path',
  ticketId,
  files,
  enabled,
  onSelectStep,
}: ReviewPathPanelProps) {
  const { data: steps, mutate } = useSWR<ReviewStep[]>(
    enabled ? `/review-tickets/${ticketId}/review-path` : null,
    () => apiClient.getReviewPath(ticketId),
    { revalidateOnFocus: false }
  );
  const [error, setError] = useState<string | null>(null);

  if (!enabled || !steps || steps.length === 0) return null;

  const done = steps.filter((s) => s.done).length;

  const toggle = async (step: ReviewStep, value: boolean) => {
    setError(null);
    try {
      const updated = await apiClient.updateReviewStep(ticketId, step.id, value);
      await mutate((current) => current?.map((s) => (s.id === updated.id ? updated : s)), {
        revalidate: false,
      });
    } catch (err) {
      setError(errorText(err, 'Failed to update step'));
    }
  };

  return (
    <section aria-label={title} className="rounded-md border border-slate-200 bg-white p-3 space-y-2">
      <div className="flex items-center justify-between gap-2">
        <h4 className={SUBHEADING}>{title}</h4>
        <span className="text-xs font-bold text-slate-700">
          {done} of {steps.length} done
        </span>
      </div>
      {error && <p className="text-xs text-red-700">{error}</p>}
      <ol className="space-y-2">
        {[...steps]
          .sort((a, b) => a.position - b.position)
          .map((step, i) => {
            const file = files.find((f) => f.id === step.file_id || f.file_path === step.file_path);
            return (
              <li key={step.id} className="flex items-start gap-2">
                <input
                  type="checkbox"
                  aria-label={`Mark step ${i + 1} done`}
                  checked={step.done}
                  onChange={(e) => void toggle(step, e.target.checked)}
                  className="mt-1"
                />
                <button
                  type="button"
                  onClick={() => onSelectStep(step, file)}
                  className="flex-1 text-left rounded hover:bg-slate-100 px-1"
                >
                  <span className={`block text-sm font-semibold text-slate-900 ${step.done ? 'line-through text-slate-500' : ''}`}>
                    {i + 1}. {step.title}
                  </span>
                  <span className="block text-xs text-slate-600">{step.reason}</span>
                  <span className="block text-xs font-mono text-slate-700" title={step.file_path}>
                    {fileName(step.file_path)}
                  </span>
                </button>
              </li>
            );
          })}
      </ol>
    </section>
  );
}
