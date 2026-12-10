export interface HealthCheckResponse {
  status: string;
  timestamp: string;
}

export interface ReviewTicket {
  id: string;
  pr_url: string;
  github_pr_id: number;
  repository: string;
  title: string;
  author: string;
  status: 'not-started' | 'understanding' | 'reviewing' | 'waiting' | 'completed';
  priority: 'urgent' | 'high' | 'standard' | 'low';
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface ReviewTicketCreate {
  pr_url: string;
  priority?: 'urgent' | 'high' | 'standard' | 'low';
}

export interface FileReview {
  id: string;
  ticket_id: string;
  file_path: string;
  status: 'not-reviewed' | 'reviewed' | 'needs-attention' | 'skipped';
  risk_score: number;
  importance: 'critical' | 'high' | 'medium' | 'low';
  reviewed_at: string | null;
}

export interface AIConversation {
  id: string;
  ticket_id: string;
  file_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface WorkflowExecution {
  id: string;
  ticket_id: string;
  workflow_id: string;
  run_id: string | null;
  workflow_type: string;
  status: string;
  created_at: string;
  updated_at: string;
}
