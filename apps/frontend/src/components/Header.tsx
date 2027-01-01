import { useState } from 'react';
import { AIProvidersDialog } from '../features/review-ticket/AIProvidersDialog';

function LogoMark() {
  return (
    <svg width="32" height="32" viewBox="0 0 24 24" className="h-8 w-8 drop-shadow-[0_4px_12px_rgba(227,176,75,0.25)]" aria-hidden>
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
    <header className="sticky top-0 z-30 border-b border-line/80 bg-page/70 backdrop-blur-2xl">
      <div className="mx-auto flex h-16 max-w-[1600px] items-center gap-4 px-4 sm:px-8">
        <LogoMark />
        <div className="min-w-0">
          <div className="text-lg font-semibold leading-6 tracking-tight text-ink">ReviewPilot</div>
          <div className="hidden text-xs leading-4 text-muted sm:block">AI-assisted GitHub PR review</div>
        </div>
        <div className="ml-auto flex items-center gap-4">
          <span className="hidden items-center gap-2 rounded-full border border-line bg-surface/60 px-4 py-2 text-xs text-muted lg:inline-flex">
            <span className="h-2 w-2 rounded-full bg-st-done-dot shadow-[0_0_12px_rgba(111,203,138,0.7)]" aria-hidden />
            Local workspace
          </span>
          <button
            type="button"
            onClick={() => setProvidersOpen(true)}
            className="btn-secondary min-h-10 px-4"
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
              <path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M2 14h4M10 8h4M18 16h4" />
            </svg>
            AI providers
          </button>
        </div>
      </div>
      {providersOpen && <AIProvidersDialog onClose={() => setProvidersOpen(false)} />}
    </header>
  );
}
