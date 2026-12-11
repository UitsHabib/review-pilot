import useSWR from 'swr';
import { apiClient } from '../services/api';
import { Finding } from '../types/api';

const POLL_INTERVAL_MS = 3000;

// Findings land as each AI call finishes, so they are polled while the review runs
// and refetched when its status changes.
export function useFindings(ticketId: string, enabled: boolean, active: boolean, statusKey: string) {
  const { data, mutate } = useSWR<Finding[]>(
    enabled ? [`/review-tickets/${ticketId}/findings`, statusKey] : null,
    () => apiClient.getFindings(ticketId),
    { revalidateOnFocus: false, keepPreviousData: true, refreshInterval: active ? POLL_INTERVAL_MS : 0 }
  );
  return { findings: data ?? [], mutate };
}
