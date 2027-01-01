import { useMemo, useState } from 'react';
import { useReviewTickets } from '../../hooks/useReviewTickets';
import { useReview } from '../../context/ReviewContext';
import { apiClient } from '../../services/api';
import { ReviewTicket } from '../../types/api';
import { ReviewTicketDetail } from './ReviewTicketDetail';
import { PRIORITIES } from './PrioritySelect';
import { SkeletonCard, TicketCard } from './TicketCard';
import { GROUP_TITLES, TicketGroup, ticketGroup } from './ticketStatus';

const HEADING = 'm-0 text-xs font-semibold uppercase tracking-[0.08em] text-muted';
const FIELD =
  'min-h-11 rounded-control border border-line-strong bg-surface px-2.5 text-sm text-ink sm:h-10 sm:min-h-10';
const GROUP_ORDER: TicketGroup[] = ['attention', 'running', 'open', 'completed'];

export function ReviewTicketList() {
  const { tickets, isLoading, error, mutate } = useReviewTickets();
  const { state, dispatch } = useReview();
  const [prUrl, setPrUrl] = useState('');
  const [creating, setCreating] = useState(false);
  const [query, setQuery] = useState('');
  const [groupFilter, setGroupFilter] = useState('');
  const [priorityFilter, setPriorityFilter] = useState('');
  const [toDelete, setToDelete] = useState<ReviewTicket | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return tickets.filter((t) => {
      if (groupFilter && ticketGroup(t) !== groupFilter) return false;
      if (priorityFilter && t.priority !== priorityFilter) return false;
      if (!q) return true;
      return [t.title, t.repository, t.author, t.pr_url, String(t.github_pr_id)]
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
      <div>
        <button
          onClick={() => dispatch({ type: 'CLEAR_SELECTED_TICKET' })}
          className="mb-4 min-h-9 rounded-control px-2 text-sm font-medium text-brand hover:underline"
        >
          ← Back to list
        </button>
        <ReviewTicketDetail ticketId={state.selectedTicket.id} />
      </div>
    );
  }

  return (
    <div className="flex min-w-0 flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="m-0 text-[28px] font-bold leading-tight tracking-tight text-ink">Review tickets</h1>
          <p className="mt-1.5 text-sm text-muted">
            Paste a pull request, let the AI explain it, then review with confidence.
          </p>
        </div>
        {!isLoading && (
          <span className="text-[13px] text-muted">
            {activeCount} active · {tickets.length - activeCount} completed
          </span>
        )}
      </div>

      <form
        onSubmit={handleCreateTicket}
        aria-label="Create a ticket"
        className="flex min-w-0 flex-col gap-2 rounded-panel border border-line bg-surface p-3 shadow-[0_1px_2px_rgba(0,0,0,0.3)] sm:flex-row sm:items-center sm:p-3.5"
      >
        <input
          type="url"
          aria-label="GitHub PR URL"
          value={prUrl}
          onChange={(e) => setPrUrl(e.target.value)}
          placeholder="Paste a GitHub PR URL, e.g. https://github.com/owner/repo/pull/123"
          className={`${FIELD} min-w-0 flex-1`}
          disabled={creating}
        />
        <button
          type="submit"
          disabled={creating || !prUrl.trim()}
          className="min-h-11 rounded-control bg-brand px-5 text-sm font-semibold text-brand-ink hover:bg-brand-hover disabled:bg-line-strong sm:h-10 sm:min-h-10"
        >
          {creating ? 'Creating...' : 'Create Ticket'}
        </button>
      </form>

      <div className="flex min-w-0 flex-col gap-2.5 sm:flex-row sm:items-center">
        <input
          type="search"
          aria-label="Search tickets"
          placeholder="Search by title, repo, author or PR number"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className={`${FIELD} min-w-0 flex-1`}
        />
        <select
          aria-label="Filter by status"
          value={groupFilter}
          onChange={(e) => setGroupFilter(e.target.value)}
          className={FIELD}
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
          className={FIELD}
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
            className="min-h-9 px-2 text-sm text-brand hover:underline"
          >
            Clear filters
          </button>
        )}
      </div>

      {error && (
        <div role="alert" className="break-words rounded-control border border-red-400/30 bg-st-attention-bg px-3 py-2 text-sm text-st-attention-fg">
          {error}
        </div>
      )}

      {isLoading && (
        <>
          <span className="sr-only">Loading tickets...</span>
          {[0, 1, 2].map((i) => (
            <SkeletonCard key={i} />
          ))}
        </>
      )}

      {!isLoading && tickets.length === 0 && (
        <div className="flex flex-col items-center gap-3 rounded-card border-2 border-dashed border-line-strong p-10 text-center text-sm text-muted">
          No review tickets yet. Paste a PR URL above to get started!
        </div>
      )}

      {!isLoading && tickets.length > 0 && filtered.length === 0 && (
        <div className="rounded-card border-2 border-dashed border-line-strong p-10 text-center text-sm text-muted">
          No tickets match these filters.
        </div>
      )}

      {grouped.map(({ group, items }) => (
        <section key={group} className="flex flex-col gap-3">
          <h2 className={HEADING}>
            {GROUP_TITLES[group]} ({items.length})
          </h2>
          {items.map((ticket) => (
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
          ))}
        </section>
      ))}

      {toDelete && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
          <div role="dialog" aria-label="Delete ticket" className="w-full max-w-md rounded-panel bg-surface p-6 shadow-xl">
            <h2 className="m-0 text-lg font-semibold text-ink">Delete this ticket?</h2>
            <p className="mt-2 text-sm text-body">
              <strong>{toDelete.title || toDelete.pr_url}</strong> and all its analysis, findings and
              draft comments will be permanently deleted. Comments already posted to GitHub stay there.
            </p>
            {deleteError && (
              <p role="alert" className="mt-2 text-sm text-st-attention-fg">
                {deleteError}
              </p>
            )}
            <div className="mt-4 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setToDelete(null)}
                disabled={deleting}
                className="min-h-10 rounded-control px-4 text-sm text-body hover:bg-white/5"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={confirmDelete}
                disabled={deleting}
                className="min-h-10 rounded-control bg-red-600 px-4 text-sm font-semibold text-white hover:bg-red-700 disabled:bg-st-attention-dot/30"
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
