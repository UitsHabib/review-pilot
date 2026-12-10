import { useState } from 'react';
import { useTicketDetail } from '../../hooks/useTicketDetail';
import { apiClient } from '../../services/api';
import { ChangedFile } from '../../types/api';
import { CommitList } from './CommitList';
import { LazyDiff } from './LazyDiff';
import { FileList } from './FileList';
import { ingestionErrorMessage, ingestionLabel } from './ingestion';

interface ReviewTicketDetailProps {
  ticketId: string;
}

type TabId = 'description' | 'commits' | 'files';

const TABS: { id: TabId; label: string }[] = [
  { id: 'description', label: 'Description' },
  { id: 'commits', label: 'Commits' },
  { id: 'files', label: 'Files changed' },
];

function Count({ value }: { value: number }) {
  return (
    <span className="ml-2 px-1.5 py-0.5 rounded-full bg-slate-200 text-xs text-slate-700">
      {value}
    </span>
  );
}

export function ReviewTicketDetail({ ticketId }: ReviewTicketDetailProps) {
  const [tab, setTab] = useState<TabId>('description');
  const { ticket, files, error, isLoading, mutate } = useTicketDetail(ticketId);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const handleSelect = (file: ChangedFile) => {
    setSelectedId(file.id);
    document
      .getElementById(`file-${file.id}`)
      ?.scrollIntoView?.({ block: 'start' });
  };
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
    return (
      <div className="text-center py-8 text-slate-600">Loading ticket...</div>
    );
  }

  if (!ticket) {
    return (
      <div className="bg-red-50 border border-red-200 rounded-lg p-4 text-red-700">
        {error instanceof Error ? error.message : 'Ticket not found'}
      </div>
    );
  }

  const ingesting =
    ticket.ingestion_status === 'pending' ||
    ticket.ingestion_status === 'running';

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
      {ingesting && (
        <p className="text-sm text-slate-600">{ingestionLabel(ticket)}…</p>
      )}

      <div
        role="tablist"
        aria-label="Ticket sections"
        className="flex gap-1 border-b border-slate-300"
      >
        {TABS.map(({ id, label }) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`tab-${id}`}
            aria-selected={tab === id}
            onClick={() => setTab(id)}
            className={`px-4 py-2 text-sm -mb-px border-b-2 ${
              tab === id
                ? 'border-[#fd8c73] font-semibold text-slate-900'
                : 'border-transparent text-slate-600 hover:text-slate-900 hover:border-slate-300'
            }`}
          >
            {label}
            {id === 'commits' && <Count value={ticket.commits.length} />}
            {id === 'files' && <Count value={ticket.files_count} />}
          </button>
        ))}
      </div>

      {tab === 'description' && (
        <div
          role="tabpanel"
          aria-labelledby="tab-description"
          className="space-y-6"
        >
          <div className="grid grid-cols-2 gap-4">
            <div>
              <h3 className="text-sm font-medium text-slate-700 mb-1">
                Author
              </h3>
              <p className="text-slate-900">{ticket.author || '—'}</p>
            </div>
            <div>
              <h3 className="text-sm font-medium text-slate-700 mb-1">
                Repository
              </h3>
              <p className="text-slate-900">{ticket.repository}</p>
            </div>
            <div>
              <h3 className="text-sm font-medium text-slate-700 mb-1">
                Status
              </h3>
              <p className="text-slate-900 capitalize">{ticket.status}</p>
            </div>
            <div>
              <h3 className="text-sm font-medium text-slate-700 mb-1">
                Priority
              </h3>
              <p className="text-slate-900 capitalize">{ticket.priority}</p>
            </div>
            <div>
              <h3 className="text-sm font-medium text-slate-700 mb-1">
                Created
              </h3>
              <p className="text-slate-900">
                {new Date(ticket.created_at).toLocaleString()}
              </p>
            </div>
            {ticket.additions !== null && ticket.deletions !== null && (
              <div>
                <h3 className="text-sm font-medium text-slate-700 mb-1">
                  Changes
                </h3>
                <p className="font-mono">
                  <span className="text-green-700">+{ticket.additions}</span>{' '}
                  <span className="text-red-700">-{ticket.deletions}</span>
                </p>
              </div>
            )}
            {ticket.completed_at && (
              <div>
                <h3 className="text-sm font-medium text-slate-700 mb-1">
                  Completed
                </h3>
                <p className="text-slate-900">
                  {new Date(ticket.completed_at).toLocaleString()}
                </p>
              </div>
            )}
          </div>

          <div className="border-t pt-4">
            <h3 className="text-lg font-semibold text-slate-900 mb-2">
              Description
            </h3>
            {ticket.description ? (
              <p className="text-sm text-slate-800 whitespace-pre-wrap">
                {ticket.description}
              </p>
            ) : (
              <p className="text-sm text-slate-600">No description provided.</p>
            )}
          </div>
        </div>
      )}

      {tab === 'commits' && (
        <div role="tabpanel" aria-labelledby="tab-commits">
          <CommitList commits={ticket.commits} />
        </div>
      )}

      {tab === 'files' && (
        <div role="tabpanel" aria-labelledby="tab-files">
          <div className="grid gap-4 lg:grid-cols-[320px_minmax(0,1fr)] items-start">
            <aside className="lg:sticky lg:top-4 lg:max-h-[calc(100vh-2rem)] overflow-y-auto">
              <FileList
                files={files}
                selectedId={selectedId}
                onSelect={handleSelect}
              />
            </aside>
            <div className="space-y-4 min-w-0">
              {files.map((file) => (
                <LazyDiff
                  key={file.id}
                  id={`file-${file.id}`}
                  ticketId={ticket.id}
                  file={file}
                />
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
