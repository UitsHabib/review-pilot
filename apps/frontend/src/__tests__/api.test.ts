import { describe, it, expect, beforeEach, vi } from 'vitest';
import { apiClient } from '../services/api';

const { getHealth, createReviewTicket } = {
  getHealth: () => apiClient.getHealth(),
  createReviewTicket: (url: string) => apiClient.createReviewTicket(url),
};


describe('API Client', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('getHealth returns health status', async () => {
    global.fetch = vi.fn(() =>
      Promise.resolve({
        ok: true,
        json: () => Promise.resolve({
          status: 'healthy',
          timestamp: new Date().toISOString(),
        }),
      } as Response)
    );

    const result = await getHealth();
    expect(result.status).toBe('healthy');
    expect(result.timestamp).toBeDefined();
  });

  it('createReviewTicket returns created ticket', async () => {
    const mockTicketId = 'mock-uuid-1234';
    global.fetch = vi.fn(() =>
      Promise.resolve({
        ok: true,
        json: () => Promise.resolve({
          id: mockTicketId,
          pr_url: 'https://github.com/owner/repo/pull/123',
          status: 'not-started',
          priority: 'standard',
          created_at: new Date().toISOString(),
        }),
      } as Response)
    );

    const result = await createReviewTicket('https://github.com/owner/repo/pull/123');
    expect(result.id).toBe(mockTicketId);
    expect(result.pr_url).toContain('github.com');
  });

  it('handles API errors gracefully', async () => {
    global.fetch = vi.fn(() =>
      Promise.resolve({
        ok: false,
        status: 500,
        json: () => Promise.resolve({
          status: 500,
          message: 'Internal server error',
        }),
      } as Response)
    );

    try {
      await getHealth();
      expect.fail('Should throw error');
    } catch (error) {
      expect(error).toBeDefined();
    }
  });

  it('parses the error detail from 422/409 responses', async () => {
    global.fetch = vi.fn(() =>
      Promise.resolve({
        ok: false,
        status: 409,
        statusText: 'Conflict',
        json: () => Promise.resolve({ detail: 'Ingestion is already running' }),
      } as Response)
    );

    await expect(apiClient.refreshTicket('t1')).rejects.toThrow('Ingestion is already running');
  });

  it('falls back to the status text when the error body is not JSON', async () => {
    global.fetch = vi.fn(() =>
      Promise.resolve({
        ok: false,
        status: 502,
        statusText: 'Bad Gateway',
        json: () => Promise.reject(new Error('not json')),
      } as Response)
    );

    await expect(apiClient.getHealth()).rejects.toThrow('HTTP 502: Bad Gateway');
  });

  it('calls the files, diff and refresh endpoints', async () => {
    const fetchMock = vi.fn(() =>
      Promise.resolve({ ok: true, json: () => Promise.resolve({}) } as Response)
    );
    global.fetch = fetchMock;

    await apiClient.getTicketFiles('t1');
    await apiClient.getFileDiff('t1', 'f1');
    await apiClient.refreshTicket('t1');
    await apiClient.getTicketFiles('t1', 'risk');
    await apiClient.analyzeTicket('t1', true);

    const calls = fetchMock.mock.calls as unknown as [string, RequestInit][];
    expect(calls[0][0]).toMatch(/\/review-tickets\/t1\/files\?sort=path$/);
    expect(calls[1][0]).toMatch(/\/review-tickets\/t1\/files\/f1\/diff$/);
    expect(calls[2][0]).toMatch(/\/review-tickets\/t1\/refresh$/);
    expect(calls[2][1].method).toBe('POST');
    expect(calls[3][0]).toMatch(/\/review-tickets\/t1\/files\?sort=risk$/);
    expect(calls[4][0]).toMatch(/\/review-tickets\/t1\/analyze$/);
    expect(calls[4][1].body).toBe(JSON.stringify({ failed_only: true, provider: 'claude' }));
  });
});
