import { useEffect, useMemo, useState } from 'react';
import { useReviewTickets } from '../../hooks/useReviewTickets';
import { useReview } from '../../context/ReviewContext';
import { apiClient } from '../../services/api';
import { ReviewTicket } from '../../types/api';
import { ReviewTicketDetail } from './ReviewTicketDetail';
import { PRIORITIES } from './PrioritySelect';
import { SkeletonCard, TicketCard } from './TicketCard';
import { GROUP_TITLES, TicketGroup, ticketGroup } from './ticketStatus';

const HEADING = 'eyebrow m-0';
const FIELD = 'field';
const GROUP_ORDER: TicketGroup[] = ['attention', 'running', 'open', 'completed'];
const PAGE_SIZE = 10;
const INITIAL_PAGES: Record<TicketGroup, number> = {
  attention: 1,
  running: 1,
  open: 1,
  completed: 1,
};
const PAGE_BUTTON =
  'inline-flex min-h-8 items-center justify-center rounded-control border border-line-strong bg-surface/70 px-4 text-xs font-medium text-body transition hover:border-white/10 hover:bg-white/5 hover:text-ink disabled:cursor-not-allowed disabled:opacity-40';

function Paginator({
  group,
  page,
  total,
  onPage,
}: {
  group: TicketGroup;
  page: number;
  total: number;
  onPage: (page: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const current = Math.min(page, pages);
  const start = total === 0 ? 0 : (current - 1) * PAGE_SIZE + 1;
  const end = Math.min(current * PAGE_SIZE, total);
  const label = GROUP_TITLES[group];
  return (
    <div className="flex flex-wrap items-center justify-between gap-4 rounded-card border border-line bg-surface/40 px-4 py-2 text-xs text-muted backdrop-blur-md">
      <span>
        Showing {start}–{end} of {total}
      </span>
      <div className="flex items-center gap-2">
        <button
          type="button"
          aria-label={`Previous page of ${label}`}
          disabled={current <= 1}
          onClick={() => onPage(current - 1)}
          className={PAGE_BUTTON}
        >
          Prev
        </button>
        <span className="px-2 tabular-nums">
          Page {current} of {pages}
        </span>
        <button
          type="button"
          aria-label={`Next page of ${label}`}
          disabled={current >= pages}
          onClick={() => onPage(current + 1)}
          className={PAGE_BUTTON}
        >
          Next
        </button>
      </div>
    </div>
  );
}

export function ReviewTicketList() {
  const { tickets, isLoading, error, mutate } = useReviewTickets();
  const { state, dispatch } = useReview();
  const [prUrl, setPrUrl] = useState('');
  const [creating, setCreating] = useState(false);
  const [query, setQuery] = useState('');
  const [groupFilter, setGroupFilter] = useState('');
  const [priorityFilter, setPriorityFilter] = useState('');
  const [showCompleted, setShowCompleted] = useState(false);
  const [pages, setPages] = useState<Record<TicketGroup, number>>({ ...INITIAL_PAGES });
  const [toDelete, setToDelete] = useState<ReviewTicket | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  useEffect(() => {
    setPages({ ...INITIAL_PAGES });
  }, [query, groupFilter, priorityFilter]);

  useEffect(() => {
    if (groupFilter === 'completed') setShowCompleted(true);
  }, [groupFilter]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return tickets.filter((t) => {
      if (groupFilter && ticketGroup(t) !== groupFilter) return false;
      if (priorityFilter && t.priority !== priorityFilter) return false;
      if (!q) return true;
      return [t.title, t.repository, t.author, t.pr_url, String(t.github_pr_id), t.priority, t.status]
        .join(' ')
        .toLowerCase()
        .includes(q);
    });
  }, [tickets, query, groupFilter, priorityFilter]);

  const grouped = GROUP_ORDER.map((group) => ({
    group,
    items: filtered.filter((t) => ticketGroup(t) === group),
  })).filter((g) => g.items.length > 0);
  const activeCount = tickets.filter((t) => ticketGroup(t) !== 'completed').length;
  const completedCount = tickets.length - activeCount;
  const hasFilters = query.trim() !== '' || groupFilter !== '' || priorityFilter !== '';

  const confirmDelete = async () => {
    if (!toDelete) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      await apiClient.deleteReviewTicket(toDelete.id);
      setToDelete(null);
      await mutate();
    } catch (err) {
      setDeleteError(err instanceof Error ? err.message : 'Failed to delete ticket');
    } finally {
      setDeleting(false);
    }
  };

  const handleCreateTicket = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!prUrl.trim()) return;

    setCreating(true);
    try {
      await apiClient.createReviewTicket(prUrl);
      setPrUrl('');
      mutate();
    } catch (err) {
      dispatch({
        type: 'SET_ERROR',
        payload: err instanceof Error ? err.message : 'Failed to create ticket',
      });
    } finally {
      setCreating(false);
    }
  };

  if (state.selectedTicket) {
    return (
      <div className="flex flex-col gap-6">
        <button
          type="button"
          onClick={() => dispatch({ type: 'CLEAR_SELECTED_TICKET' })}
          className="btn-secondary w-fit px-4"
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
            <path d="M19 12H5m6-6-6 6 6 6" />
          </svg>
          Back to list
        </button>
        <ReviewTicketDetail ticketId={state.selectedTicket.id} />
      </div>
    );
  }

  const renderTicket = (ticket: ReviewTicket) => (
    <TicketCard
      key={ticket.id}
      ticket={ticket}
      onOpen={() => dispatch({ type: 'SELECT_TICKET', payload: ticket })}
      onDelete={() => {
        setDeleteError(null);
        setToDelete(ticket);
      }}
      onPriority={async (priority) => {
        await apiClient.updateTicketPriority(ticket.id, priority);
        await mutate();
      }}
    />
  );

  const renderGroup = (group: TicketGroup, items: ReviewTicket[]) => {
    const pageCount = Math.max(1, Math.ceil(items.length / PAGE_SIZE));
    const page = Math.min(pages[group], pageCount);
    const visible = items.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
    const title = GROUP_TITLES[group];
    const paginator = (
      <Paginator
        group={group}
        page={page}
        total={items.length}
        onPage={(next) => setPages((prev) => ({ ...prev, [group]: next }))}
      />
    );

    if (group === 'completed') {
      return (
        <section key={group} className="flex flex-col gap-4">
          <button
            type="button"
            aria-expanded={showCompleted}
            aria-controls="completed-ticket-list"
            aria-label={showCompleted ? 'Hide completed tickets' : 'Show completed tickets'}
            onClick={() => setShowCompleted((value) => !value)}
            className={`glass-panel flex w-full items-center gap-4 px-4 py-4 text-left transition hover:border-line-strong hover:bg-surface/70 ${
              showCompleted ? 'border-brand/30' : ''
            }`}
          >
            <span
              aria-hidden
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-control border border-line bg-page/60 text-muted"
            >
              <svg
                width="16"
                height="16"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                className={`transition-transform ${showCompleted ? 'rotate-90' : ''}`}
              >
                <path d="m9 18 6-6-6-6" />
              </svg>
            </span>
            <span className="min-w-0 flex-1">
              <h2 className={`${HEADING} text-ink`}>
                {title} ({items.length})
              </h2>
              <span className="mt-1 block text-xs text-muted">
                {showCompleted
                  ? 'Completed pull requests are visible'
                  : 'Completed pull requests are hidden'}
              </span>
            </span>
            <span className="rounded-full border border-line bg-page/60 px-4 py-1 text-xs font-medium text-body">
              {showCompleted ? 'Hide' : 'Show'}
            </span>
          </button>
          {showCompleted && (
            <div id="completed-ticket-list" className="flex flex-col gap-4">
              {visible.map(renderTicket)}
              {paginator}
            </div>
          )}
        </section>
      );
    }

    return (
      <section key={group} className="flex flex-col gap-4">
        <div className="flex items-center gap-4 px-1">
          <h2 className={HEADING}>
            {title} ({items.length})
          </h2>
        </div>
        <div className="flex flex-col gap-4">{visible.map(renderTicket)}</div>
        {paginator}
      </section>
    );
  };

  return (
    <div className="flex min-w-0 flex-col gap-8">
      <header className="flex flex-col gap-6 lg:flex-row lg:items-end lg:justify-between">
        <div className="max-w-2xl">
          <p className="eyebrow mb-2">Review queue</p>
          <h1 className="page-title m-0">Review tickets</h1>
          <p className="mt-2 text-sm leading-6 text-muted">
            Paste a pull request, let the AI explain it, then review with confidence.
          </p>
        </div>
        {!isLoading && (
          <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3">
            <div className="glass-panel flex flex-col gap-2 px-4 py-4">
              <dt className="eyebrow">Active</dt>
              <dd className="m-0 text-2xl font-semibold leading-none tabular-nums text-ink">{activeCount}</dd>
            </div>
            <div className="glass-panel flex flex-col gap-2 px-4 py-4">
              <dt className="eyebrow">Completed</dt>
              <dd className="m-0 text-2xl font-semibold leading-none tabular-nums text-ink">{completedCount}</dd>
            </div>
            <div className="glass-panel col-span-2 flex flex-col gap-2 px-4 py-4 sm:col-span-1">
              <dt className="eyebrow">Total</dt>
              <dd className="m-0 text-2xl font-semibold leading-none tabular-nums text-ink">{tickets.length}</dd>
            </div>
          </dl>
        )}
      </header>

      <form
        onSubmit={handleCreateTicket}
        aria-label="Create a ticket"
        className="glass-surface flex min-w-0 flex-col gap-4 p-4 sm:flex-row sm:items-center"
      >
        <div className="relative min-w-0 flex-1">
          <svg
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden
            className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-subtle"
          >
            <path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71" />
            <path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71" />
          </svg>
          <input
            type="url"
            aria-label="GitHub PR URL"
            value={prUrl}
            onChange={(e) => setPrUrl(e.target.value)}
            placeholder="Paste a GitHub PR URL, e.g. https://github.com/owner/repo/pull/123"
            className="field w-full pl-12 pr-4 font-mono sm:min-h-12"
            disabled={creating}
          />
        </div>
        <button
          type="submit"
          disabled={creating || !prUrl.trim()}
          className="btn-primary min-h-12 px-8 sm:min-h-12"
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" aria-hidden>
            <path d="M12 5v14M5 12h14" />
          </svg>
          {creating ? 'Creating...' : 'Create Ticket'}
        </button>
      </form>

      <div
        role="search"
        aria-label="Search and filter tickets"
        className="glass-panel flex min-w-0 flex-col gap-4 p-4 lg:flex-row lg:items-center"
      >
        <div className="relative min-w-0 flex-1">
          <svg
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden
            className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-subtle"
          >
            <circle cx="11" cy="11" r="7" />
            <path d="m20 20-3.5-3.5" />
          </svg>
          <input
            type="search"
            aria-label="Search tickets"
            placeholder="Search by title, repo, author, PR number, priority or status"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="field w-full pl-12 pr-4"
          />
        </div>
        <div className="flex flex-wrap items-center gap-4">
          <select
            aria-label="Filter by status"
            value={groupFilter}
            onChange={(e) => setGroupFilter(e.target.value)}
            className={`${FIELD} sm:w-48`}
          >
            <option value="">All statuses</option>
            {GROUP_ORDER.map((g) => (
              <option key={g} value={g}>
                {GROUP_TITLES[g]}
              </option>
            ))}
          </select>
          <select
            aria-label="Filter by priority"
            value={priorityFilter}
            onChange={(e) => setPriorityFilter(e.target.value)}
            className={`${FIELD} sm:w-40`}
          >
            <option value="">All priorities</option>
            {PRIORITIES.map((p) => (
              <option key={p.value} value={p.value}>
                {p.label}
              </option>
            ))}
          </select>
          {hasFilters && (
            <button
              type="button"
              onClick={() => {
                setQuery('');
                setGroupFilter('');
                setPriorityFilter('');
              }}
              className="min-h-10 rounded-control px-4 text-sm font-medium text-brand transition hover:bg-brand/10"
            >
              Clear filters
            </button>
          )}
        </div>
      </div>

      {!isLoading && tickets.length > 0 && (
        <p role="status" aria-live="polite" className="m-0 px-1 text-xs text-muted">
          {hasFilters
            ? `${filtered.length} ${filtered.length === 1 ? 'ticket matches' : 'tickets match'} your search`
            : `${tickets.length} ${tickets.length === 1 ? 'ticket' : 'tickets'} total`}
        </p>
      )}

      {error && (
        <div
          role="alert"
          className="break-words rounded-panel border border-red-400/30 bg-st-attention-bg/80 px-4 py-4 text-sm text-st-attention-fg backdrop-blur-md"
        >
          {error}
        </div>
      )}

      {isLoading && (
        <>
          <span className="sr-only">Loading tickets...</span>
          <div className="flex flex-col gap-4">
            {[0, 1, 2].map((i) => (
              <SkeletonCard key={i} />
            ))}
          </div>
        </>
      )}

      {!isLoading && tickets.length === 0 && (
        <div className="glass-panel flex flex-col items-center gap-4 border-dashed px-8 py-16 text-center text-sm text-muted">
          <span className="flex h-12 w-12 items-center justify-center rounded-full border border-line bg-page/50 text-muted">
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
              <path d="M6 3h12a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Z" />
              <path d="M8 8h8M8 12h8M8 16h5" />
            </svg>
          </span>
          No review tickets yet. Paste a PR URL above to get started!
        </div>
      )}

      {!isLoading && tickets.length > 0 && filtered.length === 0 && (
        <div className="glass-panel flex flex-col items-center gap-4 border-dashed px-8 py-16 text-center text-sm text-muted">
          No tickets match these filters.
        </div>
      )}

      <div className="flex flex-col gap-8">
        {grouped.map(({ group, items }) => renderGroup(group, items))}
      </div>

      {toDelete && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-sm">
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Delete ticket"
            className="glass-surface w-full max-w-md p-6"
          >
            <h2 className="section-title m-0">Delete this ticket?</h2>
            <p className="mt-2 text-sm leading-6 text-body">
              <strong className="text-ink">{toDelete.title || toDelete.pr_url}</strong> and all its analysis, findings and
              draft comments will be permanently deleted. Comments already posted to GitHub stay there.
            </p>
            {deleteError && (
              <p role="alert" className="mt-2 text-sm text-st-attention-fg">
                {deleteError}
              </p>
            )}
            <div className="mt-6 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setToDelete(null)}
                disabled={deleting}
                className="btn-secondary"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={confirmDelete}
                disabled={deleting}
                className="inline-flex min-h-10 items-center justify-center rounded-control bg-red-600 px-4 text-sm font-semibold text-white transition hover:bg-red-500 disabled:cursor-not-allowed disabled:opacity-45"
              >
                {deleting ? 'Deleting…' : 'Yes, delete'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
