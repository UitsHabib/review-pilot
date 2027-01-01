import { useEffect, useRef } from 'react';
import { AnalysisLogLine, ChangedFile, FileAnalysisStatus, ReviewTicket } from '../../types/api';

const ERROR_MESSAGES: Record<string, string> = {
  malformed_output: 'The AI returned output that could not be read.',
  timeout: 'The AI took too long to respond.',
  cli_error: 'The AI CLI failed. Check that it is installed and signed in, or try the other provider.',
  summary_failed: 'The summary could not be generated.',
  start_failed: 'Could not start the analysis. Try again.',
  interrupted: 'The app closed before the analysis finished. Run it again to continue.',
  legacy: 'This ticket was imported before AI analysis existed. Run the analysis to score its files.',
  unknown: 'The analysis failed unexpectedly.',
};

export function analysisErrorMessage(code: string | null): string {
  return (code && ERROR_MESSAGES[code]) || ERROR_MESSAGES.unknown;
}

const IMPORTANCE_STYLE: Record<ChangedFile['importance'], string> = {
  critical: 'bg-st-attention-bg text-st-attention-fg border-red-400/40',
  high: 'bg-brand-soft text-brand border-brand-ring',
  medium: 'bg-st-waiting-bg text-st-waiting-fg border-st-waiting-dot/50',
  low: 'bg-white/5 text-body border-line-strong',
};

export type RiskLevel = 'high' | 'medium' | 'low';

export function riskLevel(score: number): RiskLevel {
  if (score >= 0.7) return 'high';
  if (score >= 0.4) return 'medium';
  return 'low';
}

const RISK_STYLE: Record<RiskLevel, string> = {
  high: 'bg-st-attention-bg text-st-attention-fg border-red-400/40',
  medium: 'bg-st-waiting-bg text-st-waiting-fg border-st-waiting-dot/50',
  low: 'bg-st-done-bg text-st-done-fg border-st-done-dot/50',
};

const PILL = 'px-1.5 py-0.5 rounded-full border text-[11px] leading-none whitespace-nowrap';

const STATUS_PILL: Partial<Record<FileAnalysisStatus, { label: string; style: string }>> = {
  skipped: { label: 'Skipped', style: 'bg-white/5 text-muted border-line-strong' },
  failed: { label: 'Analysis failed', style: 'bg-st-attention-bg text-st-attention-fg border-red-400/40' },
};

export function AnalysisBadges({ file }: { file: ChangedFile }) {
  if (file.analysis_status === 'completed') {
    const level = riskLevel(file.risk_score);
    return (
      <span className="inline-flex items-center gap-1 shrink-0">
        <span
          className={`${PILL} ${IMPORTANCE_STYLE[file.importance]}`}
          aria-label={`Importance: ${file.importance}`}
        >
          {file.importance}
        </span>
        <span
          className={`${PILL} ${RISK_STYLE[level]}`}
          aria-label={`Risk: ${Math.round(file.risk_score * 100)}%`}
        >
          risk {Math.round(file.risk_score * 100)}%
        </span>
      </span>
    );
  }
  const pill = STATUS_PILL[file.analysis_status];
  if (!pill) return null;
  return <span className={`${PILL} ${pill.style} shrink-0`}>{pill.label}</span>;
}

export function analysisProgressLabel(done: number, total: number): string {
  return `Analysing ${Math.min(done, total)} of ${total} files`;
}

export function isAnalysisActive(
  ticket: Pick<ReviewTicket, 'ingestion_status' | 'analysis_status'>
): boolean {
  return (
    ticket.ingestion_status === 'completed' &&
    (ticket.analysis_status === 'pending' || ticket.analysis_status === 'running')
  );
}

export function AnalysisTerminal({ lines, running }: { lines: AnalysisLogLine[]; running: boolean }) {
  const endRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: 'nearest' });
  }, [lines.length]);

  return (
    <div
      role="log"
      aria-label="AI analysis output"
      className="bg-[#0a0f0c] text-body font-mono text-xs rounded-md border border-line p-3 max-h-72 overflow-y-auto"
    >
      {lines.length === 0 && (
        <p className="text-subtle">{running ? 'Waiting for output…' : 'No output.'}</p>
      )}
      {lines.map((line) => (
        <p key={line.id} className="whitespace-pre-wrap break-words">
          {line.message}
        </p>
      ))}
      {running && <p className="text-st-done-dot animate-pulse">▍</p>}
      <div ref={endRef} />
    </div>
  );
}

export function hasAnalysisResults(ticket: Pick<ReviewTicket, 'analysis_status'>): boolean {
  return ticket.analysis_status === 'completed' || ticket.analysis_status === 'partial';
}

// The summary is "overview sentence" followed by optional "- " bullet lines. Older summaries
// are a plain paragraph, which renders as an overview with no bullets.
export function parseSummary(summary: string): { overview: string; bullets: string[] } {
  const overview: string[] = [];
  const bullets: string[] = [];
  for (const raw of summary.split('\n')) {
    const line = raw.trim();
    if (!line) continue;
    if (/^[-*•]\s+/.test(line)) bullets.push(line.replace(/^[-*•]\s+/, ''));
    else overview.push(line);
  }
  return { overview: overview.join(' '), bullets };
}

export function AnalysisSummary({ summary, areas }: { summary: string; areas: string[] | null }) {
  const { overview, bullets } = parseSummary(summary);
  return (
    <div className="rounded-md border border-line bg-page/50 p-4 space-y-3">
      {overview && <p className="text-sm font-medium text-ink">{overview}</p>}
      {bullets.length > 0 && (
        <ul aria-label="Key changes" className="space-y-1.5">
          {bullets.map((bullet, i) => (
            <li key={i} className="flex gap-2 text-sm text-body">
              <span aria-hidden className="text-subtle select-none">
                •
              </span>
              <span>{bullet}</span>
            </li>
          ))}
        </ul>
      )}
      {areas && areas.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 pt-1">
          <span className="text-xs uppercase tracking-wide text-subtle">Areas</span>
          <ul aria-label="Areas touched" className="contents">
            {areas.map((area) => (
              <li
                key={area}
                className="px-2 py-0.5 rounded-full bg-surface border border-line-strong text-xs text-body"
              >
                {area}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

const RISK_BAR: Record<RiskLevel, string> = {
  high: 'bg-st-attention-dot',
  medium: 'bg-st-waiting-dot',
  low: 'bg-st-done-dot',
};

const IMPORTANCE_HINT: Record<ChangedFile['importance'], string> = {
  critical: 'Needs careful review',
  high: 'Core logic',
  medium: 'Ordinary change',
  low: 'Minor impact',
};

// Splits prose into sentences so a dense rationale reads as a short list.
export function splitSentences(text: string): string[] {
  return (text.match(/[^.!?]+(?:[.!?]+(?=\s|$)|$)/g) ?? [text])
    .map((s) => s.trim())
    .filter(Boolean);
}

export function AnalysisRationale({ file }: { file: ChangedFile }) {
  if (!file.rationale && !file.role && !file.contribution) return null;
  const level = riskLevel(file.risk_score);
  const percent = Math.round(file.risk_score * 100);
  const points = file.rationale ? splitSentences(file.rationale) : [];

  return (
    <section
      aria-label="AI review note"
      className={`px-4 py-3 bg-surface border-b border-line space-y-3`}
    >
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-body">
        <span className="text-xs font-bold uppercase tracking-wider text-ink">
          AI review note
        </span>
        <span className="flex items-center gap-2">
          <span className="font-bold text-ink">Importance</span>
          <span className={`${PILL} ${IMPORTANCE_STYLE[file.importance]}`}>{file.importance}</span>
          <span className="font-bold text-body">{IMPORTANCE_HINT[file.importance]}</span>
        </span>
        <span className="flex items-center gap-2">
          <span className="font-bold text-ink">Risk</span>
          <span
            role="meter"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={percent}
            aria-label="Risk score"
            className="w-24 h-1.5 rounded-full bg-line overflow-hidden"
          >
            <span
              className={`block h-full ${RISK_BAR[level]}`}
              style={{ width: `${Math.max(percent, 3)}%` }}
            />
          </span>
          <span className="font-bold tabular-nums text-ink">{percent}%</span>
        </span>
      </div>
      {file.role && (
        <div>
          <h5 className="text-xs font-bold uppercase tracking-wider text-ink">Role</h5>
          <p className="text-sm leading-relaxed text-body">{file.role}</p>
        </div>
      )}
      {file.contribution && (
        <div>
          <h5 className="text-xs font-bold uppercase tracking-wider text-ink">
            How it serves this PR
          </h5>
          <p className="text-sm leading-relaxed text-body">{file.contribution}</p>
        </div>
      )}
      {points.length === 0 ? null : points.length > 1 ? (
        <ul className="space-y-1.5 text-sm font-semibold leading-relaxed text-body">
          {points.map((point, i) => (
            <li key={i} className="flex gap-2">
              <span aria-hidden className="text-subtle select-none">
                •
              </span>
              <span>{point}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm font-semibold leading-relaxed text-body">{file.rationale}</p>
      )}
    </section>
  );
}
