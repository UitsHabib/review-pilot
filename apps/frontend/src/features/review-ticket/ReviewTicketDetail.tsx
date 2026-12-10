import { ReviewTicket } from '../../types/api';

interface ReviewTicketDetailProps {
  ticket: ReviewTicket;
}

export function ReviewTicketDetail({ ticket }: ReviewTicketDetailProps) {
  return (
    <div className="bg-white rounded-lg shadow p-6 space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-slate-900 mb-2">{ticket.title}</h2>
        <a
          href={ticket.pr_url}
          target="_blank"
          rel="noopener noreferrer"
          className="text-blue-600 hover:text-blue-800 underline text-sm"
        >
          {ticket.pr_url}
        </a>
      </div>

      <div className="grid grid-cols-2 gap-4">
        <div>
          <h3 className="text-sm font-medium text-slate-700 mb-1">Author</h3>
          <p className="text-slate-900">{ticket.author}</p>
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
          <p className="text-slate-900">
            {new Date(ticket.created_at).toLocaleString()}
          </p>
        </div>
        {ticket.completed_at && (
          <div>
            <h3 className="text-sm font-medium text-slate-700 mb-1">Completed</h3>
            <p className="text-slate-900">
              {new Date(ticket.completed_at).toLocaleString()}
            </p>
          </div>
        )}
      </div>

      <div className="border-t pt-4">
        <h3 className="text-lg font-semibold text-slate-900 mb-4">Workflow Status</h3>
        <div className="bg-slate-50 p-4 rounded text-sm text-slate-600">
          <p>Workflow execution details will appear here once the review begins.</p>
        </div>
      </div>
    </div>
  );
}
