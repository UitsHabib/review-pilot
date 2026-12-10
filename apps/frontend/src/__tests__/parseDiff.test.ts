import { describe, it, expect } from 'vitest';
import { parseDiff, toSplitRows } from '../features/review-ticket/parseDiff';

const PATCH = '@@ -10,3 +10,3 @@ fn\n keep\n-const a = 1;\n+const a = 2;\n tail\n';

describe('parseDiff', () => {
  it('tracks old and new line numbers per hunk', () => {
    const [hunk] = parseDiff(PATCH);
    expect(hunk.rows.map((r) => [r.kind, r.oldLine, r.newLine])).toEqual([
      ['ctx', 10, 10],
      ['del', 11, null],
      ['add', null, 11],
      ['ctx', 12, 12],
    ]);
  });

  it('marks the changed word span on paired lines', () => {
    const [hunk] = parseDiff(PATCH);
    expect(hunk.rows[1].change).toEqual([10, 11]);
    expect(hunk.rows[2].change).toEqual([10, 11]);
  });

  it('pairs deletions with additions for split view', () => {
    const [hunk] = parseDiff('@@ -1,2 +1,1 @@\n-a\n-b\n+c');
    const rows = toSplitRows(hunk.rows);
    expect(rows.map((r) => [r.left?.text ?? null, r.right?.text ?? null])).toEqual([
      ['a', 'c'],
      ['b', null],
    ]);
  });
});
