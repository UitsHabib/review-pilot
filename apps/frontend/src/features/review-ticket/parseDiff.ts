export type RowKind = 'add' | 'del' | 'ctx' | 'meta';

export interface DiffRow {
  kind: RowKind;
  text: string;
  oldLine: number | null;
  newLine: number | null;
  // Changed span within `text` for paired del/add lines (word-level highlight).
  change?: [number, number];
}

export interface Hunk {
  header: string;
  rows: DiffRow[];
}

export interface SplitRow {
  left: DiffRow | null;
  right: DiffRow | null;
}

const HUNK_RE = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/;

function changedSpan(a: string, b: string): [[number, number], [number, number]] {
  let start = 0;
  const max = Math.min(a.length, b.length);
  while (start < max && a[start] === b[start]) start++;
  let endA = a.length;
  let endB = b.length;
  while (endA > start && endB > start && a[endA - 1] === b[endB - 1]) {
    endA--;
    endB--;
  }
  return [
    [start, endA],
    [start, endB],
  ];
}

function markWordChanges(rows: DiffRow[]): void {
  let i = 0;
  while (i < rows.length) {
    if (rows[i].kind !== 'del') {
      i++;
      continue;
    }
    const delStart = i;
    while (i < rows.length && rows[i].kind === 'del') i++;
    const addStart = i;
    while (i < rows.length && rows[i].kind === 'add') i++;
    const pairs = Math.min(addStart - delStart, i - addStart);
    for (let k = 0; k < pairs; k++) {
      const del = rows[delStart + k];
      const add = rows[addStart + k];
      const [delSpan, addSpan] = changedSpan(del.text, add.text);
      // Skip pairs that share nothing; whole-line colour already says it all.
      if (delSpan[0] === 0 && delSpan[1] === del.text.length && addSpan[1] === add.text.length) {
        continue;
      }
      del.change = delSpan;
      add.change = addSpan;
    }
  }
}

export function parseDiff(diff: string): Hunk[] {
  const hunks: Hunk[] = [];
  let current: Hunk | null = null;
  let oldLine = 0;
  let newLine = 0;

  for (const line of diff.split('\n')) {
    const match = HUNK_RE.exec(line);
    if (match) {
      current = { header: line, rows: [] };
      hunks.push(current);
      oldLine = Number(match[1]);
      newLine = Number(match[2]);
      continue;
    }
    if (!current) {
      current = { header: '', rows: [] };
      hunks.push(current);
    }
    if (line.startsWith('\\')) {
      current.rows.push({ kind: 'meta', text: line, oldLine: null, newLine: null });
    } else if (line.startsWith('+')) {
      current.rows.push({ kind: 'add', text: line.slice(1), oldLine: null, newLine: newLine++ });
    } else if (line.startsWith('-')) {
      current.rows.push({ kind: 'del', text: line.slice(1), oldLine: oldLine++, newLine: null });
    } else {
      current.rows.push({
        kind: 'ctx',
        text: line.slice(1),
        oldLine: oldLine++,
        newLine: newLine++,
      });
    }
  }

  // A trailing newline in the patch yields one empty context row; drop it.
  const last = hunks[hunks.length - 1];
  const tail = last?.rows[last.rows.length - 1];
  if (tail && tail.kind === 'ctx' && tail.text === '' && diff.endsWith('\n')) last.rows.pop();

  hunks.forEach((hunk) => markWordChanges(hunk.rows));
  return hunks;
}

export function toSplitRows(rows: DiffRow[]): SplitRow[] {
  const result: SplitRow[] = [];
  let i = 0;
  while (i < rows.length) {
    const row = rows[i];
    if (row.kind === 'ctx' || row.kind === 'meta') {
      result.push({ left: row, right: row });
      i++;
      continue;
    }
    const dels: DiffRow[] = [];
    const adds: DiffRow[] = [];
    while (i < rows.length && rows[i].kind === 'del') dels.push(rows[i++]);
    while (i < rows.length && rows[i].kind === 'add') adds.push(rows[i++]);
    const count = Math.max(dels.length, adds.length);
    for (let k = 0; k < count; k++) {
      result.push({ left: dels[k] ?? null, right: adds[k] ?? null });
    }
  }
  return result;
}
