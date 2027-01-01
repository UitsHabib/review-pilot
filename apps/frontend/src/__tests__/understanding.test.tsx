import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { SWRConfig } from 'swr';
import { ReviewTicketDetail } from '../features/review-ticket/ReviewTicketDetail';
import { ApiError, apiClient } from '../services/api';
import { Brief, ReviewStep } from '../types/api';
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
      understandTicket: vi.fn(),
      saveExpectations: vi.fn(),
      getReviewPath: vi.fn(),
      updateReviewStep: vi.fn(),
    },
  };
});

const api = vi.mocked(apiClient);

function renderDetail() {
  return render(
    <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0 }}>
      <ReviewTicketDetail ticketId="t1" />
    </SWRConfig>
  );
}

const BRIEF: Brief = {
  why: 'Customers cannot reset passwords.',
  expectations: [
    {
      id: 'e1',
      text: 'Reset email is sent',
      status: 'met',
      evidence: [{ file_path: 'src/mail.py', start_line: 10, end_line: 20, note: 'sends' }],
      note: 'Implemented in mailer',
      edited: false,
    },
    { id: 'e2', text: 'Token expires', status: 'missing', evidence: [], note: '', edited: false },
  ],
  gaps: ['No tests for expiry'],
  assumptions: ['Emails are transactional'],
  coverage_note: 'Over the limit; 3 groups covered',
  codebase_used: false,
};

const STEPS: ReviewStep[] = [
  {
    id: 's1', position: 1, title: 'Read mailer', reason: 'Foundation', file_id: 'f2',
    file_path: 'src/mail.py', ranges: [{ start_line: 10, end_line: 20 }], note: '', done: false,
  },
  {
    id: 's2', position: 2, title: 'Read app', reason: 'Caller', file_id: 'f1',
    file_path: 'src/app.py', ranges: [], note: '', done: false,
  },
];

describe('understanding', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    api.getTicketFiles.mockResolvedValue([]);
    api.getAnalysisLog.mockResolvedValue([]);
  });

  async function openForm() {
    api.getReviewTicket.mockResolvedValue(makeDetail({ saved_local_path: '/code/repo' }));
    renderDetail();
    fireEvent.click(await screen.findByRole('tab', { name: 'Understanding' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Understand this PR' }));
    return screen.getByLabelText('Local codebase path') as HTMLInputElement;
  }

  it('opens a prefilled form and submits it', async () => {
    const input = await openForm();
    expect(input.value).toBe('/code/repo');
    api.understandTicket.mockResolvedValue(makeDetail({ understanding_status: 'pending' }));
    fireEvent.change(screen.getByLabelText('Understanding AI provider'), { target: { value: 'copilot' } });
    fireEvent.click(screen.getByRole('button', { name: 'Start' }));
    await waitFor(() =>
      expect(api.understandTicket).toHaveBeenCalledWith('t1', {
        provider: 'copilot',
        local_path: '/code/repo',
        confirmed: false,
        recheck: false,
      })
    );
  });

  it('confirms over-limit runs: proceed re-submits, cancel does not', async () => {
    await openForm();
    const detail = { code: 'over_limit', files: 40, changed_lines: 12000, max_files: 30, max_changed_lines: 10000 };
    api.understandTicket.mockRejectedValue(new ApiError('over', 409, detail));
    fireEvent.click(screen.getByRole('button', { name: 'Start' }));
    const dialog = await screen.findByRole('alertdialog');
    expect(dialog.textContent).toContain('This PR has 40 files / 12000 changed lines');

    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }));
    expect(api.understandTicket).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole('alertdialog')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: 'Start' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Proceed anyway' }));
    await waitFor(() => expect(api.understandTicket).toHaveBeenCalledTimes(3));
    expect(api.understandTicket.mock.calls[2][1]).toMatchObject({ confirmed: true });
  });

  it('shows an invalid path message inline', async () => {
    await openForm();
    api.understandTicket.mockRejectedValue(
      new ApiError('Not a git repo', 400, { code: 'invalid_path', message: 'Not a git repo' })
    );
    fireEvent.click(screen.getByRole('button', { name: 'Start' }));
    expect((await screen.findByRole('alert')).textContent).toBe('Not a git repo');
  });

  it('renders the brief and saves edited expectations', async () => {
    api.getReviewTicket.mockResolvedValue(
      makeDetail({ understanding_status: 'completed', understanding_brief: BRIEF })
    );
    api.saveExpectations.mockResolvedValue(makeDetail());
    renderDetail();
    fireEvent.click(await screen.findByRole('tab', { name: 'Understanding' }));

    await screen.findByText('Customers cannot reset passwords.');
    expect(screen.getByText('Met')).toBeDefined();
    expect(screen.getByText('Not found in diff')).toBeDefined();
    expect(screen.getByLabelText('Summary').textContent).toContain('1 missing');
    // Met items start collapsed, so their evidence is hidden until opened.
    expect(screen.queryByText('src/mail.py:10-20')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: /Reset email is sent/ }));
    expect(screen.getByText('src/mail.py:10-20')).toBeDefined();
    expect(screen.getByText('No tests for expiry')).toBeDefined();
    expect(screen.getByText('Over the limit; 3 groups covered')).toBeDefined();
    expect(screen.getByRole('button', { name: 'Re-run' })).toBeDefined();

    fireEvent.click(screen.getByRole('button', { name: 'Edit' }));
    fireEvent.change(screen.getByLabelText('Expectation 1'), { target: { value: 'Reset email sent fast' } });
    fireEvent.click(screen.getByLabelText('Delete expectation 2'));
    fireEvent.click(screen.getByRole('button', { name: 'Add expectation' }));
    fireEvent.change(screen.getByLabelText('Expectation 2'), { target: { value: 'New one' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));

    await waitFor(() =>
      expect(api.saveExpectations).toHaveBeenCalledWith('t1', [
        { id: 'e1', text: 'Reset email sent fast' },
        { text: 'New one' },
      ])
    );
  });

  it('shows the review path, ticks steps and jumps to the file', async () => {
    api.getReviewTicket.mockResolvedValue(
      makeDetail({ understanding_status: 'completed', understanding_brief: BRIEF, files_count: 2 })
    );
    api.getTicketFiles.mockResolvedValue([
      makeFile({ id: 'f1', file_path: 'src/app.py' }),
      makeFile({ id: 'f2', file_path: 'src/mail.py' }),
    ]);
    api.getFileDiff.mockResolvedValue({ file_id: 'f2', file_path: 'src/mail.py', diff: '+x', diff_truncated: false });
    api.getReviewPath.mockResolvedValue(STEPS);
    api.updateReviewStep.mockResolvedValue({ ...STEPS[0], done: true });
    renderDetail();

    fireEvent.click(await screen.findByRole('tab', { name: /Files changed/ }));
    await screen.findByText('0 of 2 done');

    fireEvent.click(screen.getByLabelText('Mark step 1 done'));
    await waitFor(() => expect(api.updateReviewStep).toHaveBeenCalledWith('t1', 's1', true));
    await screen.findByText('1 of 2 done');

    fireEvent.click(screen.getByText(/2\. Read app/));
    await waitFor(() => {
      const row = within(screen.getByRole('navigation', { name: 'Changed files' }))
        .getByTitle('src/app.py');
      expect(row.className).toContain('bg-link-soft');
    });
  });
});
