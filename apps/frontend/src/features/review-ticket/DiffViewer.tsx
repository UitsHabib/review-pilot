import { Fragment, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import hljs from 'highlight.js/lib/common';
import 'highlight.js/styles/github-dark.css';
import { apiClient } from '../../services/api';
import { ChangedFile, FileDiff, Finding, ReviewComment } from '../../types/api';
import { AnalysisBadges, AnalysisRationale } from './analysis';
import { CommentComposer, CommentThread, ReviewCommentsContext, commentLines } from './comments';
import { FindingCallout } from './findings';
import { DiffRow, Hunk, RowKind, parseDiff, toSplitRows } from './parseDiff';

export interface DiffFocus {
  startLine: number;
  endLine: number;
  // Changes on every request so focusing the same range again re-triggers the scroll.
  token: number;
  // Set when opened from a finding: that finding is emphasised and its lines stay highlighted.
  findingId?: string;
}

interface DiffViewerProps {
  ticketId: string;
  file: ChangedFile;
  focus?: DiffFocus | null;
  findings?: Finding[];
}

type LineRange = { start: number; end: number } | null;

const HIGHLIGHT = 'outline outline-2 -outline-offset-2 outline-amber-400 !bg-amber-400/20';

function highlightClass(line: number | null, range: LineRange): string {
  return range && line !== null && line >= range.start && line <= range.end ? HIGHLIGHT : '';
}

type ViewMode = 'unified' | 'split';

function languageFor(path: string): string {
  const extension = path.split('.').pop()?.toLowerCase() ?? '';
  return hljs.getLanguage(extension) ? extension : 'plaintext';
}

function highlight(code: string, language: string): string {
  return hljs.highlight(code, { language, ignoreIllegals: true }).value;
}

function escapeHtml(text: string): string {
  return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

const ROW_STYLES: Record<RowKind, { row: string; gutter: string; word: string }> = {
  add: { row: 'diff-add bg-emerald-500/10', gutter: 'bg-emerald-500/15', word: 'bg-emerald-400/30' },
  del: { row: 'diff-del bg-red-500/10', gutter: 'bg-red-500/15', word: 'bg-red-400/30' },
  ctx: { row: 'diff-ctx', gutter: 'bg-surface', word: '' },
  meta: { row: 'diff-meta text-subtle italic', gutter: 'bg-surface', word: '' },
};

const GUTTER =
  'select-none text-right align-top px-2 w-[1%] min-w-[50px] text-subtle border-r border-line';

function CodeCell({ row, language }: { row: DiffRow; language: string }) {
  const styles = ROW_STYLES[row.kind];
  const sign = row.kind === 'add' ? '+' : row.kind === 'del' ? '-' : ' ';
  let html: string;
  if (row.kind === 'meta') {
    html = escapeHtml(row.text);
  } else if (row.change) {
    const [from, to] = row.change;
    const middle = row.text.slice(from, to);
    html =
      highlight(row.text.slice(0, from), language) +
      (middle
        ? `<mark class="${styles.word} rounded-sm text-inherit">${highlight(middle, language)}</mark>`
        : '') +
      highlight(row.text.slice(to), language);
  } else {
    html = highlight(row.text, language);
  }
  return (
    <>
      <span className="select-none text-subtle pr-2">{row.kind === 'meta' ? '' : sign}</span>
      <code dangerouslySetInnerHTML={{ __html: html }} />
    </>
  );
}

interface LineSpan {
  start: number;
  end: number;
}

interface Commenting {
  comments: ReviewComment[];
  composer: LineSpan | null;
  selection: LineSpan | null;
  onPointerDown: (line: number, extend: boolean) => void;
  onPointerEnter: (line: number) => void;
  onSave: (body: string) => Promise<void>;
  onCancel: () => void;
  onEdit: (id: string, body: string) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
}

interface Annotations {
  byLine: Map<number, Finding[]>;
  activeId: string | null;
  onJump: (f: Finding) => void;
  onClear: () => void;
  highlighted: boolean;
  commenting?: Commenting;
}

function selectedClass(line: number | null, annotations?: Annotations): string {
  const span = annotations?.commenting?.selection;
  return span && line !== null && line >= span.start && line <= span.end ? '!bg-link/30' : '';
}

// The "+" shown on hover over a new-file line number, like GitHub's comment button.
function NewLineGutter({
  line,
  className,
  annotations,
}: {
  line: number | null;
  className: string;
  annotations?: Annotations;
}) {
  const commenting = annotations?.commenting;
  return (
    <td className={`${className} relative`}>
      {commenting && line !== null && (
        <button
          type="button"
          aria-label={`Comment on line ${line}`}
          onMouseDown={(e) => {
            e.preventDefault();
            commenting.onPointerDown(line, e.shiftKey);
          }}
          className="absolute left-1 top-0 hidden group-hover:block w-4 h-4 leading-4 text-center rounded bg-brand text-brand-ink"
        >
          +
        </button>
      )}
      {line ?? ''}
    </td>
  );
}

// Comments and the composer for a line render directly beneath it.
function CommentRows({
  line,
  annotations,
  colSpan,
  offset = 0,
}: {
  line: number | null;
  annotations?: Annotations;
  colSpan: number;
  offset?: number;
}) {
  const commenting = annotations?.commenting;
  if (!commenting || line === null) return null;
  const here = commenting.comments.filter((c) => c.end_line === line);
  const composing = commenting.composer?.end === line ? commenting.composer : null;
  if (here.length === 0 && !composing) return null;
  return (
    <tr className="diff-comments">
      {offset > 0 && <td colSpan={offset} className="bg-page/60 border-r border-line" />}
      <td colSpan={colSpan} className="p-0 font-sans whitespace-normal bg-surface">
        <CommentThread comments={here} onEdit={commenting.onEdit} onDelete={commenting.onDelete} />
        {composing && (
          <CommentComposer
            label={commentLines({ start_line: composing.start, end_line: composing.end })}
            onSubmit={commenting.onSave}
            onCancel={commenting.onCancel}
          />
        )}
      </td>
    </tr>
  );
}

// Each finding sits directly above the first changed row at or after its start line.
function groupFindings(hunks: Hunk[], findings: Finding[]): Map<number, Finding[]> {
  const byLine = new Map<number, Finding[]>();
  const lines = hunks.flatMap((h) => h.rows.map((r) => r.newLine)).filter((n): n is number => n !== null);
  for (const f of findings) {
    if (f.dismissed) continue;
    const anchor = lines.find((n) => n >= f.start_line) ?? lines[lines.length - 1];
    if (anchor === undefined) continue;
    byLine.set(anchor, [...(byLine.get(anchor) ?? []), f]);
  }
  return byLine;
}

function AnnotationRow({
  line,
  annotations,
  colSpan,
  offset = 0,
}: {
  line: number | null;
  annotations?: Annotations;
  colSpan: number;
  offset?: number;
}) {
  const items = line !== null ? annotations?.byLine.get(line) : undefined;
  if (!items || !annotations) return null;
  return (
    <tr className="diff-annotation">
      {offset > 0 && <td colSpan={offset} className="bg-page/60 border-r border-line" />}
      <td colSpan={colSpan} className="p-0 font-sans whitespace-normal bg-surface">
        <div className="sticky left-0 max-w-3xl">
          {items.map((f) => (
            <FindingCallout
              key={f.id}
              finding={f}
              active={f.id === annotations.activeId}
              highlighted={annotations.highlighted}
              onJump={annotations.onJump}
              onClear={annotations.onClear}
            />
          ))}
        </div>
      </td>
    </tr>
  );
}

function UnifiedTable({
  hunks,
  language,
  highlightRange,
  annotations,
}: {
  hunks: Hunk[];
  language: string;
  highlightRange: LineRange;
  annotations?: Annotations;
}) {
  return (
    <table className="w-full border-collapse text-xs font-mono">
      <tbody>
        {hunks.map((hunk, h) => (
          <Fragment key={h}>
            {hunk.header && (
              <tr className="diff-line diff-hunk bg-link-soft text-subtle">
                <td className={`${GUTTER} bg-link-soft border-link-ring`} colSpan={2}>
                  ⋯
                </td>
                <td className="px-2 whitespace-pre">{hunk.header}</td>
              </tr>
            )}
            {hunk.rows.map((row, i) => (
              <Fragment key={i}>
                <AnnotationRow line={row.newLine} annotations={annotations} colSpan={1} offset={2} />
                <tr
                  data-new-line={row.newLine ?? undefined}
                  onMouseEnter={() => row.newLine !== null && annotations?.commenting?.onPointerEnter(row.newLine)}
                  className={`group diff-line ${ROW_STYLES[row.kind].row} ${highlightClass(row.newLine, highlightRange)} ${selectedClass(row.newLine, annotations)}`}
                >
                  <td className={`${GUTTER} ${ROW_STYLES[row.kind].gutter}`}>{row.oldLine ?? ''}</td>
                  <NewLineGutter
                    line={row.newLine}
                    className={`${GUTTER} ${ROW_STYLES[row.kind].gutter}`}
                    annotations={annotations}
                  />
                  <td className="px-2 whitespace-pre">
                    <CodeCell row={row} language={language} />
                  </td>
                </tr>
                <CommentRows line={row.newLine} annotations={annotations} colSpan={1} offset={2} />
              </Fragment>
            ))}
          </Fragment>
        ))}
      </tbody>
    </table>
  );
}

function SplitHalf({
  row,
  side,
  language,
  annotations,
}: {
  row: DiffRow | null;
  side: 'left' | 'right';
  language: string;
  annotations?: Annotations;
}) {
  if (!row) {
    return (
      <>
        <td className={`${GUTTER} bg-page/60`} />
        <td className="bg-page/60" />
      </>
    );
  }
  const styles = ROW_STYLES[row.kind];
  const number = side === 'left' ? row.oldLine : row.newLine;
  return (
    <>
      {side === 'right' ? (
        <NewLineGutter line={row.newLine} className={`${GUTTER} ${styles.gutter}`} annotations={annotations} />
      ) : (
        <td className={`${GUTTER} ${styles.gutter}`}>{number ?? ''}</td>
      )}
      <td className={`px-2 whitespace-pre w-1/2 ${styles.row}`}>
        <CodeCell row={row} language={language} />
      </td>
    </>
  );
}

function SplitTable({
  hunks,
  language,
  highlightRange,
  annotations,
}: {
  hunks: Hunk[];
  language: string;
  highlightRange: LineRange;
  annotations?: Annotations;
}) {
  return (
    <table className="w-full table-fixed border-collapse text-xs font-mono">
      {/* Fixed layout reads widths from the first row, which may be a spanning header or comment row. */}
      <colgroup>
        <col style={{ width: 50 }} />
        <col />
        <col style={{ width: 50 }} />
        <col />
      </colgroup>
      <tbody>
        {hunks.map((hunk, h) => (
          <Fragment key={h}>
            {hunk.header && (
              <tr className="diff-line diff-hunk bg-link-soft text-subtle">
                <td className={`${GUTTER} bg-link-soft border-link-ring`}>⋯</td>
                <td className="px-2 whitespace-pre" colSpan={3}>
                  {hunk.header}
                </td>
              </tr>
            )}
            {toSplitRows(hunk.rows).map((pair, i) => (
              <Fragment key={i}>
                <AnnotationRow line={pair.right?.newLine ?? null} annotations={annotations} colSpan={1} offset={3} />
                <tr
                  data-new-line={pair.right?.newLine ?? undefined}
                  onMouseEnter={() =>
                    pair.right?.newLine != null && annotations?.commenting?.onPointerEnter(pair.right.newLine)
                  }
                  className={`group diff-line ${highlightClass(pair.right?.newLine ?? null, highlightRange)} ${selectedClass(pair.right?.newLine ?? null, annotations)}`}
                >
                  <SplitHalf row={pair.left} side="left" language={language} />
                  <SplitHalf row={pair.right} side="right" language={language} annotations={annotations} />
                </tr>
                <CommentRows line={pair.right?.newLine ?? null} annotations={annotations} colSpan={1} offset={3} />
              </Fragment>
            ))}
          </Fragment>
        ))}
      </tbody>
    </table>
  );
}

export function DiffLines({
  diff,
  path,
  mode = 'unified',
  highlightRange = null,
  findings = [],
  activeFindingId = null,
  onJump = () => undefined,
  onClear = () => undefined,
  commenting,
}: {
  diff: string;
  path: string;
  mode?: ViewMode;
  highlightRange?: LineRange;
  findings?: Finding[];
  activeFindingId?: string | null;
  onJump?: (f: Finding) => void;
  onClear?: () => void;
  commenting?: Commenting;
}) {
  const language = languageFor(path);
  const hunks = useMemo(() => parseDiff(diff), [diff]);
  const annotations = useMemo<Annotations | undefined>(
    () =>
      findings.length || commenting
        ? {
            byLine: groupFindings(hunks, findings),
            activeId: activeFindingId,
            onJump,
            onClear,
            highlighted: highlightRange !== null,
            commenting,
          }
        : undefined,
    [hunks, findings, activeFindingId, onJump, onClear, highlightRange, commenting]
  );
  return (
    <div className="overflow-x-auto">
      {mode === 'split' ? (
        <SplitTable hunks={hunks} language={language} highlightRange={highlightRange} annotations={annotations} />
      ) : (
        <UnifiedTable hunks={hunks} language={language} highlightRange={highlightRange} annotations={annotations} />
      )}
    </div>
  );
}

function StatSquares({ additions, deletions }: { additions: number; deletions: number }) {
  const total = additions + deletions;
  const addSquares = total === 0 ? 0 : Math.round((additions / total) * 5);
  return (
    <span className="inline-flex gap-px" aria-hidden="true">
      {Array.from({ length: 5 }, (_, i) => (
        <span
          key={i}
          className={`w-2 h-2 ${
            total === 0 ? 'bg-line-strong' : i < addSquares ? 'bg-st-done-dot' : 'bg-st-attention-dot'
          }`}
        />
      ))}
    </span>
  );
}

const BUTTON = 'px-2 py-0.5 text-xs border border-line-strong rounded bg-page/60 hover:bg-white/5';

export function DiffViewer({ ticketId, file, focus: requestedFocus = null, findings = [] }: DiffViewerProps) {
  const [jump, setJump] = useState<DiffFocus | null>(null);
  const focus = jump ?? requestedFocus;
  const [diff, setDiff] = useState<FileDiff | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [mode, setMode] = useState<ViewMode>('unified');
  const [collapsed, setCollapsed] = useState(false);
  const [viewed, setViewed] = useState(false);
  const [showRationale, setShowRationale] = useState(false);
  const [copied, setCopied] = useState(false);
  const [highlightRange, setHighlightRange] = useState<LineRange>(null);
  const bodyRef = useRef<HTMLDivElement>(null);
  const commentsApi = useContext(ReviewCommentsContext);
  const [composer, setComposer] = useState<LineSpan | null>(null);
  const [drag, setDrag] = useState<{ anchor: number; current: number } | null>(null);

  // Releasing the mouse anywhere finishes a drag-selection and opens the composer.
  useEffect(() => {
    if (!drag) return;
    const finish = () => {
      setComposer({ start: Math.min(drag.anchor, drag.current), end: Math.max(drag.anchor, drag.current) });
      setDrag(null);
    };
    window.addEventListener('mouseup', finish);
    return () => window.removeEventListener('mouseup', finish);
  }, [drag]);

  const commenting = useMemo<Commenting | undefined>(() => {
    if (!commentsApi) return undefined;
    return {
      comments: commentsApi.comments.filter((c) => c.file_path === file.file_path),
      composer,
      selection: drag
        ? { start: Math.min(drag.anchor, drag.current), end: Math.max(drag.anchor, drag.current) }
        : composer,
      onPointerDown: (line, extend) => {
        if (extend && composer) {
          setComposer({ start: Math.min(composer.start, line), end: Math.max(composer.end, line) });
        } else {
          setComposer(null);
          setDrag({ anchor: line, current: line });
        }
      },
      onPointerEnter: (line) => setDrag((d) => (d ? { ...d, current: line } : d)),
      onSave: async (body) => {
        if (!composer) return;
        await commentsApi.add(file.file_path, composer.start, composer.end, body);
        setComposer(null);
      },
      onCancel: () => setComposer(null),
      onEdit: commentsApi.edit,
      onDelete: commentsApi.remove,
    };
  }, [commentsApi, composer, drag, file.file_path]);

  const load = useCallback(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    setDiff(null);
    apiClient
      .getFileDiff(ticketId, file.id)
      .then((result) => {
        if (!cancelled) setDiff(result);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Failed to load diff');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [ticketId, file.id]);

  useEffect(() => load(), [load]);

  useEffect(() => {
    setCollapsed(false);
    setViewed(false);
  }, [file.id]);

  useEffect(() => setJump(null), [requestedFocus]);

  useEffect(() => {
    if (focus) setCollapsed(false);
  }, [focus]);

  useEffect(() => {
    if (!focus || !diff || diff.diff === null || collapsed) return;
    const range = { start: focus.startLine, end: focus.endLine };
    const rows = bodyRef.current?.querySelectorAll<HTMLElement>('[data-new-line]');
    const target = Array.from(rows ?? []).find((row) => {
      const line = Number(row.dataset.newLine);
      return line >= range.start && line <= range.end;
    });
    const callout = focus.findingId
      ? bodyRef.current?.querySelector<HTMLElement>(`[data-testid="callout-${focus.findingId}"]`)
      : null;
    // Scroll to the explanation so the highlighted lines sit right beneath it.
    (callout ?? target)?.scrollIntoView?.({ block: callout ? 'start' : 'center' });
    setHighlightRange(range);
    if (focus.findingId) return;
    const timer = setTimeout(() => setHighlightRange(null), 2500);
    return () => clearTimeout(timer);
  }, [focus, diff, collapsed]);

  const copyPath = () => {
    void navigator.clipboard?.writeText(file.file_path).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    });
  };

  return (
    <div className="border border-line-strong rounded-md">
      <div className="sticky top-0 z-10 flex flex-wrap items-center gap-2 px-3 py-2 bg-page/60 border-b border-line-strong rounded-t-md">
        <button
          type="button"
          aria-label={collapsed ? 'Expand file' : 'Collapse file'}
          aria-expanded={!collapsed}
          onClick={() => setCollapsed((c) => !c)}
          className="text-muted w-4"
        >
          {collapsed ? '▸' : '▾'}
        </button>
        <span className="text-xs font-mono">
          <span className="text-st-done-fg">+{file.additions}</span>{' '}
          <span className="text-st-attention-fg">−{file.deletions}</span>
        </span>
        <StatSquares additions={file.additions} deletions={file.deletions} />
        <h4 className="font-mono text-sm font-semibold text-ink break-all">
          {file.previous_path ? `${file.previous_path} → ${file.file_path}` : file.file_path}
        </h4>
        <button type="button" onClick={copyPath} className={BUTTON} title="Copy file path">
          {copied ? 'Copied' : 'Copy path'}
        </button>
        <AnalysisBadges file={file} />
        {(file.rationale || file.role || file.contribution) && (
          <button
            type="button"
            aria-expanded={showRationale}
            onClick={() => setShowRationale((v) => !v)}
            className={BUTTON}
          >
            {showRationale ? 'Hide' : 'Why?'}
          </button>
        )}
        <span className="ml-auto flex items-center gap-4">
          <span className="inline-flex" role="group" aria-label="Diff view">
            {(['unified', 'split'] as const).map((value) => (
              <button
                key={value}
                type="button"
                aria-pressed={mode === value}
                onClick={() => setMode(value)}
                className={`${BUTTON} capitalize first:rounded-r-none last:rounded-l-none ${
                  mode === value ? '!bg-surface-raised font-semibold' : ''
                }`}
              >
                {value}
              </button>
            ))}
          </span>
          <label className="flex items-center gap-1 text-xs text-body">
            <input
              type="checkbox"
              checked={viewed}
              onChange={(e) => {
                setViewed(e.target.checked);
                setCollapsed(e.target.checked);
              }}
            />
            Viewed
          </label>
        </span>
      </div>

      {showRationale && <AnalysisRationale file={file} />}

      {!collapsed && (
        <div ref={bodyRef}>
          {loading && <p className="p-4 text-sm text-muted">Loading diff...</p>}

          {error && (
            <div className="m-4 bg-st-attention-bg border border-red-400/30 rounded p-4 text-sm text-st-attention-fg">
              <p>{error}</p>
              <button type="button" onClick={load} className="mt-2 underline">
                Retry
              </button>
            </div>
          )}

          {diff && diff.diff === null && (
            <p className="p-4 text-sm text-muted">No textual diff available</p>
          )}

          {diff && diff.diff !== null && (
            <>
              {diff.diff_truncated && (
                <p className="text-sm text-st-waiting-fg bg-st-waiting-bg border-b border-st-waiting-dot/40 p-2">
                  This diff was truncated because it is too large.
                </p>
              )}
              <DiffLines
                diff={diff.diff}
                path={file.file_path}
                mode={mode}
                highlightRange={highlightRange}
                findings={findings}
                commenting={commenting}
                onClear={() => setHighlightRange(null)}
                activeFindingId={focus?.findingId ?? null}
                onJump={(f) =>
                  setJump({ startLine: f.start_line, endLine: f.end_line, token: Date.now(), findingId: f.id })
                }
              />
            </>
          )}
        </div>
      )}
    </div>
  );
}
