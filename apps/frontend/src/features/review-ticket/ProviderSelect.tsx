import { useAIProviders } from '../../hooks/useAIProviders';

interface Props {
  label: string;
  value: string;
  onChange: (value: string) => void;
  className?: string;
}

export function ProviderSelect({ label, value, onChange, className }: Props) {
  const { providers } = useAIProviders();
  return (
    <select
      aria-label={label}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className={className ?? 'text-sm border border-slate-300 rounded px-2 py-1 bg-white'}
    >
      {providers.map((p) => (
        <option key={p.key} value={p.key}>
          {p.name}
        </option>
      ))}
    </select>
  );
}
