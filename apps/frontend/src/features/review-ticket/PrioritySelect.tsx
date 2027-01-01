import { useState } from 'react';
import { TicketPriority } from '../../types/api';

export const PRIORITIES: { value: TicketPriority; label: string }[] = [
  { value: 'P0', label: 'P0' },
  { value: 'P1', label: 'P1' },
  { value: 'P2', label: 'P2' },
  { value: 'P3', label: 'P3' },
  { value: 'P4', label: 'P4' },
];

const COLORS: Record<TicketPriority, string> = {
  P0: 'bg-st-attention-bg text-st-attention-fg',
  P1: 'bg-brand-soft text-brand',
  P2: 'bg-st-done-bg text-st-done-fg',
  P3: 'bg-link-soft text-link',
  P4: 'bg-white/5 text-body',
};

// Clicks don't bubble, so it works inside clickable cards.
export function PrioritySelect({
  value,
  onChange,
}: {
  value: TicketPriority;
  onChange: (priority: TicketPriority) => Promise<void>;
}) {
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);

  return (
    <select
      aria-label="Priority"
      value={value}
      disabled={saving}
      title={failed ? 'Could not save the priority' : undefined}
      onClick={(e) => e.stopPropagation()}
      onChange={async (e) => {
        setSaving(true);
        setFailed(false);
        try {
          await onChange(e.target.value as TicketPriority);
        } catch {
          setFailed(true);
        } finally {
          setSaving(false);
        }
      }}
      className={`min-h-8 cursor-pointer rounded-full border border-line-strong px-4 text-xs font-semibold ${COLORS[value]} ${
        failed ? 'ring-2 ring-st-attention-dot' : ''
      }`}
    >
      {PRIORITIES.map((p) => (
        <option key={p.value} value={p.value}>
          {p.label}
        </option>
      ))}
    </select>
  );
}
