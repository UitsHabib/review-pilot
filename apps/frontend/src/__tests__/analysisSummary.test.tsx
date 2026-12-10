import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { AnalysisSummary, parseSummary, splitSentences } from '../features/review-ticket/analysis';

describe('AnalysisSummary', () => {
  it('splits an overview from bullet lines', () => {
    expect(parseSummary('Does X.\n- one\n- two')).toEqual({
      overview: 'Does X.',
      bullets: ['one', 'two'],
    });
  });

  it('renders plain legacy paragraphs without bullets', () => {
    render(<AnalysisSummary summary="Just a paragraph." areas={null} />);
    expect(screen.getByText('Just a paragraph.')).toBeDefined();
    expect(screen.queryByLabelText('Key changes')).toBeNull();
  });

  it('renders bullets and area chips', () => {
    render(<AnalysisSummary summary={'Does X.\n- one'} areas={['Billing']} />);
    expect(screen.getByLabelText('Key changes').textContent).toContain('one');
    expect(screen.getByText('Billing')).toBeDefined();
  });
});

describe('splitSentences', () => {
  it('breaks a rationale into sentences', () => {
    expect(splitSentences('Touches auth. Weak tests! Ok')).toEqual([
      'Touches auth.',
      'Weak tests!',
      'Ok',
    ]);
  });
});
