import { ReviewTicket } from '../../types/api';

export type StageState = 'done' | 'running' | 'failed' | 'idle';
export type TicketGroup = 'attention' | 'running' | 'open' | 'completed';

export const STAGES = ['Import', 'Understand', 'Analyse', 'Findings'] as const;

function stageState(status: string): StageState {
  if (status === 'completed' || status === 'partial') return 'done';
  if (status === 'pending' || status === 'running') return 'running';
  if (status === 'failed') return 'failed';
  return 'idle';
}

export function stageStates(t: ReviewTicket): StageState[] {
  const import_ = stageState(t.ingestion_status);
  return [
    import_,
    stageState(t.understanding_status),
    stageState(t.analysis_status),
    stageState(t.findings_status),
  ];
}

export function ticketGroup(t: ReviewTicket): TicketGroup {
  const states = stageStates(t);
  if (states.includes('failed')) return 'attention';
  if (states.includes('running')) return 'running';
  return t.status === 'completed' ? 'completed' : 'open';
}

export const GROUP_TITLES: Record<TicketGroup, string> = {
  attention: 'Needs attention',
  running: 'Running',
  open: 'Ready for review',
  completed: 'Completed',
};

export const BADGES: Record<TicketGroup, { label: string; cls: string; dot: string; pulse?: boolean }> = {
  attention: { label: 'Needs attention', cls: 'bg-st-attention-bg text-st-attention-fg', dot: 'bg-st-attention-dot', pulse: true },
  running: { label: 'Running', cls: 'bg-st-running-bg text-st-running-fg', dot: 'bg-st-running-dot', pulse: true },
  open: { label: 'Ready', cls: 'bg-st-waiting-bg text-st-waiting-fg', dot: 'bg-st-waiting-dot' },
  completed: { label: 'Completed', cls: 'bg-st-done-bg text-st-done-fg', dot: 'bg-st-done-dot' },
};

export function relativeTime(iso: string, now: number = Date.now()): string {
  const seconds = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000));
  if (seconds < 60) return 'just now';
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.round(hours / 24);
  return days < 30 ? `${days}d ago` : new Date(iso).toLocaleDateString();
}
