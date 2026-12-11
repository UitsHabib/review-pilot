import { describe, it, expect } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { UsagePanel, usageSummary } from '../features/review-ticket/usage';
import { AIUsage, AIUsageCall } from '../types/api';

const totals = { calls: 0, cost_usd: null, aic: null, premium_requests: null, input_tokens: null, output_tokens: null };

function call(overrides: Partial<AIUsageCall>): AIUsageCall {
  return {
    id: 1,
    stage: 'file',
    label: 'a.py',
    provider: 'claude',
    model: 'claude-haiku',
    cost_usd: 0.1,
    aic: null,
    premium_requests: null,
    input_tokens: 10,
    output_tokens: 5,
    cache_read_tokens: null,
    cache_write_tokens: null,
    source: 'native',
    created_at: '2026-12-11T10:00:00Z',
    ...overrides,
  };
}

const USAGE: AIUsage = {
  claude: { ...totals, calls: 1, cost_usd: 0.1, input_tokens: 10, output_tokens: 5 },
  copilot: { ...totals, calls: 1, aic: 2.5, premium_requests: 1 },
  incomplete: true,
  calls: [
    call({}),
    call({ id: 2, stage: 'understanding', label: 'intent', provider: 'copilot', model: 'gpt-5', cost_usd: null, aic: 2.5, source: 'partial' }),
  ],
};

describe('UsagePanel', () => {
  it('summarises each provider in its own unit without combining them', () => {
    expect(usageSummary(USAGE)).toBe('Claude $0.1000 · Copilot 2.50 AIC');
  });

  it('lists every call with its cost once expanded', () => {
    render(<UsagePanel usage={USAGE} />);
    expect(screen.queryByRole('table')).toBeNull();
    expect(screen.getByText('incomplete')).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: /AI usage/ }));
    expect(screen.getAllByRole('row')).toHaveLength(3);
    expect(screen.getByText('$0.1000', { selector: 'td' })).toBeTruthy();
    expect(screen.getByText('2.50 AIC', { selector: 'td' })).toBeTruthy();
  });

  it('renders nothing before any call is recorded', () => {
    const { container } = render(<UsagePanel usage={{ ...USAGE, calls: [] }} />);
    expect(container.firstChild).toBeNull();
  });
});
