import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { SWRConfig } from 'swr';
import { ReviewTicketDetail } from '../features/review-ticket/ReviewTicketDetail';
import { apiClient } from '../services/api';
import { makeDetail, makeFile } from './fixtures';

vi.mock('../services/api', () => ({
  apiClient: {
    getReviewTicket: vi.fn(),
    getTicketFiles: vi.fn(),
    getFileDiff: vi.fn(),
    refreshTicket: vi.fn(),
  },
}));

const api = vi.mocked(apiClient);

function renderDetail() {
  return render(
    <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0 }}>
      <ReviewTicketDetail ticketId="t1" />
    </SWRConfig>
  );
}

describe('ReviewTicketDetail', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    api.getTicketFiles.mockResolvedValue([]);
  });

  it('shows metadata, commits and files, and loads each file diff inline', async () => {
    api.getReviewTicket.mockResolvedValue(
      makeDetail({
        description: 'Does things',
        additions: 7,
        deletions: 2,
        files_count: 1,
        commits: [{ id: 'c1', sha: 'abcdef123456', message: 'First commit', author: 'john' }],
      })
    );
    api.getTicketFiles.mockResolvedValue([makeFile({ file_path: 'src/app.py' })]);
    api.getFileDiff.mockResolvedValue({
      file_id: 'f1',
      file_path: 'src/app.py',
      diff: '+x',
      diff_truncated: false,
    });
    renderDetail();

    await screen.findByText('Add feature');
    expect(screen.getByText('Does things')).toBeDefined();
    expect(screen.getByText('+7')).toBeDefined();
    fireEvent.click(screen.getByRole('tab', { name: /Commits/ }));
    expect(screen.getByText('First commit')).toBeDefined();
    expect(screen.getByText('abcdef1')).toBeDefined();

    fireEvent.click(screen.getByRole('tab', { name: /Files changed/ }));
    await waitFor(() => expect(api.getFileDiff).toHaveBeenCalledWith('t1', 'f1'));
  });

  it('shows the failure message and retries via refresh', async () => {
    api.getReviewTicket.mockResolvedValue(
      makeDetail({ ingestion_status: 'failed', ingestion_error: 'not_found', title: '' })
    );
    api.refreshTicket.mockResolvedValue(makeDetail());
    renderDetail();

    await screen.findByText(/Pull request not found/);
    fireEvent.click(screen.getByText('Retry'));

    await waitFor(() => expect(api.refreshTicket).toHaveBeenCalledWith('t1'));
  });

  it('shows a placeholder title while ingesting', async () => {
    api.getReviewTicket.mockResolvedValue(
      makeDetail({ ingestion_status: 'running', title: '' })
    );
    renderDetail();

    await screen.findByText('Fetching PR…');
  });
});
