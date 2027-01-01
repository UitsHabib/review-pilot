import { useEffect, useRef, useState } from 'react';
import { ReviewTicket } from '../../types/api';
import { ingestionErrorMessage, ingestionLabel } from './ingestion';
import { PrioritySelect } from './PrioritySelect';
import { BADGES, STAGES, StageState, relativeTime, stageStates, ticketGroup } from './ticketStatus';
import { usageSummary } from './usage';

const SEGMENT: Record<StageState, string> = {
  done: 'bg-brand',
  running: 'bg-st-running-dot ring-2 ring-brand-ring animate-soft-pulse',
  failed: 'bg-st-attention-dot ring-2 ring-st-attention-dot/25',
  idle: 'bg-line',
};

function ProgressBar({ states }: { states: StageState[] }) {
  const allDone = states.every((s) => s === 'done');
  return (
    <div className="flex gap-1" aria-hidden>
      {STAGES.map((name, i) => (
        <span
          key={name}
          title={`${i + 1}. ${name}`}
          className={`h-1.5 flex-1 rounded-[3px] ${allDone ? 'bg-ok' : SEGMENT[states[i]]}`}
        />
      ))}
    </div>
  );
}

function Badge({ label, cls, dot, pulse }: { label: string; cls: string; dot: string; pulse?: boolean }) {
  return (
    <span className={`inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ${cls}`}>
      <span aria-hidden className={`h-[7px] w-[7px] rounded-full ${dot} ${pulse ? 'animate-soft-pulse' : ''}`} />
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
        className="flex min-h-8 min-w-8 items-center justify-center rounded-control text-lg leading-none text-muted hover:bg-page hover:text-ink"
      >
        ⋯
      </button>
      {open && (
        <div
          role="menu"
          className="absolute right-0 z-10 mt-1 w-36 rounded-control border border-line bg-surface py-1 shadow-lg"
        >
          <button
            type="button"
            role="menuitem"
            aria-label={`Delete ticket ${label}`}
            onClick={() => {
              setOpen(false);
              onDelete();
            }}
            className="block w-full px-3 py-1.5 text-left text-sm font-medium text-st-attention-fg hover:bg-st-attention-bg"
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
      className={`flex min-w-0 cursor-pointer flex-col gap-3.5 rounded-card border px-[18px] py-4 transition hover:-translate-y-px hover:shadow-[0_10px_28px_rgba(0,0,0,0.35)] ${
        group === 'attention'
          ? 'border-red-400/30 bg-st-attention-bg/60'
          : 'border-line bg-surface shadow-[0_1px_2px_rgba(0,0,0,0.3)]'
      }`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-[3px]">
          <span className="font-mono text-xs font-semibold text-muted">
            {ticket.repository ? `${ticket.repository} #${ticket.github_pr_id}` : ticket.pr_url}
          </span>
          <span className="break-words text-[15px] font-semibold leading-snug text-ink">
            {ticket.title || (ingesting ? 'Fetching PR…' : 'Untitled')}
          </span>
        </div>
        <div className="flex flex-wrap items-center justify-end gap-2">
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
          <ActionsMenu
            label={ticket.title || ticket.pr_url}
            onDelete={onDelete}
          />
        </div>
      </div>

      <ProgressBar states={states} />

      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 text-[13px]">
        <span className="font-medium text-body">{stageLine}</span>
        <span className="inline-flex flex-wrap items-center gap-x-1.5 gap-y-1 text-subtle">
          <span>
            {ticket.author ? `By ${ticket.author} · ` : ''}
            {relativeTime(ticket.created_at)}
          </span>
          {ticket.additions != null && ticket.deletions != null && (
            <span className="font-mono text-xs">
              <span className="text-st-done-fg">+{ticket.additions}</span>{' '}
              <span className="text-st-attention-fg">−{ticket.deletions}</span>
            </span>
          )}
          {hasUsage && ticket.usage && (
            <span
              data-testid="usage-total"
              title="Total AI usage: Claude in USD, Copilot in AIC (never combined)"
              className="rounded-control border border-line px-1.5 text-xs font-medium text-body"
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
    <div className="space-y-3 rounded-card border border-line bg-surface p-4" aria-hidden>
      <div className="h-4 w-2/3 animate-pulse rounded bg-line" />
      <div className="h-1.5 w-full animate-pulse rounded bg-line" />
      <div className="h-3 w-1/3 animate-pulse rounded bg-line" />
    </div>
  );
}
