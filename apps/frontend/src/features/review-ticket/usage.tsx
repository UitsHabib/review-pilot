import { useState } from 'react';
import { AIUsage, AIUsageCall, AIUsageTotals } from '../../types/api';

const STAGE_LABELS: Record<AIUsageCall['stage'], string> = {
  summary: 'Summary',
  file: 'File analysis',
  understanding: 'Understanding',
  review: 'Review',
};

const NOT_REPORTED = '—';

export function formatUsd(value: number | null): string {
  if (value === null) return NOT_REPORTED;
  return `$${value.toFixed(value < 1 ? 4 : 2)}`;
}

export function formatAic(value: number | null): string {
  return value === null ? NOT_REPORTED : `${value.toFixed(2)} AIC`;
}

const tokens = (value: number | null) => (value === null ? NOT_REPORTED : value.toLocaleString());

// Claude reports USD and Copilot reports AIC; they are never combined.
export function usageSummary(usage: Pick<AIUsage, 'claude' | 'copilot'>): string {
  const parts: string[] = [];
  if (usage.claude.calls > 0) parts.push(`Claude ${formatUsd(usage.claude.cost_usd)}`);
  if (usage.copilot.calls > 0) parts.push(`Copilot ${formatAic(usage.copilot.aic)}`);
  return parts.join(' · ');
}

function Totals({ name, totals, unit }: { name: string; totals: AIUsageTotals; unit: 'usd' | 'aic' }) {
  return (
    <p className="text-sm text-slate-800">
      <span className="font-medium">{name}:</span>{' '}
      {unit === 'usd' ? formatUsd(totals.cost_usd) : formatAic(totals.aic)}
      {unit === 'aic' && totals.premium_requests !== null && ` · ${totals.premium_requests} premium requests`}
      {' · '}
      {totals.calls} {totals.calls === 1 ? 'call' : 'calls'}
      {' · '}
      {tokens(totals.input_tokens)} in / {tokens(totals.output_tokens)} out tokens
    </p>
  );
}

function CallRow({ call }: { call: AIUsageCall }) {
  const cost = call.provider === 'claude' ? formatUsd(call.cost_usd) : formatAic(call.aic);
  return (
    <tr className="border-t border-slate-200">
      <td className="py-1 pr-3">
        {STAGE_LABELS[call.stage]}
        {call.label && <span className="text-slate-600"> · {call.label}</span>}
        {call.source !== 'native' && (
          <span className="ml-2 rounded border border-slate-300 px-1 text-xs text-slate-600">
            {call.source}
          </span>
        )}
      </td>
      <td className="py-1 pr-3 capitalize">{call.provider}</td>
      <td className="py-1 pr-3 font-mono text-xs">{call.model ?? NOT_REPORTED}</td>
      <td className="py-1 pr-3 text-right">{cost}</td>
      <td className="py-1 pr-3 text-right">{tokens(call.input_tokens)}</td>
      <td className="py-1 text-right">{tokens(call.output_tokens)}</td>
    </tr>
  );
}

export function UsagePanel({ usage }: { usage: AIUsage | undefined }) {
  const [open, setOpen] = useState(false);
  if (!usage || usage.calls.length === 0) return null;

  return (
    <section aria-label="AI usage" className="rounded-lg border border-slate-200">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center gap-3 px-4 py-2 text-left text-sm"
      >
        <span className="font-semibold text-slate-900">AI usage</span>
        <span className="flex-1 truncate text-slate-700">{usageSummary(usage)}</span>
        {usage.incomplete && (
          <span className="rounded border border-slate-300 px-1 text-xs text-slate-600">incomplete</span>
        )}
        <span aria-hidden>{open ? '▴' : '▾'}</span>
      </button>
      {open && (
        <div className="space-y-3 border-t border-slate-200 px-4 py-3">
          {usage.claude.calls > 0 && <Totals name="Claude" totals={usage.claude} unit="usd" />}
          {usage.copilot.calls > 0 && <Totals name="Copilot" totals={usage.copilot} unit="aic" />}
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm text-slate-800">
              <thead>
                <tr className="text-xs text-slate-600">
                  <th className="pb-1 pr-3 font-medium">Call</th>
                  <th className="pb-1 pr-3 font-medium">Provider</th>
                  <th className="pb-1 pr-3 font-medium">Model</th>
                  <th className="pb-1 pr-3 text-right font-medium">Cost</th>
                  <th className="pb-1 pr-3 text-right font-medium">In tokens</th>
                  <th className="pb-1 text-right font-medium">Out tokens</th>
                </tr>
              </thead>
              <tbody>
                {usage.calls.map((call) => (
                  <CallRow key={call.id} call={call} />
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-xs text-slate-600">
            Native units only: Claude reports USD, Copilot reports AIC. They are never combined. — means not
            reported.
          </p>
        </div>
      )}
    </section>
  );
}
