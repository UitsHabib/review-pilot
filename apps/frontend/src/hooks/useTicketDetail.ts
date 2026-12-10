import useSWR from 'swr';
import { apiClient } from '../services/api';
import { ChangedFile, ReviewTicketDetail } from '../types/api';
import { POLL_INTERVAL_MS, isIngesting } from './useReviewTickets';

export function useTicketDetail(ticketId: string) {
  const ticketKey = `/review-tickets/${ticketId}`;
  const {
    data: ticket,
    error,
    isLoading,
    mutate,
  } = useSWR<ReviewTicketDetail>(ticketKey, () => apiClient.getReviewTicket(ticketId), {
    revalidateOnFocus: false,
    dedupingInterval: 1000,
    refreshInterval: (latest) =>
      latest && isIngesting(latest.ingestion_status) ? POLL_INTERVAL_MS : 0,
  });

  // The ingestion status is part of the key so files reload once ingestion completes.
  const { data: files } = useSWR<ChangedFile[]>(
    ticket ? [`${ticketKey}/files`, ticket.ingestion_status] : null,
    () => apiClient.getTicketFiles(ticketId),
    { revalidateOnFocus: false }
  );

  return { ticket, files: files ?? [], error, isLoading, mutate };
}
