import { useEffect, useRef, useState } from 'react';
import { ReviewTicket } from '../../types/api';
import { ingestionErrorMessage, ingestionLabel } from './ingestion';
import { PrioritySelect } from './PrioritySelect';
import { BADGES, STAGES, StageState, relativeTime, stageStates, ticketGroup } from './ticketStatus';
import { usageSummary } from './usage';

const SEGMENT: Record<StageState, string> = {
  done: 'bg-brand shadow-[0_0_12px_rgba(227,176,75,0.35)]',
  running: 'bg-st-running-dot ring-2 ring-brand-ring animate-soft-pulse',
  failed: 'bg-st-attention-dot ring-2 ring-st-attention-dot/25',
  idle: 'bg-line-strong',
};

function ProgressBar({ states }: { states: StageState[] }) {
  const allDone = states.every((s) => s === 'done');
  return (
    <div className="flex gap-2" aria-hidden>
      {STAGES.map((name, i) => (
        <span
          key={name}
          title={`${i + 1}. ${name}`}
          className={`h-2 flex-1 rounded-full ${allDone ? 'bg-ok' : SEGMENT[states[i]]}`}
        />
      ))}
    </div>
  );
}

function Badge({ label, cls, dot, pulse }: { label: string; cls: string; dot: string; pulse?: boolean }) {
  return (
    <span className={`inline-flex shrink-0 items-center gap-2 whitespace-nowrap rounded-full border border-white/5 px-4 py-1 text-xs font-semibold ${cls}`}>
      <span aria-hidden className={`h-2 w-2 rounded-full ${dot} ${pulse ? 'animate-soft-pulse' : ''}`} />
      {label}
    </span>
  );
}

function ActionsMenu({ label, onDelete }: { label: string; onDelete: () => void }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === 'Escape' : !ref.current?.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', close);
    document.addEventListener('keydown', close);
    return () => {
      document.removeEventListener('mousedown', close);
      document.removeEventListener('keydown', close);
    };
  }, [open]);

  return (
    <div ref={ref} className="relative" onClick={(e) => e.stopPropagation()}>
      <button
        type="button"
        aria-label={`Actions for ${label}`}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className="icon-button text-lg leading-none"
      >
        ⋯
      </button>
      {open && (
        <div
          role="menu"
          className="absolute right-0 z-20 mt-2 w-40 rounded-card border border-line bg-surface/95 p-2 shadow-2xl backdrop-blur-xl"
        >
          <button
            type="button"
            role="menuitem"
            aria-label={`Delete ticket ${label}`}
            onClick={() => {
              setOpen(false);
              onDelete();
            }}
            className="block min-h-10 w-full rounded-control px-4 py-2 text-left text-sm font-medium text-st-attention-fg transition hover:bg-st-attention-bg"
          >
            Delete
          </button>
        </div>
      )}
    </div>
  );
}

export function TicketCard({
  ticket,
  onOpen,
  onDelete,
  onPriority,
}: {
  ticket: ReviewTicket;
  onOpen: () => void;
  onDelete: () => void;
  onPriority: (priority: ReviewTicket['priority']) => Promise<void>;
}) {
  const group = ticketGroup(ticket);
  const states = stageStates(ticket);
  const ingesting = ticket.ingestion_status === 'pending' || ticket.ingestion_status === 'running';
  const currentStage = states.findIndex((s) => s === 'running' || s === 'failed');
  const stageLine =
    group === 'completed'
      ? 'All stages complete'
      : currentStage >= 0
      ? `${STAGES[currentStage]} ${states[currentStage] === 'failed' ? 'failed' : 'in progress'} (${currentStage + 1} of ${STAGES.length})`
      : `${states.filter((s) => s === 'done').length} of ${STAGES.length} stages done`;
  const hasUsage = ticket.usage && (ticket.usage.claude.calls > 0 || ticket.usage.copilot.calls > 0);
  const attention = group === 'attention';

  return (
    <div
      role="button"
      tabIndex={0}
      onClick={onOpen}
      onKeyDown={(e) => {
        if (e.target === e.currentTarget && (e.key === 'Enter' || e.key === ' ')) {
          e.preventDefault();
          onOpen();
        }
      }}
      className={`group relative flex min-w-0 cursor-pointer flex-col gap-4 overflow-hidden rounded-card border p-4 transition duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand/60 sm:p-6 ${
        attention
          ? 'border-red-400/30 bg-gradient-to-br from-st-attention-bg/80 via-surface/70 to-surface/60 shadow-[0_24px_64px_-32px_rgba(229,111,100,0.45)] hover:border-red-400/50'
          : 'glass-surface hover:-translate-y-0.5 hover:border-line-strong hover:shadow-[0_28px_72px_-32px_rgba(0,0,0,0.85)]'
      }`}
    >
      <span
        aria-hidden
        className={`absolute inset-y-6 left-0 w-1 rounded-r-full ${
          attention
            ? 'bg-st-attention-dot'
            : group === 'running'
            ? 'bg-st-running-dot'
            : group === 'completed'
            ? 'bg-st-done-dot'
            : 'bg-brand'
        }`}
      />

      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex min-w-0 flex-1 flex-col gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex min-w-0 items-center gap-2 rounded-full border border-line bg-page/50 px-4 py-1 font-mono text-xs font-medium text-muted">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden className="shrink-0 text-subtle">
                <circle cx="6" cy="6" r="3" />
                <circle cx="6" cy="18" r="3" />
                <circle cx="18" cy="6" r="3" />
                <path d="M6 9v6M18 9a9 9 0 0 1-9 9" />
              </svg>
              <span className="truncate">
                {ticket.repository ? `${ticket.repository} #${ticket.github_pr_id}` : ticket.pr_url}
              </span>
            </span>
          </div>
          <span className="break-words text-lg font-semibold leading-6 tracking-tight text-ink">
            {ticket.title || (ingesting ? 'Fetching PR…' : 'Untitled')}
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-2 sm:justify-end">
          {ticket.ingestion_status !== 'completed' ? (
            <span
              data-testid="ingestion-badge"
              title={ticket.ingestion_status === 'failed' ? ingestionErrorMessage(ticket.ingestion_error) : undefined}
            >
              <Badge {...BADGES[group]} label={ingestionLabel(ticket)} />
            </span>
          ) : (
            <Badge {...BADGES[group]} />
          )}
          <PrioritySelect value={ticket.priority} onChange={onPriority} />
          <ActionsMenu label={ticket.title || ticket.pr_url} onDelete={onDelete} />
        </div>
      </div>

      <div className="flex flex-col gap-2">
        <ProgressBar states={states} />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-4 border-t border-line/70 pt-4 text-xs">
        <span className="text-sm font-medium text-body">{stageLine}</span>
        <span className="inline-flex flex-wrap items-center gap-4 text-muted">
          <span>
            {ticket.author ? `By ${ticket.author} · ` : ''}
            {relativeTime(ticket.created_at)}
          </span>
          {ticket.additions != null && ticket.deletions != null && (
            <span className="inline-flex items-center gap-2 rounded-full border border-line bg-page/50 px-4 py-1 font-mono text-xs">
              <span className="text-st-done-fg">+{ticket.additions}</span>
              <span className="text-st-attention-fg">−{ticket.deletions}</span>
            </span>
          )}
          {hasUsage && ticket.usage && (
            <span
              data-testid="usage-total"
              title="Total AI usage: Claude in USD, Copilot in AIC (never combined)"
              className="rounded-full border border-line bg-page/50 px-4 py-1 text-xs font-medium text-body"
            >
              AI usage: {usageSummary(ticket.usage)}
              {ticket.usage.incomplete && ' (incomplete)'}
            </span>
          )}
        </span>
      </div>

      {ticket.ingestion_status === 'failed' && (
        <p className="m-0 text-sm text-st-attention-fg">{ingestionErrorMessage(ticket.ingestion_error)}</p>
      )}
    </div>
  );
}

export function SkeletonCard() {
  return (
    <div className="glass-panel flex flex-col gap-4 p-4 sm:p-6" aria-hidden>
      <div className="flex items-center justify-between gap-4">
        <div className="flex flex-col gap-2">
          <div className="h-4 w-32 animate-pulse rounded-full bg-line" />
          <div className="h-6 w-64 max-w-full animate-pulse rounded bg-line" />
        </div>
        <div className="h-8 w-24 animate-pulse rounded-full bg-line" />
      </div>
      <div className="h-2 w-full animate-pulse rounded-full bg-line" />
      <div className="h-4 w-48 animate-pulse rounded bg-line" />
    </div>
  );
}
