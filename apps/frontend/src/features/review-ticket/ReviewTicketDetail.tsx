import { useState } from 'react';
import { useTicketDetail } from '../../hooks/useTicketDetail';
import { apiClient } from '../../services/api';
import { ChangedFile } from '../../types/api';
import { CommitList } from './CommitList';
import { DiffViewer } from './DiffViewer';
import { FileList } from './FileList';
import { ingestionErrorMessage, ingestionLabel } from './ingestion';

interface ReviewTicketDetailProps {
  ticketId: string;
}

export function ReviewTicketDetail({ ticketId }: ReviewTicketDetailProps) {
  const { ticket, files, error, isLoading, mutate } = useTicketDetail(ticketId);
  const [selectedFile, setSelectedFile] = useState<ChangedFile | null>(null);
  const [retryError, setRetryError] = useState<string | null>(null);

  const handleRetry = async () => {
    setRetryError(null);
    try {
      await apiClient.refreshTicket(ticketId);
      await mutate();
    } catch (err) {
      setRetryError(err instanceof Error ? err.message : 'Failed to retry');
    }
  };

  if (isLoading && !ticket) {
    return <div className="text-center py-8 text-slate-600">Loading ticket...</div>;
  }

  if (!ticket) {
    return (
      <div className="bg-red-50 border border-red-200 rounded-lg p-4 text-red-700">
        {error instanceof Error ? error.message : 'Ticket not found'}
      </div>
    );
  }

  const ingesting = ticket.ingestion_status === 'pending' || ticket.ingestion_status === 'running';

  return (
    <div className="bg-white rounded-lg shadow p-6 space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-slate-900 mb-2">
          {ticket.title || (ingesting ? 'Fetching PR…' : 'Untitled')}
        </h2>
        <a
          href={ticket.pr_url}
          target="_blank"
          rel="noopener noreferrer"
          className="text-blue-600 hover:text-blue-800 underline text-sm"
        >
          {ticket.pr_url}
        </a>
      </div>

      {ticket.ingestion_status === 'failed' && (
        <div
          role="alert"
          className="bg-red-50 border border-red-200 rounded-lg p-4 text-red-700 flex items-center justify-between gap-4"
        >
          <span>{ingestionErrorMessage(ticket.ingestion_error)}</span>
          <button
            type="button"
            onClick={handleRetry}
            className="px-4 py-1 bg-red-700 text-white rounded hover:bg-red-800"
          >
            Retry
          </button>
        </div>
      )}
      {retryError && <p className="text-sm text-red-700">{retryError}</p>}
      {ingesting && <p className="text-sm text-slate-600">{ingestionLabel(ticket)}…</p>}

      <div className="grid grid-cols-2 gap-4">
        <div>
          <h3 className="text-sm font-medium text-slate-700 mb-1">Author</h3>
          <p className="text-slate-900">{ticket.author || '—'}</p>
        </div>
        <div>
          <h3 className="text-sm font-medium text-slate-700 mb-1">Repository</h3>
          <p className="text-slate-900">{ticket.repository}</p>
        </div>
        <div>
          <h3 className="text-sm font-medium text-slate-700 mb-1">Status</h3>
          <p className="text-slate-900 capitalize">{ticket.status}</p>
        </div>
        <div>
          <h3 className="text-sm font-medium text-slate-700 mb-1">Priority</h3>
          <p className="text-slate-900 capitalize">{ticket.priority}</p>
        </div>
        <div>
          <h3 className="text-sm font-medium text-slate-700 mb-1">Created</h3>
          <p className="text-slate-900">{new Date(ticket.created_at).toLocaleString()}</p>
        </div>
        {ticket.additions !== null && ticket.deletions !== null && (
          <div>
            <h3 className="text-sm font-medium text-slate-700 mb-1">Changes</h3>
            <p className="font-mono">
              <span className="text-green-700">+{ticket.additions}</span>{' '}
              <span className="text-red-700">-{ticket.deletions}</span>
            </p>
          </div>
        )}
        {ticket.completed_at && (
          <div>
            <h3 className="text-sm font-medium text-slate-700 mb-1">Completed</h3>
            <p className="text-slate-900">{new Date(ticket.completed_at).toLocaleString()}</p>
          </div>
        )}
      </div>

      {ticket.description && (
        <div className="border-t pt-4">
          <h3 className="text-lg font-semibold text-slate-900 mb-2">Description</h3>
          <p className="text-sm text-slate-800 whitespace-pre-wrap">{ticket.description}</p>
        </div>
      )}

      <div className="border-t pt-4">
        <h3 className="text-lg font-semibold text-slate-900 mb-2">
          Commits ({ticket.commits.length})
        </h3>
        <CommitList commits={ticket.commits} />
      </div>

      <div className="border-t pt-4 space-y-4">
        <h3 className="text-lg font-semibold text-slate-900">Files ({ticket.files_count})</h3>
        <FileList files={files} selectedId={selectedFile?.id ?? null} onSelect={setSelectedFile} />
        {selectedFile && <DiffViewer ticketId={ticket.id} file={selectedFile} />}
      </div>
    </div>
  );
}
