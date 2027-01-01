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
    <span className="ml-2 px-1.5 py-0.5 rounded-full bg-line text-xs text-body">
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
      <div className="text-center py-8 text-muted">Loading ticket...</div>
    );
  }

  if (!ticket) {
    return (
      <div className="bg-st-attention-bg border border-red-400/30 rounded-lg p-4 text-st-attention-fg">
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
    <div className="rounded-card border border-line bg-surface/75 p-5 sm:p-6 space-y-6 shadow-[0_1px_2px_rgba(0,0,0,0.3)] backdrop-blur-md">
      <div>
        <h2 className="text-2xl font-bold text-ink mb-2">
          {ticket.title || (ingesting ? 'Fetching PR…' : 'Untitled')}
        </h2>
        <a
          href={ticket.pr_url}
          target="_blank"
          rel="noopener noreferrer"
          className="text-link hover:text-link underline text-sm"
        >
          {ticket.pr_url}
        </a>
      </div>

      {ticket.ingestion_status === 'failed' && (
        <div
          role="alert"
          className="bg-st-attention-bg border border-red-400/30 rounded-lg p-4 text-st-attention-fg flex items-center justify-between gap-4"
        >
          <span>{ingestionErrorMessage(ticket.ingestion_error)}</span>
          <button
            type="button"
            onClick={handleRetry}
            className="px-4 py-1 bg-red-700 text-white rounded hover:bg-red-800"
          >
            Retry
          </button>
        </div>
      )}
      {analysisProblem && (
        <div
          role="alert"
          className="bg-st-attention-bg border border-red-400/30 rounded-lg p-4 text-st-attention-fg flex items-center justify-between gap-4"
        >
          <span>
            {ticket.analysis_status === 'partial'
              ? `Analysis finished with problems. ${analysisErrorMessage(ticket.analysis_error)}`
              : analysisErrorMessage(ticket.analysis_error)}
          </span>
          <button
            type="button"
            onClick={() => handleAnalyze(ticket.analysis_status === 'partial')}
            className="px-4 py-1 bg-red-700 text-white rounded hover:bg-red-800 shrink-0"
          >
            {ticket.analysis_status === 'partial'
              ? 'Retry failed files'
              : 'Retry analysis'}
          </button>
        </div>
      )}
      {analyzing && (
        <p role="status" className="text-sm text-muted">
          {analysisProgressLabel(ticket.analysis_done, ticket.analysis_total)}…
        </p>
      )}
      {retryError && <p className="text-sm text-st-attention-fg">{retryError}</p>}
      {ingesting && (
        <p className="text-sm text-muted">{ingestionLabel(ticket)}…</p>
      )}

      <UsagePanel usage={usage} />

      <div
        role="tablist"
        aria-label="Ticket sections"
        className="flex gap-1 border-b border-line-strong"
      >
        {TABS.map(({ id, label }) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`tab-${id}`}
            aria-selected={tab === id}
            onClick={() => setTab(id)}
            className={`px-4 py-2 text-sm -mb-px border-b-2 ${
              tab === id
                ? 'border-brand font-semibold text-ink'
                : 'border-transparent text-muted hover:text-ink hover:border-line-strong'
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

      {tab === 'description' && (
        <div
          role="tabpanel"
          aria-labelledby="tab-description"
          className="space-y-6"
        >
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-x-6 gap-y-4 rounded-card border border-line bg-surface p-4 shadow-sm">
            <div>
              <h3 className="text-[11px] font-semibold uppercase tracking-wide text-subtle mb-1">
                Author
              </h3>
              <p className="text-sm font-medium text-ink">{ticket.author || '—'}</p>
            </div>
            <div>
              <h3 className="text-[11px] font-semibold uppercase tracking-wide text-subtle mb-1">
                Repository
              </h3>
              <p className="text-sm font-medium text-ink">{ticket.repository}</p>
            </div>
            <div>
              <h3 className="text-[11px] font-semibold uppercase tracking-wide text-subtle mb-1">
                Status
              </h3>
              <p className="text-sm font-medium text-ink capitalize">{ticket.status}</p>
            </div>
            <div>
              <h3 className="text-[11px] font-semibold uppercase tracking-wide text-subtle mb-1">
                Priority
              </h3>
              <PrioritySelect
                value={ticket.priority}
                onChange={async (priority) => {
                  await apiClient.updateTicketPriority(ticketId, priority);
                  await mutate();
                }}
              />
            </div>
            <div>
              <h3 className="text-[11px] font-semibold uppercase tracking-wide text-subtle mb-1">
                Created
              </h3>
              <p className="text-sm font-medium text-ink">
                {new Date(ticket.created_at).toLocaleString()}
              </p>
            </div>
            {ticket.additions !== null && ticket.deletions !== null && (
              <div>
                <h3 className="text-[11px] font-semibold uppercase tracking-wide text-subtle mb-1">
                  Changes
                </h3>
                <p className="text-sm font-semibold tabular-nums">
                  <span className="text-st-done-fg">+{ticket.additions}</span>{' '}
                  <span className="text-st-attention-fg">-{ticket.deletions}</span>
                </p>
              </div>
            )}
            {ticket.completed_at && (
              <div>
                <h3 className="text-[11px] font-semibold uppercase tracking-wide text-subtle mb-1">
                  Completed
                </h3>
                <p className="text-sm font-medium text-ink">
                  {new Date(ticket.completed_at).toLocaleString()}
                </p>
              </div>
            )}
          </div>

          <div className="border-t pt-4">
            <h3 className="text-lg font-semibold text-ink mb-2">
              Description
            </h3>
            {description ? (
              <Markdown html>{description}</Markdown>
            ) : (
              <p className="text-sm text-muted">No description provided.</p>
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
            <div className="space-y-3">
              <div className="flex items-center justify-between gap-4">
                <h3 className="text-lg font-semibold text-ink">
                  Risk &amp; importance analysis
                </h3>
                {canAnalyze && (
                  <div className="flex items-center gap-2">
                    <ProviderSelect
                      label="AI provider"
                      value={provider}
                      onChange={setProvider}
                      className="text-sm border border-line-strong rounded px-2 py-1"
                    />
                    <button
                      type="button"
                      onClick={() => handleAnalyze(false)}
                      className="px-3 py-1 text-sm bg-brand text-brand-ink rounded hover:bg-brand-hover"
                    >
                      {ticket.analysis_status === 'not_started'
                        ? 'Run AI analysis'
                        : 'Re-run analysis'}
                    </button>
                  </div>
                )}
              </div>
              {ticket.analysis_status === 'not_started' && (
                <p className="text-sm text-muted">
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
                <p className="text-sm text-muted">
                  Summarising the change…
                </p>
              )}
              {(analyzing || (hasRun && !hasUnderstandingRun && logLines.length > 0)) && (
                <div className="space-y-2">
                  {!analyzing && (
                    <button
                      type="button"
                      aria-expanded={showOutput}
                      onClick={() => setShowOutput((v) => !v)}
                      className="text-sm underline text-link"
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
            <p className="text-sm text-muted">Available once the PR has been imported.</p>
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
            <p className="text-sm text-muted">Available once the PR has been imported.</p>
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
        <div role="tabpanel" aria-labelledby="tab-files" className="space-y-3">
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
                className="border border-line-strong rounded px-2 py-1 text-sm"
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
              <p className="text-sm text-muted">
                Want files ranked by risk and importance?{' '}
                <button
                  type="button"
                  onClick={() => handleAnalyze(false)}
                  className="underline text-link"
                >
                  Run AI analysis
                </button>
              </p>
            )
          )}
          <div className="grid gap-4 lg:grid-cols-[320px_minmax(0,1fr)] items-start">
            <aside className="lg:sticky lg:top-4 lg:max-h-[calc(100vh-2rem)] overflow-y-auto space-y-3">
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
            <div className="space-y-4 min-w-0">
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
  );
}
