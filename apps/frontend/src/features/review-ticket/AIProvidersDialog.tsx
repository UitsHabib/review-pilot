import { FormEvent, useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { useAIProviders } from '../../hooks/useAIProviders';
import { ApiError, apiClient } from '../../services/api';
import { AIProviderConfig, AIProviderInput, AIProviderKind, AIProviderTestResult } from '../../types/api';

const KIND_LABELS: Record<AIProviderKind, string> = {
  claude: 'Claude CLI (same flags as claude)',
  copilot: 'Copilot CLI (same flags as copilot)',
  custom: 'Other CLI (runs the command as typed)',
};

const INPUT =
  'min-h-10 w-full rounded-control border border-line-strong bg-page/70 px-3 py-1.5 text-sm text-ink placeholder:text-subtle focus:border-link/70';
const PRIMARY =
  'min-h-9 rounded-control bg-brand px-3 py-1.5 text-sm font-semibold text-brand-ink hover:bg-brand-hover disabled:opacity-45';
const SECONDARY =
  'min-h-9 rounded-control border border-line-strong bg-surface/80 px-3 py-1.5 text-sm text-body hover:bg-white/[0.06] hover:text-ink';

function parseEnv(text: string): Record<string, string> {
  const env: Record<string, string> = {};
  for (const line of text.split('\n')) {
    const index = line.indexOf('=');
    if (index > 0) env[line.slice(0, index).trim()] = line.slice(index + 1).trim();
  }
  return env;
}

const formatEnv = (env: Record<string, string>) =>
  Object.entries(env)
    .map(([k, v]) => `${k}=${v}`)
    .join('\n');

function ProviderForm({
  initial,
  onSaved,
  onCancel,
}: {
  initial: AIProviderConfig | null;
  onSaved: () => void;
  onCancel: () => void;
}) {
  const [name, setName] = useState(initial?.name ?? '');
  const [kind, setKind] = useState<AIProviderKind>(initial?.kind ?? 'claude');
  const [command, setCommand] = useState(initial?.command ?? '');
  const [env, setEnv] = useState(formatEnv(initial?.env ?? {}));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const input: AIProviderInput = { name, kind, command, env: parseEnv(env) };
    try {
      if (initial) await apiClient.updateAiProvider(initial.key, input);
      else await apiClient.createAiProvider(input);
      onSaved();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not save the provider');
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-3 rounded-card border border-line p-3">
      <label className="block text-sm">
        <span className="mb-1 block font-medium">Name</span>
        <input className={INPUT} value={name} onChange={(e) => setName(e.target.value)} placeholder="Claude (personal)" required />
      </label>
      <label className="block text-sm">
        <span className="mb-1 block font-medium">Type</span>
        <select className={INPUT} value={kind} onChange={(e) => setKind(e.target.value as AIProviderKind)}>
          {(Object.keys(KIND_LABELS) as AIProviderKind[]).map((k) => (
            <option key={k} value={k}>
              {KIND_LABELS[k]}
            </option>
          ))}
        </select>
      </label>
      <label className="block text-sm">
        <span className="mb-1 block font-medium">Command</span>
        <input
          className={`${INPUT} font-mono`}
          value={command}
          onChange={(e) => setCommand(e.target.value)}
          placeholder={kind === 'custom' ? 'opencode run {prompt}' : 'claude-personal'}
          required
        />
        <span className="mt-1 block text-xs text-muted">
          {kind === 'custom'
            ? 'Use {prompt} where the prompt goes; without it the prompt is sent on stdin. Output is read from stdout.'
            : 'How you start the CLI, e.g. an alias-free binary name or full path. Review flags are added for you.'}
        </span>
      </label>
      <label className="block text-sm">
        <span className="mb-1 block font-medium">Environment variables (optional)</span>
        <textarea
          className={`${INPUT} font-mono`}
          rows={3}
          value={env}
          onChange={(e) => setEnv(e.target.value)}
          placeholder="CLAUDE_CONFIG_DIR=/Users/me/.claude-personal"
        />
      </label>
      {error && <p className="text-sm text-st-attention-fg">{error}</p>}
      <div className="flex gap-2">
        <button type="submit" disabled={busy} className={PRIMARY}>
          {initial ? 'Save' : 'Add provider'}
        </button>
        <button type="button" onClick={onCancel} className={SECONDARY}>
          Cancel
        </button>
      </div>
    </form>
  );
}

export function AIProvidersDialog({ onClose }: { onClose: () => void }) {
  const { providers, refresh } = useAIProviders();
  const [editing, setEditing] = useState<AIProviderConfig | 'new' | null>(null);
  const [results, setResults] = useState<Record<string, AIProviderTestResult | 'running'>>({});
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [onClose]);

  const test = async (key: string) => {
    setResults((r) => ({ ...r, [key]: 'running' }));
    try {
      const result = await apiClient.testAiProvider(key);
      setResults((r) => ({ ...r, [key]: result }));
    } catch (err) {
      setResults((r) => ({ ...r, [key]: { ok: false, output: null, error: err instanceof Error ? err.message : 'Test failed' } }));
    }
  };

  const remove = async (key: string) => {
    setError(null);
    try {
      await apiClient.deleteAiProvider(key);
      await refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not delete the provider');
    }
  };

  const saved = async () => {
    setEditing(null);
    await refresh();
  };

  return createPortal(
    <div
      className="fixed inset-0 z-[100] flex items-center justify-center bg-black/60 p-4 backdrop-blur-sm"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="AI providers"
        className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-panel border border-line bg-surface p-6 shadow-2xl"
      >
        <div className="mb-4 flex items-start justify-between">
          <div>
            <h2 className="text-lg font-semibold text-ink">AI providers</h2>
            <p className="text-sm text-muted">Choose how each AI CLI is launched on this machine.</p>
          </div>
          <button type="button" onClick={onClose} className={SECONDARY}>
            Close
          </button>
        </div>
        <ul className="space-y-2">
          {providers.map((p) => {
            const result = results[p.key];
            return (
              <li key={p.key} className="rounded-card border border-line p-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-medium text-ink">{p.name}</span>
                  <span className="rounded border border-line px-1 text-xs text-muted">{p.builtin ? 'built-in' : p.kind}</span>
                  <span className={`text-xs ${p.available ? 'text-st-done-fg' : 'text-st-attention-fg'}`}>
                    {p.available ? 'found' : 'not found on PATH'}
                  </span>
                  <span className="ml-auto flex gap-2">
                    <button type="button" onClick={() => test(p.key)} className={SECONDARY} aria-label={`Test ${p.name}`}>
                      Test
                    </button>
                    {!p.builtin && (
                      <>
                        <button type="button" onClick={() => setEditing(p)} className={SECONDARY} aria-label={`Edit ${p.name}`}>
                          Edit
                        </button>
                        <button type="button" onClick={() => remove(p.key)} className={SECONDARY} aria-label={`Remove ${p.name}`}>
                          Remove
                        </button>
                      </>
                    )}
                  </span>
                </div>
                <p className="mt-1 truncate font-mono text-xs text-muted">{p.command}</p>
                {result === 'running' && <p className="mt-1 text-xs text-muted">Testing…</p>}
                {result && result !== 'running' && (
                  <p className={`mt-1 text-xs ${result.ok ? 'text-st-done-fg' : 'text-st-attention-fg'}`}>
                    {result.ok ? `Works — replied: ${result.output}` : `Failed: ${result.error}`}
                  </p>
                )}
              </li>
            );
          })}
        </ul>
        {error && <p className="mt-2 text-sm text-st-attention-fg">{error}</p>}
        <div className="mt-4">
          {editing ? (
            <ProviderForm initial={editing === 'new' ? null : editing} onSaved={saved} onCancel={() => setEditing(null)} />
          ) : (
            <button type="button" onClick={() => setEditing('new')} className={PRIMARY}>
              Add provider
            </button>
          )}
        </div>
      </div>
    </div>,
    document.body
  );
}
