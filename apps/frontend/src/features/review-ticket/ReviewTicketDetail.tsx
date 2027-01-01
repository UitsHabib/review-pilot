import { useState } from 'react';
import { useAnalysisLog } from '../../hooks/useAnalysisLog';
import { useAiUsage } from '../../hooks/useAiUsage';
import { useFindings } from '../../hooks/useFindings';
import { useReviewComments } from '../../hooks/useReviewComments';
import { useTicketDetail } from '../../hooks/useTicketDetail';
import { apiClient } from '../../services/api';
import { AnalysisProvider, ChangedFile, Evidence, FileSort, Finding, ReviewStep } from '../../types/api';
import { ProviderSelect } from './ProviderSelect';
import { CommitList } from './CommitList';
import { DiffFocus } from './DiffViewer';
import { LazyDiff } from './LazyDiff';
import { FileList } from './FileList';
import {
  analysisErrorMessage,
  AnalysisSummary,
  AnalysisTerminal,
  analysisProgressLabel,
  hasAnalysisResults,
  isAnalysisActive,
} from './analysis';
import {
  hasUnderstandingResults,
  isUnderstandingActive,
  ReviewPathPanel,
  UnderstandingSection,
} from './understanding';
import { ReviewCommentsApi, ReviewCommentsContext, SubmitReviewBar } from './comments';
import { FindingsPanel, FindingsSection, hasFindingsResults, isFindingsActive } from './findings';
import { ingestionErrorMessage, ingestionLabel } from './ingestion';
import { PrioritySelect } from './PrioritySelect';
import { OutdatedNotice, isOutdated } from './outdated';
import { Markdown } from './markdown';
import { UsagePanel } from './usage';

interface ReviewTicketDetailProps {
  ticketId: string;
}

type TabId = 'description' | 'understanding' | 'analysis' | 'review' | 'commits' | 'files';

const SORT_OPTIONS: { value: FileSort; label: string }[] = [
  { value: 'path', label: 'Path' },
  { value: 'risk', label: 'Risk' },
  { value: 'importance', label: 'Importance' },
];

const TABS: { id: TabId; label: string }[] = [
  { id: 'description', label: 'Description' },
  { id: 'commits', label: 'Commits' },
  { id: 'understanding', label: 'Understanding' },
  { id: 'analysis', label: 'Risk & analysis' },
  { id: 'review', label: 'Review' },
  { id: 'files', label: 'Files changed' },
];

function Count({ value }: { value: number }) {
  return (
    <span className="ml-2 rounded-full border border-white/5 bg-page/60 px-2 py-0.5 text-xs tabular-nums text-body">
      {value}
    </span>
  );
}

export function ReviewTicketDetail({ ticketId }: ReviewTicketDetailProps) {
  const [tab, setTab] = useState<TabId>('description');
  const [sort, setSort] = useState<FileSort>('path');
  const { ticket, files, error, isLoading, mutate } = useTicketDetail(
    ticketId,
    sort
  );
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [sidebar, setSidebar] = useState<'understanding' | 'review'>('understanding');
  const [focus, setFocus] = useState<(DiffFocus & { fileId: string }) | null>(null);

  const handleSelect = (file: ChangedFile) => {
    setSelectedId(file.id);
    document
      .getElementById(`file-${file.id}`)
      ?.scrollIntoView?.({ block: 'start' });
  };
  const openInDiff = (
    file: ChangedFile,
    startLine?: number,
    endLine?: number | null,
    findingId?: string
  ) => {
    setSidebar(findingId ? 'review' : 'understanding');
    setTab('files');
    setSelectedId(file.id);
    if (startLine !== undefined) {
      setFocus({
        fileId: file.id,
        startLine,
        endLine: endLine ?? startLine,
        token: Date.now(),
        findingId,
      });
    }
    setTimeout(() => {
      document.getElementById(`file-${file.id}`)?.scrollIntoView?.({ block: 'start' });
    }, 0);
  };
  const handleSelectStep = (step: ReviewStep, file: ChangedFile | undefined) => {
    if (!file) return;
    const range = step.ranges[0];
    openInDiff(file, range?.start_line, range?.end_line);
  };
  const handleOpenFinding = (finding: Finding, file: ChangedFile | undefined) => {
    if (file) openInDiff(file, finding.start_line, finding.end_line, finding.id);
  };
  const handleOpenEvidence = (evidence: Evidence) => {
    const file = files.find((f) => f.file_path === evidence.file_path);
    if (file) openInDiff(file, evidence.start_line, evidence.end_line);
  };
  const [retryError, setRetryError] = useState<string | null>(null);

  const handleRetry = async () => {
    setRetryError(null);
    try {
      await apiClient.refreshTicket(ticketId);
      await mutate();
    } catch (err) {
      setRetryError(err instanceof Error ? err.message : 'Failed to retry');
    }
  };

  const analyzingNow = ticket ? isAnalysisActive(ticket) : false;
  const hasRun = ticket ? ticket.analysis_status !== 'not_started' : false;
  const understandingNow = ticket ? isUnderstandingActive(ticket) : false;
  const hasUnderstandingRun = ticket ? ticket.understanding_status !== 'not_started' : false;
  const findingsNow = ticket ? isFindingsActive(ticket) : false;
  const hasFindingsRun = ticket ? ticket.findings_status !== 'not_started' : false;
  const logLines = useAnalysisLog(
    ticketId,
    analyzingNow || understandingNow || findingsNow,
    hasRun || hasUnderstandingRun || hasFindingsRun
  );
  const { findings, mutate: mutateFindings } = useFindings(
    ticketId,
    hasFindingsRun,
    findingsNow,
    ticket?.findings_status ?? 'not_started'
  );
  const { comments, mutate: mutateComments } = useReviewComments(
    ticketId,
    ticket?.ingestion_status === 'completed'
  );
  const commentsApi: ReviewCommentsApi = {
    comments,
    add: async (filePath, startLine, endLine, body) => {
      await apiClient.createComment(ticketId, {
        file_path: filePath,
        start_line: startLine,
        end_line: endLine,
        body,
      });
      await mutateComments();
    },
    edit: async (id, body) => {
      await apiClient.updateComment(ticketId, id, body);
      await mutateComments();
    },
    remove: async (id) => {
      await apiClient.deleteComment(ticketId, id);
      await mutateComments();
    },
  };
  const [showOutput, setShowOutput] = useState(false);
  const usage = useAiUsage(
    ticketId,
    hasRun || hasUnderstandingRun || hasFindingsRun,
    analyzingNow || understandingNow || findingsNow,
    `${ticket?.analysis_status}/${ticket?.understanding_status}/${ticket?.findings_status}`
  );
  const [provider, setProvider] = useState<AnalysisProvider>('claude');

  const handleAnalyze = async (failedOnly: boolean) => {
    setRetryError(null);
    try {
      await apiClient.analyzeTicket(ticketId, failedOnly, provider);
      await mutate();
    } catch (err) {
      setRetryError(
        err instanceof Error ? err.message : 'Failed to start analysis'
      );
    }
  };

  if (isLoading && !ticket) {
    return (
      <div className="glass-panel px-4 py-8 text-center text-sm text-muted">Loading ticket...</div>
    );
  }

  if (!ticket) {
    return (
      <div className="rounded-panel border border-red-400/30 bg-st-attention-bg/80 px-4 py-4 text-sm text-st-attention-fg backdrop-blur-md">
        {error instanceof Error ? error.message : 'Ticket not found'}
      </div>
    );
  }

  const ingesting =
    ticket.ingestion_status === 'pending' ||
    ticket.ingestion_status === 'running';

  const analyzing = isAnalysisActive(ticket);
  const analysisReady = hasAnalysisResults(ticket);
  // PR templates carry <!-- hidden instructions --> that GitHub doesn't display either.
  const description = (ticket.description ?? '').replace(/<!--[\s\S]*?-->/g, '').trim();
  const understandingReady = hasUnderstandingResults(ticket);
  const canAnalyze = ticket.ingestion_status === 'completed' && !analyzing;
  const effectiveSort: FileSort = analysisReady ? sort : 'path';
  const analysisProblem =
    ticket.ingestion_status === 'completed' &&
    (ticket.analysis_status === 'failed' ||
      ticket.analysis_status === 'partial');

  return (
    <div className="flex flex-col gap-6">
      <header className="glass-surface flex flex-col gap-4 p-4 sm:p-6">
        <div className="flex flex-col gap-2">
          <h2 className="m-0 text-2xl font-bold leading-tight tracking-[-0.03em] text-ink sm:text-3xl">
            {ticket.title || (ingesting ? 'Fetching PR…' : 'Untitled')}
          </h2>
          <a
            href={ticket.pr_url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex w-fit max-w-full items-center gap-2 break-all text-sm text-link transition hover:text-link-hover"
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden className="shrink-0">
              <path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71" />
              <path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71" />
            </svg>
            {ticket.pr_url}
          </a>
        </div>

        {ticket.ingestion_status === 'failed' && (
          <div
            role="alert"
            className="flex items-center justify-between gap-4 rounded-card border border-red-400/30 bg-st-attention-bg/80 px-4 py-4 text-sm text-st-attention-fg"
          >
            <span>{ingestionErrorMessage(ticket.ingestion_error)}</span>
            <button
              type="button"
              onClick={handleRetry}
              className="inline-flex min-h-8 shrink-0 items-center justify-center rounded-control border border-red-400/40 bg-red-600/80 px-4 text-xs font-semibold text-white transition hover:bg-red-500"
            >
              Retry
            </button>
          </div>
        )}
        {analysisProblem && (
          <div
            role="alert"
            className="flex items-center justify-between gap-4 rounded-card border border-red-400/30 bg-st-attention-bg/80 px-4 py-4 text-sm text-st-attention-fg"
          >
            <span>
              {ticket.analysis_status === 'partial'
                ? `Analysis finished with problems. ${analysisErrorMessage(ticket.analysis_error)}`
                : analysisErrorMessage(ticket.analysis_error)}
            </span>
            <button
              type="button"
              onClick={() => handleAnalyze(ticket.analysis_status === 'partial')}
              className="inline-flex min-h-8 shrink-0 items-center justify-center rounded-control border border-red-400/40 bg-red-600/80 px-4 text-xs font-semibold text-white transition hover:bg-red-500"
            >
              {ticket.analysis_status === 'partial'
                ? 'Retry failed files'
                : 'Retry analysis'}
            </button>
          </div>
        )}
        {analyzing && (
          <p role="status" className="m-0 text-sm text-muted">
            {analysisProgressLabel(ticket.analysis_done, ticket.analysis_total)}…
          </p>
        )}
        {retryError && <p className="m-0 text-sm text-st-attention-fg">{retryError}</p>}
        {ingesting && (
          <p className="m-0 text-sm text-muted">{ingestionLabel(ticket)}…</p>
        )}

        <UsagePanel usage={usage} />
      </header>

      <div
        role="tablist"
        aria-label="Ticket sections"
        className="glass-panel flex gap-2 overflow-x-auto p-2"
      >
        {TABS.map(({ id, label }) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`tab-${id}`}
            aria-selected={tab === id}
            onClick={() => setTab(id)}
            className={`inline-flex min-h-10 shrink-0 items-center rounded-control px-4 text-sm transition ${
              tab === id
                ? 'bg-brand font-semibold text-brand-ink shadow-[0_8px_24px_-12px_rgba(227,176,75,0.5)]'
                : 'text-muted hover:bg-white/5 hover:text-ink'
            }`}
          >
            {label}
            {id === 'commits' && <Count value={ticket.commits.length} />}
            {id === 'files' && <Count value={ticket.files_count} />}
            {id === 'review' && hasFindingsResults(ticket) && (
              <Count value={findings.filter((f) => !f.dismissed && !f.done).length} />
            )}
          </button>
        ))}
      </div>

      <div className="glass-surface p-4 sm:p-6">
      {tab === 'description' && (
        <div
          role="tabpanel"
          aria-labelledby="tab-description"
          className="flex flex-col gap-6"
        >
          <div className="glass-panel grid grid-cols-2 gap-4 p-4 sm:grid-cols-3">
            <div className="flex flex-col gap-2">
              <h3 className="eyebrow m-0">Author</h3>
              <p className="m-0 text-sm font-medium text-ink">{ticket.author || '—'}</p>
            </div>
            <div className="flex flex-col gap-2">
              <h3 className="eyebrow m-0">Repository</h3>
              <p className="m-0 break-all text-sm font-medium text-ink">{ticket.repository}</p>
            </div>
            <div className="flex flex-col gap-2">
              <h3 className="eyebrow m-0">Status</h3>
              <p className="m-0 text-sm font-medium capitalize text-ink">{ticket.status}</p>
            </div>
            <div className="flex flex-col gap-2">
              <h3 className="eyebrow m-0">Priority</h3>
              <PrioritySelect
                value={ticket.priority}
                onChange={async (priority) => {
                  await apiClient.updateTicketPriority(ticketId, priority);
                  await mutate();
                }}
              />
            </div>
            <div className="flex flex-col gap-2">
              <h3 className="eyebrow m-0">Created</h3>
              <p className="m-0 text-sm font-medium text-ink">
                {new Date(ticket.created_at).toLocaleString()}
              </p>
            </div>
            {ticket.additions !== null && ticket.deletions !== null && (
              <div className="flex flex-col gap-2">
                <h3 className="eyebrow m-0">Changes</h3>
                <p className="m-0 text-sm font-semibold tabular-nums">
                  <span className="text-st-done-fg">+{ticket.additions}</span>{' '}
                  <span className="text-st-attention-fg">-{ticket.deletions}</span>
                </p>
              </div>
            )}
            {ticket.completed_at && (
              <div className="flex flex-col gap-2">
                <h3 className="eyebrow m-0">Completed</h3>
                <p className="m-0 text-sm font-medium text-ink">
                  {new Date(ticket.completed_at).toLocaleString()}
                </p>
              </div>
            )}
          </div>

          <div className="border-t border-line pt-6">
            <h3 className="section-title m-0 mb-4">
              Description
            </h3>
            {description ? (
              <Markdown html>{description}</Markdown>
            ) : (
              <p className="m-0 text-sm text-muted">No description provided.</p>
            )}
          </div>
        </div>
      )}

      {tab === 'understanding' && (
        <div role="tabpanel" aria-labelledby="tab-understanding">
          {ticket.ingestion_status === 'completed' ? (
            <UnderstandingSection
              ticket={ticket}
              lines={understandingNow || hasUnderstandingRun ? logLines : []}
              files={files}
              onChanged={mutate}
              onOpenEvidence={handleOpenEvidence}
              onSelectStep={handleSelectStep}
            />
          ) : (
            <p className="text-sm text-muted">Available once the PR has been imported.</p>
          )}
        </div>
      )}

      {tab === 'analysis' && (
        <div role="tabpanel" aria-labelledby="tab-analysis">
          {ticket.ingestion_status === 'completed' && (
            <div className="flex flex-col gap-4">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <h3 className="section-title m-0">
                  Risk &amp; importance analysis
                </h3>
                {canAnalyze && (
                  <div className="flex flex-wrap items-center gap-2">
                    <ProviderSelect
                      label="AI provider"
                      value={provider}
                      onChange={setProvider}
                      className="min-h-10 rounded-control border border-line-strong bg-page/60 px-4 text-sm text-ink"
                    />
                    <button
                      type="button"
                      onClick={() => handleAnalyze(false)}
                      className="btn-primary"
                    >
                      {ticket.analysis_status === 'not_started'
                        ? 'Run AI analysis'
                        : 'Re-run analysis'}
                    </button>
                  </div>
                )}
              </div>
              {ticket.analysis_status === 'not_started' && (
                <p className="m-0 text-sm leading-6 text-muted">
                  Optional. Claude or Copilot summarises the change and rates each
                  file&apos;s risk and importance so you know where to look
                  first.
                </p>
              )}
              {ticket.analysis_summary && !analyzing && isOutdated(ticket.analysis_head_sha, ticket.head_sha) && (
                <OutdatedNotice what="analysis" />
              )}
              {ticket.analysis_summary && (
                <AnalysisSummary
                  summary={ticket.analysis_summary}
                  areas={ticket.analysis_areas}
                />
              )}
              {analyzing && !ticket.analysis_summary && (
                <p className="m-0 text-sm text-muted">
                  Summarising the change…
                </p>
              )}
              {(analyzing || (hasRun && !hasUnderstandingRun && logLines.length > 0)) && (
                <div className="flex flex-col gap-2">
                  {!analyzing && (
                    <button
                      type="button"
                      aria-expanded={showOutput}
                      onClick={() => setShowOutput((v) => !v)}
                      className="w-fit text-sm font-medium text-link underline-offset-4 hover:underline"
                    >
                      {showOutput ? 'Hide output' : 'Show output'}
                    </button>
                  )}
                  {(analyzing || showOutput) && (
                    <AnalysisTerminal lines={logLines} running={analyzing} />
                  )}
                </div>
              )}
            </div>
          )}
          {ticket.ingestion_status !== 'completed' && (
            <p className="m-0 text-sm text-muted">Available once the PR has been imported.</p>
          )}
        </div>
      )}

      {tab === 'review' && (
        <div role="tabpanel" aria-labelledby="tab-review">
          {ticket.ingestion_status === 'completed' ? (
            <FindingsSection
              ticket={ticket}
              lines={findingsNow || hasFindingsRun ? logLines : []}
              files={files}
              findings={findings}
              onChanged={mutate}
              onFindingsChanged={mutateFindings}
              onOpenFinding={handleOpenFinding}
            />
          ) : (
            <p className="m-0 text-sm text-muted">Available once the PR has been imported.</p>
          )}
        </div>
      )}

      {tab === 'commits' && (
        <div role="tabpanel" aria-labelledby="tab-commits">
          <CommitList commits={ticket.commits} />
        </div>
      )}

      {tab === 'files' && (
        <ReviewCommentsContext.Provider value={commentsApi}>
        <div role="tabpanel" aria-labelledby="tab-files" className="flex flex-col gap-4">
          <SubmitReviewBar
            ticketId={ticket.id}
            prNumber={ticket.github_pr_id}
            comments={comments}
            onSubmitted={mutateComments}
          />
          {analysisReady ? (
            <label className="flex items-center gap-2 text-sm text-body">
              Sort by
              <select
                value={sort}
                onChange={(e) => setSort(e.target.value as FileSort)}
                className="field min-h-10 px-4"
              >
                {SORT_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            canAnalyze &&
            ticket.analysis_status === 'not_started' && (
              <p className="m-0 text-sm text-muted">
                Want files ranked by risk and importance?{' '}
                <button
                  type="button"
                  onClick={() => handleAnalyze(false)}
                  className="font-medium text-link underline-offset-4 hover:underline"
                >
                  Run AI analysis
                </button>
              </p>
            )
          )}
          <div className="grid items-start gap-4 lg:grid-cols-[320px_minmax(0,1fr)]">
            <aside className="flex flex-col gap-4 lg:sticky lg:top-24 lg:max-h-[calc(100vh-8rem)] lg:overflow-y-auto">
              {sidebar === 'review' ? (
                <FindingsPanel
                  ticketId={ticket.id}
                  files={files}
                  findings={findings}
                  onChanged={mutateFindings}
                  onSelectFinding={handleOpenFinding}
                />
              ) : (
                <ReviewPathPanel
                  ticketId={ticket.id}
                  files={files}
                  enabled={understandingReady}
                  onSelectStep={handleSelectStep}
                />
              )}
              <FileList
                files={files}
                selectedId={selectedId}
                onSelect={handleSelect}
                sort={effectiveSort}
              />
            </aside>
            <div className="flex min-w-0 flex-col gap-4">
              {files.map((file) => (
                <LazyDiff
                  key={file.id}
                  id={`file-${file.id}`}
                  ticketId={ticket.id}
                  file={file}
                  focus={focus?.fileId === file.id ? focus : null}
                  findings={findings.filter((f) => f.file_path === file.file_path)}
                />
              ))}
            </div>
          </div>
        </div>
        </ReviewCommentsContext.Provider>
      )}
      </div>
    </div>
  );
}
