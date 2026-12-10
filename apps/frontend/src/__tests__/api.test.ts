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
});
