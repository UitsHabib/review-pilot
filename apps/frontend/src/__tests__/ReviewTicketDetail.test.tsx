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
    analyzeTicket: vi.fn(),
    getAnalysisLog: vi.fn(),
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

  describe('AI analysis', () => {
    it('shows the summary, areas and progress while analysing', async () => {
      api.getReviewTicket.mockResolvedValue(
        makeDetail({
          analysis_status: 'running',
          analysis_total: 48,
          analysis_done: 12,
          analysis_summary: 'Adds billing.',
          analysis_areas: ['Billing'],
        })
      );
      renderDetail();
      fireEvent.click(await screen.findByRole('tab', { name: /Risk & analysis/ }));
      
      await screen.findByText('Analysing 12 of 48 files…');
      expect(screen.getByText('Adds billing.')).toBeDefined();
      expect(screen.getByText('Billing')).toBeDefined();
    });

    it('offers opt-in analysis and hides sorting until it has run', async () => {
      api.getReviewTicket.mockResolvedValue(makeDetail());
      api.analyzeTicket.mockResolvedValue(makeDetail({ analysis_status: 'pending' }));
      renderDetail();

      await screen.findByText('Add feature');
      expect(screen.queryByLabelText('Sort by')).toBeNull();
      fireEvent.click(await screen.findByRole('tab', { name: /Risk & analysis/ }));
      fireEvent.change(await screen.findByLabelText('AI provider'), {
        target: { value: 'copilot' },
      });
      fireEvent.click(await screen.findByRole('button', { name: 'Run AI analysis' }));
      await waitFor(() => expect(api.analyzeTicket).toHaveBeenCalledWith('t1', false, 'copilot'));
    });

    it('streams the analysis output into a terminal while running', async () => {
      api.getReviewTicket.mockResolvedValue(makeDetail({ analysis_status: 'running' }));
      api.getAnalysisLog.mockResolvedValue([
        { id: 1, message: '$ claude: analysing src/auth.py', created_at: '2024-01-01T00:00:00Z' },
      ]);
      renderDetail();
      fireEvent.click(await screen.findByRole('tab', { name: /Risk & analysis/ }));

      const terminal = await screen.findByRole('log', { name: 'AI analysis output' });
      await waitFor(() => expect(terminal.textContent).toContain('$ claude: analysing src/auth.py'));
    });

    it('shows a loading state for the summary until it arrives', async () => {
      api.getReviewTicket.mockResolvedValue(
        makeDetail({ analysis_status: 'pending', analysis_total: 3 })
      );
      renderDetail();
      fireEvent.click(await screen.findByRole('tab', { name: /Risk & analysis/ }));

      await screen.findByText('Summarising the change…');
    });

    it('shows a failed analysis with a full retry', async () => {
      api.getReviewTicket.mockResolvedValue(
        makeDetail({ analysis_status: 'failed', analysis_error: 'cli_error' })
      );
      api.analyzeTicket.mockResolvedValue(makeDetail());
      renderDetail();

      await screen.findByText(/AI CLI failed/);
      fireEvent.click(screen.getByText('Retry analysis'));
      await waitFor(() => expect(api.analyzeTicket).toHaveBeenCalledWith('t1', false, 'claude'));
    });

    it('retries only failed files after a partial analysis', async () => {
      api.getReviewTicket.mockResolvedValue(
        makeDetail({ analysis_status: 'partial', analysis_error: 'malformed_output' })
      );
      api.analyzeTicket.mockResolvedValue(makeDetail());
      renderDetail();

      await screen.findByText(/finished with problems/);
      fireEvent.click(screen.getByText('Retry failed files'));
      await waitFor(() => expect(api.analyzeTicket).toHaveBeenCalledWith('t1', true, 'claude'));
    });

    it('does not show analysis state while ingestion has not completed', async () => {
      api.getReviewTicket.mockResolvedValue(
        makeDetail({ ingestion_status: 'running', analysis_status: 'pending' })
      );
      renderDetail();

      await screen.findByText('Importing…');
      expect(screen.queryByText(/Analysing/)).toBeNull();
    });

    it('renders badges, a collapsed rationale, and re-fetches when the sort changes', async () => {
      api.getReviewTicket.mockResolvedValue(makeDetail({ files_count: 2, analysis_status: 'completed' }));
      api.getTicketFiles.mockResolvedValue([
        makeFile({
          id: 'f1',
          file_path: 'src/auth.py',
          importance: 'critical',
          risk_score: 0.9,
          analysis_status: 'completed',
          rationale: 'Changes token validation.',
        }),
        makeFile({
          id: 'f2',
          file_path: 'poetry.lock',
          analysis_status: 'skipped',
          importance: 'low',
        }),
      ]);
      api.getFileDiff.mockResolvedValue({
        file_id: 'f1',
        file_path: 'src/auth.py',
        diff: '+x',
        diff_truncated: false,
      });
      renderDetail();

      await screen.findByText('Add feature');
      fireEvent.click(screen.getByRole('tab', { name: /Files changed/ }));

      await waitFor(() =>
        expect(screen.getAllByLabelText('Importance: critical').length).toBeGreaterThan(0)
      );
      expect(screen.getAllByLabelText('Risk: 90%').length).toBeGreaterThan(0);
      expect(screen.getAllByText('Skipped').length).toBeGreaterThan(0);
      expect(screen.queryByText('Changes token validation.')).toBeNull();

      fireEvent.click(screen.getAllByText('Why?')[0]);
      expect(screen.getByText('Changes token validation.')).toBeDefined();

      fireEvent.change(screen.getByLabelText('Sort by'), { target: { value: 'risk' } });
      await waitFor(() => expect(api.getTicketFiles).toHaveBeenCalledWith('t1', 'risk'));
      expect(await screen.findByLabelText('Files sorted by risk')).toBeDefined();
    });
  });
});
