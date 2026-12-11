import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import { SWRConfig } from 'swr';
import { Header } from '../components/Header';
import { ReviewProvider } from '../context/ReviewContext';
import { ReviewTicketList } from '../features/review-ticket/ReviewTicketList';
import { listPollInterval } from '../hooks/useReviewTickets';
import { apiClient } from '../services/api';
import { makeTicket } from './fixtures';

vi.mock('../services/api', () => ({
  apiClient: { listReviewTickets: vi.fn(), createReviewTicket: vi.fn() },
}));

const listReviewTickets = vi.mocked(apiClient.listReviewTickets);

function renderList() {
  return render(
    <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0 }}>
      <ReviewProvider>
        <ReviewTicketList />
      </ReviewProvider>
    </SWRConfig>
  );
}

describe('Header Component', () => {
  it('renders header with title', () => {
    render(<Header />);
    const titleElement = screen.getByText(/ReviewPilot/i);
    expect(titleElement).toBeDefined();
  });

  it('renders header without crashing', () => {
    const { container } = render(<Header />);
    expect(container).toBeDefined();
    expect(container.querySelector('header')).toBeDefined();
  });
});

describe('ReviewTicketList', () => {
  beforeEach(() => {
    listReviewTickets.mockReset();
  });

  it('shows the empty state', async () => {
    listReviewTickets.mockResolvedValue([]);
    renderList();

    await screen.findByText(/No review tickets yet/);
  });

  it('shows the loading state', () => {
    listReviewTickets.mockReturnValue(new Promise(() => {}));
    renderList();

    expect(screen.getByText('Loading tickets...')).toBeDefined();
  });

  it('shows the error state', async () => {
    listReviewTickets.mockRejectedValue(new Error('Server down'));
    renderList();

    await screen.findByText('Server down');
  });

  it('shows each ticket\'s total AI usage in native units', async () => {
    const none = { calls: 0, cost_usd: null, aic: null, premium_requests: null, input_tokens: null, output_tokens: null };
    listReviewTickets.mockResolvedValue([
      makeTicket({
        usage: {
          claude: { ...none, calls: 2, cost_usd: 0.75 },
          copilot: { ...none, calls: 1, aic: 3 },
          incomplete: false,
        },
      }),
    ]);
    renderList();

    const total = await screen.findByTestId('usage-total');
    expect(total.textContent).toBe('AI usage: Claude $0.7500 · Copilot 3.00 AIC');
  });

  it('shows a placeholder title and badge for tickets being ingested', async () => {
    listReviewTickets.mockResolvedValue([
      makeTicket({ title: '', author: '', ingestion_status: 'running' }),
    ]);
    renderList();

    await screen.findByText('Fetching PR…');
    expect(screen.getByTestId('ingestion-badge').textContent).toBe('Importing');
  });

  it('shows repository, author and a readable message for failed ingestion', async () => {
    listReviewTickets.mockResolvedValue([
      makeTicket({ ingestion_status: 'failed', ingestion_error: 'auth' }),
    ]);
    renderList();

    await screen.findByText('Add feature');
    expect(screen.getByText(/owner\/repo/)).toBeDefined();
    expect(screen.getByText(/By john/)).toBeDefined();
    expect(screen.getByText(/authentication failed/i)).toBeDefined();
  });

  it('shows no ingestion badge for completed tickets', async () => {
    listReviewTickets.mockResolvedValue([makeTicket()]);
    renderList();

    await screen.findByText('Add feature');
    expect(screen.queryByTestId('ingestion-badge')).toBeNull();
  });
});

describe('listPollInterval', () => {
  it('polls while any ticket is pending or running', () => {
    expect(listPollInterval([makeTicket({ ingestion_status: 'pending' })])).toBe(3000);
    expect(
      listPollInterval([makeTicket(), makeTicket({ id: 't2', ingestion_status: 'running' })])
    ).toBe(3000);
  });

  it('stops polling when all tickets are settled or there is no data', () => {
    expect(
      listPollInterval([makeTicket(), makeTicket({ id: 't2', ingestion_status: 'failed' })])
    ).toBe(0);
    expect(listPollInterval(undefined)).toBe(0);
  });
});
