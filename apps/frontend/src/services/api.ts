import {
  HealthCheckResponse,
  ReviewTicket,
  ReviewTicketCreate,
} from '../types/api';

const API_BASE = import.meta.env.VITE_API_BASE ?? 'http://localhost:8000';
const REQUEST_TIMEOUT = 30000;

class APIClient {
  private async request<T>(
    endpoint: string,
    options: RequestInit = {}
  ): Promise<T> {
    const url = `${API_BASE}${endpoint}`;
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), REQUEST_TIMEOUT);

    try {
      const response = await fetch(url, {
        ...options,
        signal: controller.signal,
        headers: {
          'Content-Type': 'application/json',
          ...options.headers,
        },
      });

      if (!response.ok) {
        throw new Error(
          `HTTP ${response.status}: ${response.statusText}`
        );
      }

      return await response.json() as T;
    } finally {
      clearTimeout(timeoutId);
    }
  }

  async getHealth(): Promise<HealthCheckResponse> {
    return this.request<HealthCheckResponse>('/health');
  }

  async createReviewTicket(
    prUrl: string,
    priority?: string
  ): Promise<ReviewTicket> {
    const payload: ReviewTicketCreate = { pr_url: prUrl, priority: priority as any };
    return this.request<ReviewTicket>('/review-tickets', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async getReviewTicket(id: string): Promise<ReviewTicket> {
    return this.request<ReviewTicket>(`/review-tickets/${id}`);
  }

  async listReviewTickets(): Promise<ReviewTicket[]> {
    return this.request<ReviewTicket[]>('/review-tickets');
  }
}

export const apiClient = new APIClient();
