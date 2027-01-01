import { createContext, useState } from 'react';
import { apiClient } from '../../services/api';
import { ReviewComment, ReviewEvent } from '../../types/api';
import { Markdown, MarkdownEditor } from './markdown';

export interface ReviewCommentsApi {
  comments: ReviewComment[];
  add: (filePath: string, startLine: number, endLine: number, body: string) => Promise<void>;
  edit: (id: string, body: string) => Promise<void>;
  remove: (id: string) => Promise<void>;
}

// Null outside a ticket page: the diff is then read-only and offers no commenting.
export const ReviewCommentsContext = createContext<ReviewCommentsApi | null>(null);

export function commentLines(c: { start_line: number; end_line: number }): string {
  return c.start_line === c.end_line ? `line ${c.start_line}` : `lines ${c.start_line}–${c.end_line}`;
}

function errorText(err: unknown): string {
  return err instanceof Error ? err.message : 'Something went wrong';
}

const BOX = 'sticky left-0 max-w-3xl my-1 mx-2 rounded-md border border-line-strong bg-surface font-sans whitespace-normal';
const BUTTON = 'px-3 py-1 text-sm rounded border border-line-strong bg-page/60 hover:bg-white/5';
const PRIMARY =
  'min-h-9 rounded-control border border-brand-ring bg-brand px-3 py-1 text-sm font-semibold text-brand-ink hover:bg-brand-hover disabled:opacity-45';

export function CommentComposer({
  label,
  initial = '',
  submitLabel = 'Add review comment',
  onSubmit,
  onCancel,
}: {
  label: string;
  initial?: string;
  submitLabel?: string;
  onSubmit: (body: string) => Promise<void>;
  onCancel: () => void;
}) {
  const [body, setBody] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await onSubmit(body.trim());
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  };

  return (
    <div className={`${BOX} p-3 space-y-2`} data-testid="comment-composer">
      <p className="text-xs text-muted">Commenting on {label}</p>
      <MarkdownEditor value={body} onChange={setBody} />
      {error && <p className="text-xs text-st-attention-fg">{error}</p>}
      <div className="flex justify-end gap-2">
        <button type="button" onClick={onCancel} className={BUTTON}>
          Cancel
        </button>
        <button type="button" disabled={busy || !body.trim()} onClick={() => void submit()} className={PRIMARY}>
          {submitLabel}
        </button>
      </div>
    </div>
  );
}

export function CommentThread({
  comments,
  onEdit,
  onDelete,
}: {
  comments: ReviewComment[];
  onEdit: (id: string, body: string) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
}) {
  const [editing, setEditing] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  return (
    <>
      {comments.map((c) =>
        editing === c.id ? (
          <CommentComposer
            key={c.id}
            label={commentLines(c)}
            initial={c.body}
            submitLabel="Save"
            onSubmit={async (body) => {
              await onEdit(c.id, body);
              setEditing(null);
            }}
            onCancel={() => setEditing(null)}
          />
        ) : (
          <div key={c.id} data-testid={`comment-${c.id}`} className={`${BOX} p-3 space-y-1`}>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              {c.posted_at ? (
                <span className="px-1.5 py-0.5 border rounded font-semibold bg-st-done-bg text-st-done-fg border-st-done-dot/50">
                  Posted
                </span>
              ) : (
                <span className="px-1.5 py-0.5 border rounded font-semibold bg-st-waiting-bg text-st-waiting-fg border-st-waiting-dot/50">
                  Pending
                </span>
              )}
              <span className="text-muted">{commentLines(c)}</span>
              {c.posted_at && c.github_url && (
                <a href={c.github_url} target="_blank" rel="noreferrer" className="underline text-link">
                  View on GitHub
                </a>
              )}
              {!c.posted_at && (
                <span className="ml-auto flex gap-3">
                  <button type="button" onClick={() => setEditing(c.id)} className="underline text-link">
                    Edit
                  </button>
                  <button
                    type="button"
                    onClick={() => onDelete(c.id).catch((err) => setError(errorText(err)))}
                    className="underline text-st-attention-fg"
                  >
                    Delete
                  </button>
                </span>
              )}
            </div>
            <Markdown>{c.body}</Markdown>
            {error && <p className="text-xs text-st-attention-fg">{error}</p>}
          </div>
        )
      )}
    </>
  );
}

const EVENTS: { id: ReviewEvent; label: string; hint: string; button: string }[] = [
  { id: 'REQUEST_CHANGES', label: 'Request changes', hint: 'Submit feedback that must be addressed.', button: 'request changes' },
  { id: 'COMMENT', label: 'Comment', hint: 'Submit general feedback without approval.', button: 'post comments' },
  { id: 'APPROVE', label: 'Approve', hint: 'Submit feedback and approve the PR.', button: 'approve' },
];

export function SubmitReviewBar({
  ticketId,
  prNumber,
  comments,
  onSubmitted,
}: {
  ticketId: string;
  prNumber: number;
  comments: ReviewComment[];
  onSubmitted: () => Promise<unknown>;
}) {
  const [open, setOpen] = useState(false);
  const [event, setEvent] = useState<ReviewEvent>('REQUEST_CHANGES');
  const [summary, setSummary] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<{ url: string | null; posted: number } | null>(null);
  const pending = comments.filter((c) => !c.posted_at).length;
  const chosen = EVENTS.find((e) => e.id === event) ?? EVENTS[0];

  const close = () => {
    setOpen(false);
    setError(null);
  };

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const response = await apiClient.submitReview(ticketId, { event, summary, confirmed: true });
      setResult({ url: response.review_url, posted: response.posted });
      setSummary('');
      setOpen(false);
      await onSubmitted();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-wrap items-center gap-3 rounded-md border border-line bg-surface px-3 py-2">
      <span className="text-sm text-ink">
        {pending} pending comment{pending === 1 ? '' : 's'}
      </span>
      {result && (
        <span className="text-sm text-st-done-fg" role="status">
          Review posted ({result.posted} comment{result.posted === 1 ? '' : 's'}).{' '}
          {result.url && (
            <a href={result.url} target="_blank" rel="noreferrer" className="underline">
              View on GitHub
            </a>
          )}
        </span>
      )}
      <button
        type="button"
        onClick={() => {
          setResult(null);
          setOpen(true);
        }}
        className={`${PRIMARY} ml-auto`}
      >
        Submit review{pending > 0 ? ` (${pending})` : ''}
      </button>

      {open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Submit review"
            className="w-full max-w-lg rounded-lg bg-surface p-5 space-y-4 shadow-xl"
          >
            <h3 className="text-lg font-semibold text-ink">Submit your review</h3>
            <MarkdownEditor
              label="Review summary"
              value={summary}
              onChange={setSummary}
              rows={3}
              placeholder="Leave a summary (optional)"
            />
            <fieldset className="space-y-2">
              {EVENTS.map((e) => (
                <label key={e.id} className="flex items-start gap-2 text-sm text-ink">
                  <input
                    type="radio"
                    name="review-event"
                    checked={event === e.id}
                    onChange={() => setEvent(e.id)}
                    className="mt-1"
                  />
                  <span>
                    <span className="font-semibold">{e.label}</span>
                    <span className="block text-xs text-muted">{e.hint}</span>
                  </span>
                </label>
              ))}
            </fieldset>
            <p className="rounded bg-st-waiting-bg border border-st-waiting-dot/50 p-2 text-sm text-ink">
              Are you sure? This posts a “{chosen.label}” review with {pending} comment{pending === 1 ? '' : 's'} on
              pull request #{prNumber} on GitHub. It cannot be undone from here.
            </p>
            {error && (
              <p className="text-sm text-st-attention-fg" role="alert">
                {error}
              </p>
            )}
            <div className="flex justify-end gap-2">
              <button type="button" onClick={close} className={BUTTON}>
                Cancel
              </button>
              <button type="button" disabled={busy} onClick={() => void submit()} className={PRIMARY}>
                {busy ? 'Posting…' : `Yes, ${chosen.button} on GitHub`}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
