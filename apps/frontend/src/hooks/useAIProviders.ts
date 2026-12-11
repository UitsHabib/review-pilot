import useSWR from 'swr';
import { apiClient } from '../services/api';
import { AIProviderConfig } from '../types/api';

export const BUILTIN_PROVIDERS: AIProviderConfig[] = [
  { key: 'claude', name: 'Claude', kind: 'claude', command: 'claude', env: {}, builtin: true, available: true },
  { key: 'copilot', name: 'Copilot', kind: 'copilot', command: 'copilot', env: {}, builtin: true, available: true },
];

export const AI_PROVIDERS_KEY = '/ai-providers';

// Falls back to the built-ins while loading or if the request fails, so selects always have options.
export function useAIProviders() {
  const { data, mutate } = useSWR<AIProviderConfig[]>(AI_PROVIDERS_KEY, () => apiClient.listAiProviders(), {
    revalidateOnFocus: false,
  });
  return { providers: data ?? BUILTIN_PROVIDERS, refresh: mutate };
}
