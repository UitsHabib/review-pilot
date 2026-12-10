import { useCallback, useEffect, useState } from 'react';
import hljs from 'highlight.js/lib/common';
import 'highlight.js/styles/github.css';
import { apiClient } from '../../services/api';
import { ChangedFile, FileDiff } from '../../types/api';

interface DiffViewerProps {
  ticketId: string;
  file: ChangedFile;
}

function languageFor(path: string): string {
  const extension = path.split('.').pop()?.toLowerCase() ?? '';
  return hljs.getLanguage(extension) ? extension : 'plaintext';
}

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

function lineKind(line: string): 'hunk' | 'add' | 'del' | 'meta' | 'ctx' {
  if (line.startsWith('@@')) return 'hunk';
  if (line.startsWith('+')) return 'add';
  if (line.startsWith('-')) return 'del';
  if (line.startsWith('\\')) return 'meta';
  return 'ctx';
}

const LINE_STYLES = {
  hunk: 'diff-hunk bg-blue-50 text-blue-800',
  add: 'diff-add bg-green-50',
  del: 'diff-del bg-red-50',
  meta: 'diff-meta text-slate-500 italic',
  ctx: 'diff-ctx',
};

export function DiffLines({ diff, path }: { diff: string; path: string }) {
  const language = languageFor(path);

  return (
    <pre className="text-xs font-mono overflow-x-auto border border-slate-200 rounded">
      {diff.split('\n').map((line, index) => {
        const kind = lineKind(line);
        const code = kind === 'hunk' || kind === 'meta' ? line : line.slice(1);
        const prefix = kind === 'hunk' || kind === 'meta' ? '' : line.charAt(0);
        const html =
          kind === 'hunk' || kind === 'meta'
            ? escapeHtml(code)
            : hljs.highlight(code, { language, ignoreIllegals: true }).value;

        return (
          <div key={index} className={`diff-line ${LINE_STYLES[kind]} px-2 whitespace-pre`}>
            <span className="select-none text-slate-400">{prefix || ' '}</span>
            <code dangerouslySetInnerHTML={{ __html: html }} />
          </div>
        );
      })}
    </pre>
  );
}

export function DiffViewer({ ticketId, file }: DiffViewerProps) {
  const [diff, setDiff] = useState<FileDiff | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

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

  return (
    <div className="space-y-2">
      <h4 className="font-mono text-sm text-slate-900">{file.file_path}</h4>

      {loading && <p className="text-sm text-slate-600">Loading diff...</p>}

      {error && (
        <div className="bg-red-50 border border-red-200 rounded p-3 text-sm text-red-700">
          <p>{error}</p>
          <button type="button" onClick={load} className="mt-2 underline">
            Retry
          </button>
        </div>
      )}

      {diff && diff.diff === null && (
        <p className="text-sm text-slate-600">No textual diff available</p>
      )}

      {diff && diff.diff !== null && (
        <>
          {diff.diff_truncated && (
            <p className="text-sm text-yellow-800 bg-yellow-50 border border-yellow-200 rounded p-2">
              This diff was truncated because it is too large.
            </p>
          )}
          <DiffLines diff={diff.diff} path={file.file_path} />
        </>
      )}
    </div>
  );
}
