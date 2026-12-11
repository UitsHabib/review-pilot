import { it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { SWRConfig } from 'swr';
import { ReviewProvider } from '../context/ReviewContext';
import { ReviewTicketList } from '../features/review-ticket/ReviewTicketList';
import { apiClient } from '../services/api';
import { makeTicket } from './fixtures';

vi.mock('../services/api', () => ({
  apiClient: { listReviewTickets: vi.fn(), createReviewTicket: vi.fn() },
}));

it('updates a ticket from "Fetching PR…" to its title without a page refresh', async () => {
  vi.mocked(apiClient.listReviewTickets)
    .mockResolvedValueOnce([makeTicket({ title: '', author: '', ingestion_status: 'running' })])
    .mockResolvedValue([makeTicket({ title: 'Real title', ingestion_status: 'completed' })]);
  render(
    <SWRConfig value={{ provider: () => new Map() }}>
      <ReviewProvider>
        <ReviewTicketList />
      </ReviewProvider>
    </SWRConfig>
  );
  await screen.findByText('Fetching PR…');
  await screen.findByText('Real title', {}, { timeout: 6000 });
}, 10000);
