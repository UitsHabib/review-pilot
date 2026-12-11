import useSWR from 'swr';
import { apiClient } from '../services/api';
import { ReviewComment } from '../types/api';

export function useReviewComments(ticketId: string, enabled: boolean) {
  const { data, mutate } = useSWR<ReviewComment[]>(
    enabled ? `/review-tickets/${ticketId}/comments` : null,
    () => apiClient.getComments(ticketId),
    { revalidateOnFocus: false, keepPreviousData: true }
  );
  return { comments: data ?? [], mutate };
}
