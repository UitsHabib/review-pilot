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
  description: string | null;
  additions: number | null;
  deletions: number | null;
  head_sha: string | null;
  ingestion_status: IngestionStatus;
  ingestion_error: string | null;
  analysis_status: AnalysisStatus;
  analysis_error: string | null;
  analysis_summary: string | null;
  analysis_areas: string[] | null;
}

export type IngestionStatus = 'pending' | 'running' | 'completed' | 'failed';

export type AnalysisStatus = 'not_started' | 'pending' | 'running' | 'completed' | 'partial' | 'failed';

export type FileAnalysisStatus = 'pending' | 'completed' | 'failed' | 'skipped';

export type AnalysisProvider = 'claude' | 'copilot';

export interface AnalysisLogLine {
  id: number;
  message: string;
  created_at: string;
}

export type FileSort = 'path' | 'risk' | 'importance';

export interface PRCommit {
  id: string;
  sha: string;
  message: string;
  author: string;
}

export interface ReviewTicketDetail extends ReviewTicket {
  commits: PRCommit[];
  files_count: number;
  analysis_total: number;
  analysis_done: number;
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

export type ChangeType = 'added' | 'modified' | 'removed' | 'renamed';

export interface ChangedFile extends FileReview {
  change_type: ChangeType;
  additions: number;
  deletions: number;
  previous_path: string | null;
  diff_truncated: boolean;
  rationale: string | null;
  analysis_status: FileAnalysisStatus;
  analysis_error: string | null;
}

export interface FileDiff {
  file_id: string;
  file_path: string;
  diff: string | null;
  diff_truncated: boolean;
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
