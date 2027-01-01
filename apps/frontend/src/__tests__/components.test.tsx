import { describe, it, expect, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { SWRConfig } from 'swr';
import { Header } from '../components/Header';
import { ReviewProvider } from '../context/ReviewContext';
import { ReviewTicketList } from '../features/review-ticket/ReviewTicketList';
import { listPollInterval } from '../hooks/useReviewTickets';
import { apiClient } from '../services/api';
import { makeTicket } from './fixtures';

vi.mock('../services/api', () => ({
  apiClient: {
    listReviewTickets: vi.fn(),
    createReviewTicket: vi.fn(),
    deleteReviewTicket: vi.fn(),
    updateTicketPriority: vi.fn(),
    listAiProviders: vi.fn(),
  },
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

  it('renders the AI providers dialog in a body portal so it is not clipped by the sticky header', async () => {
    vi.mocked(apiClient.listAiProviders).mockResolvedValue([
      { key: 'claude', name: 'Claude', kind: 'claude', command: 'claude', env: {}, builtin: true, available: true },
      { key: 'copilot', name: 'Copilot', kind: 'copilot', command: 'copilot', env: {}, builtin: true, available: true },
    ]);
    const { container } = render(<Header />);
    fireEvent.click(screen.getByRole('button', { name: 'AI providers' }));

    const dialog = await screen.findByRole('dialog', { name: 'AI providers' });
    expect(dialog).toBeDefined();
    expect(container.querySelector('[role="dialog"]')).toBeNull();
    expect(dialog.contains(screen.getByText('Claude'))).toBe(true);
    expect(dialog.contains(screen.getByText('Copilot'))).toBe(true);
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

  it('collapses completed tickets by default and shows them after expanding', async () => {
    listReviewTickets.mockResolvedValue([
      makeTicket({ id: 'active', title: 'Active PR', status: 'understanding' }),
      makeTicket({ id: 'done', title: 'Completed PR', status: 'completed' }),
    ]);
    renderList();

    await screen.findByText('Active PR');
    expect(screen.queryByText('Completed PR')).toBeNull();
    expect(screen.getByText('Completed (1)')).toBeDefined();

    fireEvent.click(screen.getByRole('button', { name: 'Show completed tickets' }));
    expect(await screen.findByText('Completed PR')).toBeDefined();

    fireEvent.click(screen.getByRole('button', { name: 'Hide completed tickets' }));
    expect(screen.queryByText('Completed PR')).toBeNull();
  });

  it('searches across active and completed tickets and reports matches', async () => {
    listReviewTickets.mockResolvedValue([
      makeTicket({ id: 'active', title: 'Billing change', status: 'understanding' }),
      makeTicket({ id: 'done', title: 'Search feature', status: 'completed' }),
    ]);
    renderList();

    await screen.findByText('Billing change');
    fireEvent.change(screen.getByLabelText('Search tickets'), {
      target: { value: 'search' },
    });

    expect(screen.queryByText('Billing change')).toBeNull();
    expect(screen.getByText('1 ticket matches your search')).toBeDefined();
    expect(screen.queryByText('Search feature')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: 'Show completed tickets' }));
    expect(await screen.findByText('Search feature')).toBeDefined();
  });

  it('paginates ticket groups and resets to page 1 when searching', async () => {
    listReviewTickets.mockResolvedValue(
      Array.from({ length: 12 }, (_, i) =>
        makeTicket({ id: `t${i}`, title: `Ticket ${i}`, status: 'understanding' })
      )
    );
    renderList();

    await screen.findByText('Ticket 0');
    expect(screen.queryByText('Ticket 11')).toBeNull();
    expect(screen.getByText('Page 1 of 2')).toBeDefined();
    expect(screen.getByText('Showing 1–10 of 12')).toBeDefined();

    fireEvent.click(screen.getByRole('button', { name: 'Next page of Ready for review' }));
    expect(await screen.findByText('Ticket 11')).toBeDefined();
    expect(screen.queryByText('Ticket 0')).toBeNull();
    expect(screen.getByText('Showing 11–12 of 12')).toBeDefined();

    fireEvent.change(screen.getByLabelText('Search tickets'), {
      target: { value: 'Ticket 1' },
    });
    expect(screen.getByText('Page 1 of 1')).toBeDefined();
    expect(screen.queryByText('Ticket 0')).toBeNull();
    expect(screen.getByText('Ticket 10')).toBeDefined();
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

describe('Deleting tickets', () => {
  it('asks for confirmation and only deletes after confirming', async () => {
    const ticket = makeTicket({ title: 'My PR' });
    listReviewTickets.mockResolvedValue([ticket]);
    vi.mocked(apiClient.deleteReviewTicket).mockResolvedValue(undefined);
    renderList();

    expect(screen.queryByLabelText('Delete ticket My PR')).toBeNull();
    fireEvent.click(await screen.findByLabelText('Actions for My PR'));
    fireEvent.click(screen.getByLabelText('Delete ticket My PR'));
    expect(screen.getByRole('dialog')).toBeDefined();
    expect(apiClient.deleteReviewTicket).not.toHaveBeenCalled();

    fireEvent.click(screen.getByText('Cancel'));
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(apiClient.deleteReviewTicket).not.toHaveBeenCalled();

    fireEvent.click(screen.getByLabelText('Actions for My PR'));
    fireEvent.click(screen.getByLabelText('Delete ticket My PR'));
    listReviewTickets.mockResolvedValue([]);
    fireEvent.click(screen.getByText('Yes, delete'));
    await waitFor(() => expect(apiClient.deleteReviewTicket).toHaveBeenCalledWith(ticket.id));
    await screen.findByText(/No review tickets yet/);
  });
});

describe('Priority', () => {
  it('lets the user pick P0-P4 without opening the ticket', async () => {
    const ticket = makeTicket();
    listReviewTickets.mockResolvedValue([ticket]);
    vi.mocked(apiClient.updateTicketPriority).mockResolvedValue({ ...ticket, priority: 'P0' });
    renderList();

    const select = (await screen.findByLabelText('Priority')) as HTMLSelectElement;
    expect(Array.from(select.options).map((o) => o.value)).toEqual(['P0', 'P1', 'P2', 'P3', 'P4']);

    fireEvent.change(select, { target: { value: 'P0' } });
    await waitFor(() => expect(apiClient.updateTicketPriority).toHaveBeenCalledWith(ticket.id, 'P0'));
  });
});
