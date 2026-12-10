import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { DiffViewer } from '../features/review-ticket/DiffViewer';
import { apiClient } from '../services/api';
import { makeFile } from './fixtures';

vi.mock('../services/api', () => ({
  apiClient: { getFileDiff: vi.fn() },
}));

const getFileDiff = vi.mocked(apiClient.getFileDiff);

function diffOf(diff: string | null, truncated = false) {
  return { file_id: 'f1', file_path: 'src/app.py', diff, diff_truncated: truncated };
}

describe('DiffViewer', () => {
  beforeEach(() => {
    getFileDiff.mockReset();
  });

  it('shows loading then the diff with line classes and highlighting', async () => {
    getFileDiff.mockResolvedValue(
      diffOf('@@ -1,2 +1,2 @@\n def keep():\n-    return 1\n+    return "<b>"')
    );
    const { container } = render(<DiffViewer ticketId="t1" file={makeFile()} />);

    expect(screen.getByText('Loading diff...')).toBeDefined();
    await waitFor(() => expect(container.querySelectorAll('.diff-line').length).toBe(4));

    expect(container.querySelectorAll('.diff-hunk').length).toBe(1);
    expect(container.querySelectorAll('.diff-del').length).toBe(1);
    expect(container.querySelectorAll('.diff-add').length).toBe(1);
    expect(container.querySelector('.hljs-keyword')).not.toBeNull();
    // Highlighted output is escaped, so markup in the diff is not injected.
    expect(container.querySelector('b')).toBeNull();
    expect(getFileDiff).toHaveBeenCalledWith('t1', 'f1');
  });

  it('shows an error and retries', async () => {
    getFileDiff.mockRejectedValueOnce(new Error('boom'));
    getFileDiff.mockResolvedValueOnce(diffOf('+x'));
    const { container } = render(<DiffViewer ticketId="t1" file={makeFile()} />);

    await screen.findByText('boom');
    fireEvent.click(screen.getByText('Retry'));

    await waitFor(() => expect(container.querySelectorAll('.diff-add').length).toBe(1));
    expect(getFileDiff).toHaveBeenCalledTimes(2);
  });

  it('shows a message when there is no textual diff', async () => {
    getFileDiff.mockResolvedValue(diffOf(null));
    render(<DiffViewer ticketId="t1" file={makeFile()} />);

    await screen.findByText('No textual diff available');
  });

  it('shows a truncation notice', async () => {
    getFileDiff.mockResolvedValue(diffOf('+x', true));
    render(<DiffViewer ticketId="t1" file={makeFile()} />);

    await screen.findByText(/truncated/i);
  });

  it('falls back to plaintext for unknown extensions', async () => {
    getFileDiff.mockResolvedValue(diffOf('+hello'));
    const { container } = render(
      <DiffViewer ticketId="t1" file={makeFile({ file_path: 'notes.unknownext' })} />
    );

    await waitFor(() => expect(container.querySelectorAll('.diff-add').length).toBe(1));
    expect(container.querySelector('.diff-add')?.textContent).toContain('hello');
  });
});
