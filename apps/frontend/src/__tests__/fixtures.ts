import { ChangedFile, ReviewTicket, ReviewTicketDetail } from '../types/api';

export function makeTicket(overrides: Partial<ReviewTicket> = {}): ReviewTicket {
  return {
    id: 't1',
    pr_url: 'https://github.com/owner/repo/pull/1',
    github_pr_id: 1,
    repository: 'owner/repo',
    title: 'Add feature',
    author: 'john',
    status: 'understanding',
    priority: 'standard',
    created_at: '2026-01-01T00:00:00Z',
    started_at: null,
    completed_at: null,
    description: null,
    additions: null,
    deletions: null,
    head_sha: null,
    ingestion_status: 'completed',
    ingestion_error: null,
    analysis_status: 'not_started',
    analysis_error: null,
    analysis_summary: null,
    analysis_areas: null,
    understanding_status: 'not_started',
    understanding_error: null,
    understanding_brief: null,
    findings_status: 'not_started',
    findings_error: null,
    findings_mode: null,
    saved_local_path: null,
    ...overrides,
  };
}

export function makeDetail(overrides: Partial<ReviewTicketDetail> = {}): ReviewTicketDetail {
  return { ...makeTicket(), commits: [], files_count: 0, analysis_total: 0, analysis_done: 0, ...overrides };
}

export function makeFile(overrides: Partial<ChangedFile> = {}): ChangedFile {
  return {
    id: 'f1',
    ticket_id: 't1',
    file_path: 'src/app.py',
    status: 'not-reviewed',
    risk_score: 0,
    importance: 'medium',
    reviewed_at: null,
    change_type: 'modified',
    additions: 3,
    deletions: 1,
    previous_path: null,
    diff_truncated: false,
    rationale: null,
    analysis_status: 'pending',
    analysis_error: null,
    role: null,
    contribution: null,
    ...overrides,
  };
}
