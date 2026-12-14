export type TicketPriority = 'P0' | 'P1' | 'P2' | 'P3' | 'P4';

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
  priority: TicketPriority;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  description: string | null;
  additions: number | null;
  deletions: number | null;
  head_sha: string | null;
  analysis_head_sha?: string | null;
  understanding_head_sha?: string | null;
  findings_head_sha?: string | null;
  ingestion_status: IngestionStatus;
  ingestion_error: string | null;
  analysis_status: AnalysisStatus;
  analysis_error: string | null;
  analysis_summary: string | null;
  analysis_areas: string[] | null;
  understanding_status: UnderstandingStatus;
  understanding_error: string | null;
  understanding_brief: Brief | null;
  findings_status: AnalysisStatus;
  findings_error: string | null;
  findings_mode: FindingsMode | null;
  saved_local_path: string | null;
  usage?: AIUsageSummary;
}

export interface AIUsageSummary {
  claude: AIUsageTotals;
  copilot: AIUsageTotals;
  incomplete: boolean;
}

export type UnderstandingStatus = AnalysisStatus;

export type ExpectationStatus = 'met' | 'partial' | 'missing' | 'unchecked';

export interface Evidence {
  file_path: string;
  start_line: number;
  end_line: number | null;
  note: string;
}

export interface Expectation {
  id: string;
  text: string;
  status: ExpectationStatus;
  evidence: Evidence[];
  note: string;
  edited: boolean;
}

export interface Brief {
  why: string;
  expectations: Expectation[];
  gaps: string[];
  assumptions: string[];
  coverage_note: string | null;
  codebase_used: boolean;
}

export interface UnderstandRequest {
  provider: AnalysisProvider;
  local_path: string | null;
  confirmed: boolean;
  recheck: boolean;
}

export interface ExpectationInput {
  id?: string;
  text: string;
}

export interface ReviewStep {
  id: string;
  position: number;
  title: string;
  reason: string;
  file_id: string | null;
  file_path: string;
  ranges: { start_line: number; end_line: number }[];
  note: string;
  done: boolean;
}

export type FindingsMode = 'per_file' | 'grouped';
export type FindingSeverity = 'high' | 'medium' | 'low';
export type FindingCategory = 'bug' | 'edge_case' | 'missing_test' | 'security' | 'gap';

export interface Finding {
  id: string;
  position: number;
  severity: FindingSeverity;
  category: FindingCategory;
  title: string;
  description: string;
  suggestion: string;
  file_id: string | null;
  file_path: string;
  start_line: number;
  end_line: number;
  done: boolean;
  dismissed: boolean;
}

export interface ReviewComment {
  id: string;
  file_path: string;
  start_line: number;
  end_line: number;
  body: string;
  created_at: string;
  posted_at: string | null;
  github_url: string | null;
}

export type ReviewEvent = 'REQUEST_CHANGES' | 'COMMENT' | 'APPROVE';

export interface SubmitReviewRequest {
  event: ReviewEvent;
  summary: string;
  confirmed: boolean;
}

export interface SubmitReviewResponse {
  review_url: string | null;
  posted: number;
}

export interface FindingsRequest {
  provider: AnalysisProvider;
  local_path: string | null;
  mode: FindingsMode;
  confirmed: boolean;
}

export interface OverLimitDetail {
  code: 'over_limit';
  files: number;
  changed_lines: number;
  max_files: number;
  max_changed_lines: number;
}

export type IngestionStatus = 'pending' | 'running' | 'completed' | 'failed';

export type AnalysisStatus = 'not_started' | 'pending' | 'running' | 'completed' | 'partial' | 'failed';

export type FileAnalysisStatus = 'pending' | 'completed' | 'failed' | 'skipped';

export type AnalysisProvider = string;

export type AIProviderKind = 'claude' | 'copilot' | 'custom';

export interface AIProviderConfig {
  key: string;
  name: string;
  kind: AIProviderKind;
  command: string;
  env: Record<string, string>;
  builtin: boolean;
  available: boolean;
}

export interface AIProviderInput {
  name: string;
  kind: AIProviderKind;
  command: string;
  env: Record<string, string>;
}

export interface AIProviderTestResult {
  ok: boolean;
  output: string | null;
  error: string | null;
}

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
  priority?: TicketPriority;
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
  role: string | null;
  contribution: string | null;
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

export interface AIUsageCall {
  id: number;
  stage: 'summary' | 'file' | 'understanding' | 'review';
  label: string | null;
  provider: AnalysisProvider;
  model: string | null;
  cost_usd: number | null;
  aic: number | null;
  premium_requests: number | null;
  input_tokens: number | null;
  output_tokens: number | null;
  cache_read_tokens: number | null;
  cache_write_tokens: number | null;
  source: 'native' | 'partial' | 'unavailable';
  created_at: string;
}

export interface AIUsageTotals {
  calls: number;
  cost_usd: number | null;
  aic: number | null;
  premium_requests: number | null;
  input_tokens: number | null;
  output_tokens: number | null;
}

export interface AIUsage {
  claude: AIUsageTotals;
  copilot: AIUsageTotals;
  incomplete: boolean;
  calls: AIUsageCall[];
}
