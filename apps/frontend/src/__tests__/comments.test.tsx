import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { DiffViewer } from '../features/review-ticket/DiffViewer';
import {
  ReviewCommentsApi,
  ReviewCommentsContext,
  SubmitReviewBar,
} from '../features/review-ticket/comments';
import { apiClient } from '../services/api';
import { ReviewComment } from '../types/api';
import { makeFile } from './fixtures';

vi.mock('../services/api', () => ({
  apiClient: { getFileDiff: vi.fn(), submitReview: vi.fn() },
}));

const DIFF = '@@ -1,2 +1,4 @@\n a\n+b\n+c\n d\n';

function comment(over: Partial<ReviewComment> = {}): ReviewComment {
  return {
    id: 'c1',
    file_path: 'src/app.py',
    start_line: 2,
    end_line: 2,
    body: 'Why this?',
    created_at: '2026-01-01T00:00:00',
    posted_at: null,
    github_url: null,
    ...over,
  };
}

function makeApi(comments: ReviewComment[] = []): ReviewCommentsApi {
  return { comments, add: vi.fn().mockResolvedValue(undefined), edit: vi.fn(), remove: vi.fn() };
}

beforeEach(() => {
  vi.mocked(apiClient.getFileDiff).mockResolvedValue({
    file_id: 'f1',
    file_path: 'src/app.py',
    diff: DIFF,
    diff_truncated: false,
  });
  vi.mocked(apiClient.submitReview).mockReset();
});

describe('diff comments', () => {
  it('drags across line numbers, then saves one comment for the range', async () => {
    const api = makeApi();
    render(
      <ReviewCommentsContext.Provider value={api}>
        <DiffViewer ticketId="t1" file={makeFile()} />
      </ReviewCommentsContext.Provider>
    );

    fireEvent.mouseDown(await screen.findByLabelText('Comment on line 2'));
    fireEvent.mouseEnter(screen.getByLabelText('Comment on line 3').closest('tr')!);
    fireEvent.mouseUp(window);

    fireEvent.change(await screen.findByLabelText('Comment'), { target: { value: 'Needs a guard' } });
    fireEvent.click(screen.getByText('Add review comment'));

    await waitFor(() =>
      expect(api.add).toHaveBeenCalledWith('src/app.py', 2, 3, 'Needs a guard')
    );
  });

  it('shows saved comments under their line and offers no commenting without a provider', async () => {
    const { unmount } = render(
      <ReviewCommentsContext.Provider value={makeApi([comment()])}>
        <DiffViewer ticketId="t1" file={makeFile()} />
      </ReviewCommentsContext.Provider>
    );
    expect(await screen.findByText('Why this?')).toBeDefined();
    expect(screen.getByText('Pending')).toBeDefined();
    unmount();

    render(<DiffViewer ticketId="t1" file={makeFile()} />);
    await waitFor(() => expect(screen.queryByLabelText('Comment on line 2')).toBeNull());
  });
});

describe('submit review', () => {
  it('asks for confirmation before posting to GitHub', async () => {
    vi.mocked(apiClient.submitReview).mockResolvedValue({ review_url: 'https://gh/r/1', posted: 1 });
    const onSubmitted = vi.fn().mockResolvedValue(undefined);
    render(<SubmitReviewBar ticketId="t1" prNumber={346} comments={[comment()]} onSubmitted={onSubmitted} />);

    fireEvent.click(screen.getByText(/^Request changes/));
    expect(screen.getByText(/Are you sure\?/).textContent).toContain('pull request #346');
    expect(apiClient.submitReview).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText('Review summary'), { target: { value: 'Please fix' } });
    fireEvent.click(screen.getByText('Yes, request changes on GitHub'));

    await waitFor(() =>
      expect(apiClient.submitReview).toHaveBeenCalledWith('t1', {
        event: 'REQUEST_CHANGES',
        summary: 'Please fix',
        confirmed: true,
      })
    );
    await screen.findByText(/Review posted/);
    expect(onSubmitted).toHaveBeenCalled();
  });

  it('keeps the dialog open and shows GitHub errors', async () => {
    vi.mocked(apiClient.submitReview).mockRejectedValue(new Error('Cannot request changes on your own PR'));
    render(<SubmitReviewBar ticketId="t1" prNumber={1} comments={[comment()]} onSubmitted={vi.fn()} />);

    fireEvent.click(screen.getByText(/^Request changes/));
    fireEvent.click(screen.getByText('Yes, request changes on GitHub'));

    expect((await screen.findByRole('alert')).textContent).toContain('own PR');
    expect(screen.getByRole('dialog')).toBeDefined();
  });
});

describe('markdown editor', () => {
  it('formats with the toolbar and previews the rendered markdown', async () => {
    render(
      <ReviewCommentsContext.Provider value={makeApi()}>
        <DiffViewer ticketId="t1" file={makeFile()} />
      </ReviewCommentsContext.Provider>
    );
    fireEvent.mouseDown(await screen.findByLabelText('Comment on line 2'));
    fireEvent.mouseUp(window);

    const box = (await screen.findByLabelText('Comment')) as HTMLTextAreaElement;
    fireEvent.change(box, { target: { value: 'ship it' } });
    box.setSelectionRange(0, 7);
    fireEvent.click(screen.getByLabelText('Bold'));
    expect(box.value).toBe('**ship it**');

    fireEvent.click(screen.getByRole('tab', { name: 'Preview' }));
    const strong = screen.getByLabelText('Preview').querySelector('strong');
    expect(strong?.textContent).toBe('ship it');
    expect(screen.queryByLabelText('Comment')).toBeNull();
  });

  it('does not render raw HTML in saved comments', async () => {
    render(
      <ReviewCommentsContext.Provider value={makeApi([comment({ body: '<img src=x onerror=alert(1)> **ok**' })])}>
        <DiffViewer ticketId="t1" file={makeFile()} />
      </ReviewCommentsContext.Provider>
    );
    const thread = await screen.findByTestId('comment-c1');
    expect(thread.querySelector('img')).toBeNull();
    expect(thread.querySelector('strong')?.textContent).toBe('ok');
  });
});
