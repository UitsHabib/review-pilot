import { useState } from 'react';
import { AIProvidersDialog } from '../features/review-ticket/AIProvidersDialog';

function LogoMark() {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" className="h-[22px] w-[22px]" aria-hidden>
      <defs>
        <linearGradient id="rp-logo-top" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#f7ce7c" />
          <stop offset="1" stopColor="#dc9f41" />
        </linearGradient>
        <linearGradient id="rp-logo-right" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#96bfff" />
          <stop offset="1" stopColor="#5b84da" />
        </linearGradient>
        <linearGradient id="rp-logo-bottom" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#93d9a7" />
          <stop offset="1" stopColor="#4fa978" />
        </linearGradient>
        <linearGradient id="rp-logo-left" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#b184cf" />
          <stop offset="1" stopColor="#d79dbe" />
        </linearGradient>
      </defs>
      <path d="M12 12 9.5 9.5 12 2.2 14.5 9.5Z" fill="url(#rp-logo-top)" />
      <path d="M12 12 14.5 9.5 21.8 12 14.5 14.5Z" fill="url(#rp-logo-right)" />
      <path d="M12 12 14.5 14.5 12 21.8 9.5 14.5Z" fill="url(#rp-logo-bottom)" />
      <path d="M12 12 9.5 14.5 2.2 12 9.5 9.5Z" fill="url(#rp-logo-left)" />
      <path d="M12 10.35 13.65 12 12 13.65 10.35 12Z" fill="#111814" />
      <circle cx="12" cy="12" r="0.95" fill="#f0bc5e" />
    </svg>
  );
}

export function Header() {
  const [providersOpen, setProvidersOpen] = useState(false);
  return (
    <header className="sticky top-0 z-30 border-b border-line bg-surface/65 backdrop-blur-xl">
      <div className="mx-auto flex h-14 max-w-[1920px] items-center gap-2.5 px-4 sm:h-[60px] sm:px-6">
        <LogoMark />
        <span className="text-[15px] font-semibold tracking-tight text-ink">ReviewPilot</span>
        <span className="hidden text-[13px] text-muted sm:inline">AI-assisted GitHub PR review</span>
        <button
          type="button"
          onClick={() => setProvidersOpen(true)}
          className="ml-auto min-h-8 rounded-control border border-line-strong bg-surface/70 px-3 text-[13px] font-semibold text-body hover:bg-surface/5 hover:text-ink"
        >
          AI providers
        </button>
      </div>
      {providersOpen && <AIProvidersDialog onClose={() => setProvidersOpen(false)} />}
    </header>
  );
}
