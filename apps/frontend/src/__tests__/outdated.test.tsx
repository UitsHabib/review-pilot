import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { OutdatedNotice, isOutdated } from '../features/review-ticket/outdated';

describe('isOutdated', () => {
  it('flags results from an older head', () => {
    expect(isOutdated('aaa', 'bbb')).toBe(true);
  });

  it('does not flag matching or unknown heads', () => {
    expect(isOutdated('aaa', 'aaa')).toBe(false);
    expect(isOutdated(null, 'bbb')).toBe(false);
    expect(isOutdated('aaa', null)).toBe(false);
  });
});

describe('OutdatedNotice', () => {
  it('names the stale result', () => {
    render(<OutdatedNotice what="review" />);
    expect(screen.getByRole('status').textContent).toContain('The PR changed after this review ran');
  });
});
