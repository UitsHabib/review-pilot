import {
  AIProviderConfig,
  AIProviderInput,
  AIProviderTestResult,
  AIUsage,
  AnalysisLogLine,
  AnalysisProvider,
  ChangedFile,
  FileDiff,
  FileSort,
  HealthCheckResponse,
  ReviewTicket,
  ReviewTicketCreate,
  ExpectationInput,
  Finding,
  FindingsRequest,
  ReviewComment,
  ReviewStep,
  ReviewTicketDetail,
  SubmitReviewRequest,
  SubmitReviewResponse,
  TicketPriority,
  UnderstandRequest,
} from '../types/api';

// Dev uses the API server directly; the packaged desktop app is same-origin.
const configuredBase = import.meta.env.VITE_API_BASE?.trim();
const API_BASE = configuredBase || (import.meta.env.DEV ? 'http://localhost:8000' : '');
const REQUEST_TIMEOUT = 30000;

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public detail: unknown = undefined
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

async function toApiError(response: Response): Promise<ApiError> {
  const fallback = `HTTP ${response.status}: ${response.statusText}`;
  let message = fallback;
  let detail: unknown;
  try {
    const body = await response.json();
    detail = body?.detail;
    if (typeof detail === 'string') {
      message = detail;
    } else if (Array.isArray(detail)) {
      const messages = detail.map((d) => d?.msg).filter(Boolean);
      if (messages.length > 0) message = messages.join('; ');
    } else if (detail && typeof detail === 'object' && typeof (detail as { message?: unknown }).message === 'string') {
      message = (detail as { message: string }).message;
    }
  } catch {
    // Non-JSON error body: use the generic message.
  }
  return new ApiError(message, response.status, detail);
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
        throw await toApiError(response);
      }

      if (response.status === 204) return undefined as T;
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

  async getAiUsage(id: string): Promise<AIUsage> {
    return this.request<AIUsage>(`/review-tickets/${id}/usage`);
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

  async understandTicket(id: string, request: UnderstandRequest): Promise<ReviewTicket> {
    return this.request<ReviewTicket>(`/review-tickets/${id}/understand`, {
      method: 'POST',
      body: JSON.stringify(request),
    });
  }

  async saveExpectations(id: string, expectations: ExpectationInput[]): Promise<ReviewTicket> {
    return this.request<ReviewTicket>(`/review-tickets/${id}/expectations`, {
      method: 'PUT',
      body: JSON.stringify({ expectations }),
    });
  }

  async getReviewPath(id: string): Promise<ReviewStep[]> {
    return this.request<ReviewStep[]>(`/review-tickets/${id}/review-path`);
  }

  async updateReviewStep(id: string, stepId: string, done: boolean): Promise<ReviewStep> {
    return this.request<ReviewStep>(`/review-tickets/${id}/review-path/${stepId}`, {
      method: 'PATCH',
      body: JSON.stringify({ done }),
    });
  }

  async runFindings(id: string, request: FindingsRequest): Promise<ReviewTicket> {
    return this.request<ReviewTicket>(`/review-tickets/${id}/findings/run`, {
      method: 'POST',
      body: JSON.stringify(request),
    });
  }

  async getComments(id: string): Promise<ReviewComment[]> {
    return this.request<ReviewComment[]>(`/review-tickets/${id}/comments`);
  }

  async createComment(
    id: string,
    comment: { file_path: string; start_line: number; end_line: number; body: string }
  ): Promise<ReviewComment> {
    return this.request<ReviewComment>(`/review-tickets/${id}/comments`, {
      method: 'POST',
      body: JSON.stringify(comment),
    });
  }

  async updateComment(id: string, commentId: string, body: string): Promise<ReviewComment> {
    return this.request<ReviewComment>(`/review-tickets/${id}/comments/${commentId}`, {
      method: 'PATCH',
      body: JSON.stringify({ body }),
    });
  }

  async updateTicketPriority(id: string, priority: TicketPriority): Promise<ReviewTicket> {
    return this.request<ReviewTicket>(`/review-tickets/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ priority }),
    });
  }

  async deleteReviewTicket(id: string): Promise<void> {
    await this.request<void>(`/review-tickets/${id}`, { method: 'DELETE' });
  }

  async listAiProviders(): Promise<AIProviderConfig[]> {
    return this.request<AIProviderConfig[]>('/ai-providers');
  }

  async createAiProvider(input: AIProviderInput): Promise<AIProviderConfig> {
    return this.request<AIProviderConfig>('/ai-providers', {
      method: 'POST',
      body: JSON.stringify(input),
    });
  }

  async updateAiProvider(key: string, input: AIProviderInput): Promise<AIProviderConfig> {
    return this.request<AIProviderConfig>(`/ai-providers/${key}`, {
      method: 'PUT',
      body: JSON.stringify(input),
    });
  }

  async deleteAiProvider(key: string): Promise<void> {
    await this.request<void>(`/ai-providers/${key}`, { method: 'DELETE' });
  }

  async testAiProvider(key: string): Promise<AIProviderTestResult> {
    return this.request<AIProviderTestResult>(`/ai-providers/${key}/test`, { method: 'POST' });
  }

  async deleteComment(id: string, commentId: string): Promise<void> {
    await this.request<void>(`/review-tickets/${id}/comments/${commentId}`, { method: 'DELETE' });
  }

  async submitReview(id: string, request: SubmitReviewRequest): Promise<SubmitReviewResponse> {
    return this.request<SubmitReviewResponse>(`/review-tickets/${id}/review/submit`, {
      method: 'POST',
      body: JSON.stringify(request),
    });
  }

  async getFindings(id: string): Promise<Finding[]> {
    return this.request<Finding[]>(`/review-tickets/${id}/findings`);
  }

  async updateFinding(
    id: string,
    findingId: string,
    patch: { done?: boolean; dismissed?: boolean }
  ): Promise<Finding> {
    return this.request<Finding>(`/review-tickets/${id}/findings/${findingId}`, {
      method: 'PATCH',
      body: JSON.stringify(patch),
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
