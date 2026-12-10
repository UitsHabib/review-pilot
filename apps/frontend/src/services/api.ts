import {
  AnalysisLogLine,
  AnalysisProvider,
  ChangedFile,
  FileDiff,
  FileSort,
  HealthCheckResponse,
  ReviewTicket,
  ReviewTicketCreate,
  ReviewTicketDetail,
} from '../types/api';

const API_BASE = import.meta.env.VITE_API_BASE ?? 'http://localhost:8000';
const REQUEST_TIMEOUT = 30000;

async function errorMessage(response: Response): Promise<string> {
  const fallback = `HTTP ${response.status}: ${response.statusText}`;
  try {
    const body = await response.json();
    const detail = body?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) {
      const messages = detail.map((d) => d?.msg).filter(Boolean);
      if (messages.length > 0) return messages.join('; ');
    }
  } catch {
    // Non-JSON error body: use the generic message.
  }
  return fallback;
}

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
        throw new Error(await errorMessage(response));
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

  async getReviewTicket(id: string): Promise<ReviewTicketDetail> {
    return this.request<ReviewTicketDetail>(`/review-tickets/${id}`);
  }

  async getTicketFiles(id: string, sort: FileSort = 'path'): Promise<ChangedFile[]> {
    return this.request<ChangedFile[]>(`/review-tickets/${id}/files?sort=${sort}`);
  }

  async getAnalysisLog(id: string, after = 0): Promise<AnalysisLogLine[]> {
    return this.request<AnalysisLogLine[]>(`/review-tickets/${id}/analysis-log?after=${after}`);
  }

  async analyzeTicket(
    id: string,
    failedOnly = false,
    provider: AnalysisProvider = 'claude'
  ): Promise<ReviewTicket> {
    return this.request<ReviewTicket>(`/review-tickets/${id}/analyze`, {
      method: 'POST',
      body: JSON.stringify({ failed_only: failedOnly, provider }),
    });
  }

  async getFileDiff(ticketId: string, fileId: string): Promise<FileDiff> {
    return this.request<FileDiff>(`/review-tickets/${ticketId}/files/${fileId}/diff`);
  }

  async refreshTicket(id: string): Promise<ReviewTicket> {
    return this.request<ReviewTicket>(`/review-tickets/${id}/refresh`, {
      method: 'POST',
    });
  }

  async listReviewTickets(): Promise<ReviewTicket[]> {
    return this.request<ReviewTicket[]>('/review-tickets');
  }
}

export const apiClient = new APIClient();
