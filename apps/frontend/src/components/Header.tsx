import { useState } from 'react';
import { AIProvidersDialog } from '../features/review-ticket/AIProvidersDialog';

export function Header() {
  const [providersOpen, setProvidersOpen] = useState(false);
  return (
    <header className="border-b border-line bg-surface">
      <div className="mx-auto flex h-14 max-w-[1920px] items-center gap-2.5 px-4 sm:h-[60px] sm:px-6">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#3a4bdb" strokeWidth="2" strokeLinejoin="round" aria-hidden>
          <path d="M12 2 22 12 12 22 2 12Z" />
          <path d="M12 7.5 16.5 12 12 16.5 7.5 12Z" fill="#3a4bdb" />
        </svg>
        <span className="text-[15px] font-semibold tracking-tight text-ink">ReviewPilot</span>
        <span className="hidden text-[13px] text-muted sm:inline">AI-assisted GitHub PR review</span>
        <button
          type="button"
          onClick={() => setProvidersOpen(true)}
          className="ml-auto rounded-control border border-line bg-white px-3 py-1.5 text-[13px] text-body hover:bg-slate-100"
        >
          AI providers
        </button>
      </div>
      {providersOpen && <AIProvidersDialog onClose={() => setProvidersOpen(false)} />}
    </header>
  );
}
