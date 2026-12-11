import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { SWRConfig } from 'swr';
import { ReviewTicketDetail } from '../features/review-ticket/ReviewTicketDetail';
import { apiClient } from '../services/api';
import { Finding } from '../types/api';
import { makeDetail, makeFile } from './fixtures';

vi.mock('../services/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../services/api')>();
  return {
    ...actual,
    apiClient: {
      getReviewTicket: vi.fn(),
      getTicketFiles: vi.fn(),
      getFileDiff: vi.fn(),
      getAnalysisLog: vi.fn(),
      getAiUsage: vi.fn(),
      runFindings: vi.fn(),
      getFindings: vi.fn(),
      updateFinding: vi.fn(),
    },
  };
});

const api = vi.mocked(apiClient);

const FINDING: Finding = {
  id: 'x1',
  position: 1,
  severity: 'high',
  category: 'bug',
  title: 'Token never expires',
  description: 'The expiry check compares the wrong field.',
  suggestion: 'Compare expires_at.',
  file_id: 'f1',
  file_path: 'src/app.py',
  start_line: 2,
  end_line: 3,
  done: false,
  dismissed: false,
};

const DIFF = '@@ -1,2 +1,3 @@\n a\n+b\n+c\n';

function renderDetail() {
  return render(
    <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0 }}>
      <ReviewTicketDetail ticketId="t1" />
    </SWRConfig>
  );
}

beforeEach(() => {
  vi.resetAllMocks();
  api.getTicketFiles.mockResolvedValue([makeFile({ id: 'f1', file_path: 'src/app.py' })]);
  api.getAnalysisLog.mockResolvedValue([]);
  api.getAiUsage.mockResolvedValue(undefined as never);
  api.getFileDiff.mockResolvedValue({ id: 'f1', file_path: 'src/app.py', diff: DIFF, diff_truncated: false } as never);
});

describe('Review findings tab', () => {
  it('starts a review with the chosen depth', async () => {
    api.getReviewTicket.mockResolvedValue(makeDetail());
    api.runFindings.mockResolvedValue(makeDetail() as never);
    renderDetail();

    fireEvent.click(await screen.findByRole('tab', { name: /Review/ }));
    fireEvent.click(await screen.findByText('Review this PR'));
    fireEvent.change(screen.getByLabelText('Review depth'), { target: { value: 'per_file' } });
    fireEvent.click(screen.getByText('Start'));

    await waitFor(() =>
      expect(api.runFindings).toHaveBeenCalledWith('t1', {
        provider: 'claude',
        local_path: null,
        mode: 'per_file',
        confirmed: false,
      })
    );
  });

  it('lists findings, ticks them and jumps to the lines in the diff', async () => {
    api.getReviewTicket.mockResolvedValue(makeDetail({ findings_status: 'completed' }));
    api.getFindings.mockResolvedValue([FINDING]);
    api.updateFinding.mockResolvedValue({ ...FINDING, done: true });
    renderDetail();

    fireEvent.click(await screen.findByRole('tab', { name: /Review/ }));
    await screen.findByText('Token never expires');
    expect(screen.getByText('1 of 1 checked'.replace('1 of', '0 of'))).toBeDefined();

    fireEvent.click(screen.getByLabelText('Mark "Token never expires" checked'));
    await waitFor(() => expect(api.updateFinding).toHaveBeenCalledWith('t1', 'x1', { done: true }));

    fireEvent.click(screen.getByText('Token never expires'));
    const callout = await screen.findByTestId('callout-x1');
    expect(callout.textContent).toContain('The expiry check compares the wrong field.');
    expect(callout.textContent).toContain('Compare expires_at.');
    expect(screen.getByRole('region', { name: 'Review findings' })).toBeDefined();
    expect(screen.queryByRole('region', { name: 'Review path' })).toBeNull();
    expect(screen.getByRole('tab', { name: /Files changed/ }).getAttribute('aria-selected')).toBe('true');
  });

  it('lets the reviewer remove the highlight from a finding', async () => {
    api.getReviewTicket.mockResolvedValue(makeDetail({ findings_status: 'completed' }));
    api.getFindings.mockResolvedValue([FINDING]);
    renderDetail();

    fireEvent.click(await screen.findByRole('tab', { name: /Review/ }));
    fireEvent.click(await screen.findByText('Token never expires'));
    fireEvent.click(await screen.findByText('Remove highlight'));
    expect(await screen.findByText(/^Highlight lines/)).toBeDefined();
  });

  it('dismisses a finding', async () => {
    api.getReviewTicket.mockResolvedValue(makeDetail({ findings_status: 'completed' }));
    api.getFindings.mockResolvedValue([FINDING]);
    api.updateFinding.mockResolvedValue({ ...FINDING, dismissed: true });
    renderDetail();

    fireEvent.click(await screen.findByRole('tab', { name: /Review/ }));
    fireEvent.click(await screen.findByText('Dismiss'));
    await waitFor(() => expect(api.updateFinding).toHaveBeenCalledWith('t1', 'x1', { dismissed: true }));
  });

  it('says so when no problems were found', async () => {
    api.getReviewTicket.mockResolvedValue(makeDetail({ findings_status: 'completed' }));
    api.getFindings.mockResolvedValue([]);
    renderDetail();

    fireEvent.click(await screen.findByRole('tab', { name: /Review/ }));
    await screen.findByText('No problems found.');
  });
});
