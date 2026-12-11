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
  P0: 'bg-red-100 text-red-800',
  P1: 'bg-orange-100 text-orange-800',
  P2: 'bg-green-100 text-green-800',
  P3: 'bg-blue-100 text-blue-800',
  P4: 'bg-slate-100 text-slate-800',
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
      className={`rounded-full px-3 py-1 text-sm font-medium border-0 cursor-pointer ${COLORS[value]} ${failed ? 'ring-2 ring-red-500' : ''}`}
    >
      {PRIORITIES.map((p) => (
        <option key={p.value} value={p.value}>
          {p.label}
        </option>
      ))}
    </select>
  );
}
