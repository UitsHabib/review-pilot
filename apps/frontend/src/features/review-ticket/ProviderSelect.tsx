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
      className={
        className ??
        'min-h-10 rounded-control border border-line-strong bg-page/60 px-4 text-sm text-ink'
      }
    >
      {providers.map((p) => (
        <option key={p.key} value={p.key}>
          {p.name}
        </option>
      ))}
    </select>
  );
}
