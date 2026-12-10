import { useState } from 'react';
import { useReviewTickets } from '../../hooks/useReviewTickets';
import { useReview } from '../../context/ReviewContext';
import { apiClient } from '../../services/api';
import { ReviewTicketDetail } from './ReviewTicketDetail';

export function ReviewTicketList() {
  const { tickets, isLoading, error, mutate } = useReviewTickets();
  const { state, dispatch } = useReview();
  const [prUrl, setPrUrl] = useState('');
  const [creating, setCreating] = useState(false);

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
          className="mb-4 px-4 py-2 text-sm font-medium text-slate-700 hover:text-slate-900"
        >
          ← Back to list
        </button>
        <ReviewTicketDetail ticket={state.selectedTicket} />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <form onSubmit={handleCreateTicket} className="bg-white p-6 rounded-lg shadow">
        <label className="block text-sm font-medium text-slate-900 mb-2">
          GitHub PR URL
        </label>
        <div className="flex gap-2">
          <input
            type="url"
            value={prUrl}
            onChange={(e) => setPrUrl(e.target.value)}
            placeholder="https://github.com/owner/repo/pull/123"
            className="flex-1 px-4 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-slate-500"
            disabled={creating}
          />
          <button
            type="submit"
            disabled={creating || !prUrl.trim()}
            className="px-6 py-2 bg-slate-900 text-white rounded-lg hover:bg-slate-800 disabled:bg-slate-400"
          >
            {creating ? 'Creating...' : 'Create Ticket'}
          </button>
        </div>
      </form>

      {error && (
        <div className="bg-red-50 border border-red-200 rounded-lg p-4 text-red-700">
          {error}
        </div>
      )}

      {isLoading && (
        <div className="text-center py-8 text-slate-600">Loading tickets...</div>
      )}

      {!isLoading && tickets.length === 0 && (
        <div className="text-center py-8 text-slate-600">
          No review tickets yet. Create one to get started!
        </div>
      )}

      <div className="grid gap-4">
        {tickets.map((ticket) => (
          <div
            key={ticket.id}
            onClick={() => dispatch({ type: 'SELECT_TICKET', payload: ticket })}
            className="bg-white p-6 rounded-lg shadow hover:shadow-lg cursor-pointer transition"
          >
            <div className="flex justify-between items-start mb-2">
              <div>
                <h3 className="text-lg font-semibold text-slate-900">
                  {ticket.title || 'Untitled'}
                </h3>
                <p className="text-sm text-slate-600">{ticket.pr_url}</p>
              </div>
              <div className="flex gap-2">
                <span
                  className={`px-3 py-1 rounded-full text-sm font-medium ${
                    ticket.status === 'completed'
                      ? 'bg-green-100 text-green-800'
                      : ticket.status === 'reviewing'
                      ? 'bg-blue-100 text-blue-800'
                      : 'bg-yellow-100 text-yellow-800'
                  }`}
                >
                  {ticket.status}
                </span>
                <span
                  className={`px-3 py-1 rounded-full text-sm font-medium ${
                    ticket.priority === 'urgent'
                      ? 'bg-red-100 text-red-800'
                      : ticket.priority === 'high'
                      ? 'bg-orange-100 text-orange-800'
                      : 'bg-slate-100 text-slate-800'
                  }`}
                >
                  {ticket.priority}
                </span>
              </div>
            </div>
            <p className="text-sm text-slate-600">
              By {ticket.author} • {new Date(ticket.created_at).toLocaleDateString()}
            </p>
          </div>
        ))}
      </div>
    </div>
  );
}
