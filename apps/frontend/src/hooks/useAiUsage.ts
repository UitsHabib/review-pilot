import useSWR from 'swr';
import { apiClient } from '../services/api';
import { AIUsage } from '../types/api';

const POLL_INTERVAL_MS = 3000;

// Usage is written as each AI call finishes, so it is polled while a run is active and
// refetched when a run's status changes (the final calls land just before it flips).
export function useAiUsage(ticketId: string, enabled: boolean, active: boolean, runKey: string) {
  const { data } = useSWR<AIUsage>(
    enabled ? [`/review-tickets/${ticketId}/usage`, runKey] : null,
    () => apiClient.getAiUsage(ticketId),
    {
      revalidateOnFocus: false,
      refreshInterval: active ? POLL_INTERVAL_MS : 0,
    }
  );
  return data;
}
