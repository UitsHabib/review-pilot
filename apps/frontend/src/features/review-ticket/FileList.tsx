import { useMemo, useState } from 'react';
import { ChangedFile, ChangeType, FileSort } from '../../types/api';
import { AnalysisBadges } from './analysis';

const STATUS_MARK: Record<ChangeType, { symbol: string; style: string; label: string }> = {
  added: { symbol: '+', style: 'text-[#1a7f37]', label: 'added' },
  modified: { symbol: '●', style: 'text-[#9a6700]', label: 'modified' },
  removed: { symbol: '−', style: 'text-[#cf222e]', label: 'removed' },
  renamed: { symbol: '→', style: 'text-[#0969da]', label: 'renamed' },
};

interface FileListProps {
  files: ChangedFile[];
  selectedId: string | null;
  onSelect: (file: ChangedFile) => void;
  sort?: FileSort;
}

interface TreeNode {
  name: string;
  path: string;
  dirs: TreeNode[];
  files: ChangedFile[];
}

interface LevelProps {
  node: TreeNode;
  depth: number;
  collapsed: Set<string>;
  toggle: (path: string) => void;
  selectedId: string | null;
  onSelect: (file: ChangedFile) => void;
}

function baseName(path: string): string {
  return path.split('/').pop() ?? path;
}

// Directories sort before files; chains of single-child directories collapse into "a/b/c".
function sortAndCompact(node: TreeNode): TreeNode {
  node.dirs = node.dirs.map(sortAndCompact).sort((a, b) => a.name.localeCompare(b.name));
  node.files.sort((a, b) => baseName(a.file_path).localeCompare(baseName(b.file_path)));
  while (node.name && node.files.length === 0 && node.dirs.length === 1) {
    const child = node.dirs[0];
    node = { ...child, name: `${node.name}/${child.name}` };
  }
  return node;
}

function buildTree(files: ChangedFile[]): TreeNode {
  const root: TreeNode = { name: '', path: '', dirs: [], files: [] };
  for (const file of files) {
    const parts = file.file_path.split('/');
    let node = root;
    for (const part of parts.slice(0, -1)) {
      const path = node.path ? `${node.path}/${part}` : part;
      let next = node.dirs.find((d) => d.name === part);
      if (!next) {
        next = { name: part, path, dirs: [], files: [] };
        node.dirs.push(next);
      }
      node = next;
    }
    node.files.push(file);
  }
  return sortAndCompact(root);
}

function FileRow({
  file,
  depth,
  selected,
  onSelect,
  flat = false,
}: {
  file: ChangedFile;
  depth: number;
  selected: boolean;
  onSelect: (file: ChangedFile) => void;
  flat?: boolean;
}) {
  const mark = STATUS_MARK[file.change_type];
  return (
    <li>
      <button
        type="button"
        onClick={() => onSelect(file)}
        title={file.previous_path ? `${file.previous_path} → ${file.file_path}` : file.file_path}
        style={{ paddingLeft: `${depth * 14 + 8}px` }}
        className={`w-full flex items-center gap-2 py-1 pr-2 text-left text-sm hover:bg-slate-100 rounded ${
          selected ? 'bg-blue-50 font-semibold' : ''
        }`}
      >
        <span className={`w-4 text-center shrink-0 ${mark.style}`} role="img" aria-label={mark.label}>
          {mark.symbol}
        </span>
        <span className="truncate font-mono text-slate-900">
          {flat ? file.file_path : baseName(file.file_path)}
        </span>
        <span className="ml-auto">
          <AnalysisBadges file={file} />
        </span>
      </button>
    </li>
  );
}

function DirNode(props: LevelProps) {
  const { node, depth, collapsed, toggle } = props;
  const open = !collapsed.has(node.path);
  return (
    <li>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => toggle(node.path)}
        style={{ paddingLeft: `${depth * 14 + 8}px` }}
        className="w-full flex items-center gap-2 py-1 pr-2 text-left text-sm hover:bg-slate-100 rounded text-slate-700"
      >
        <span className="w-4 text-center shrink-0 text-slate-500">{open ? '▾' : '▸'}</span>
        <span className="truncate font-mono">{node.name}</span>
      </button>
      {open && <TreeLevel {...props} depth={depth + 1} />}
    </li>
  );
}

function TreeLevel(props: LevelProps) {
  const { node, depth, selectedId, onSelect } = props;
  return (
    <ul>
      {node.dirs.map((dir) => (
        <DirNode key={dir.path} {...props} node={dir} />
      ))}
      {node.files.map((file) => (
        <FileRow
          key={file.id}
          file={file}
          depth={depth}
          selected={file.id === selectedId}
          onSelect={onSelect}
        />
      ))}
    </ul>
  );
}

export function FileList({ files, selectedId, onSelect, sort = 'path' }: FileListProps) {
  const [query, setQuery] = useState('');
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());

  const needle = query.trim().toLowerCase();
  const visible = useMemo(
    () => (needle ? files.filter((f) => f.file_path.toLowerCase().includes(needle)) : files),
    [files, needle]
  );
  const tree = useMemo(() => buildTree(visible), [visible]);

  if (files.length === 0) {
    return <p className="text-sm text-slate-600">No changed files.</p>;
  }

  const toggle = (path: string) =>
    setCollapsed((prev) => {
      const next = new Set(prev);
      if (!next.delete(path)) next.add(path);
      return next;
    });

  return (
    <nav aria-label="Changed files" className="space-y-2">
      <input
        type="search"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="Filter changed files"
        aria-label="Filter changed files"
        className="w-full border border-slate-300 rounded px-2 py-1 text-sm"
      />
      {visible.length === 0 ? (
        <p className="text-sm text-slate-600">No matching files.</p>
      ) : sort !== 'path' ? (
        <ul aria-label={`Files sorted by ${sort}`}>
          {visible.map((file) => (
            <FileRow
              key={file.id}
              file={file}
              depth={0}
              flat
              selected={file.id === selectedId}
              onSelect={onSelect}
            />
          ))}
        </ul>
      ) : (
        <TreeLevel
          node={tree}
          depth={0}
          collapsed={needle ? new Set() : collapsed}
          toggle={toggle}
          selectedId={selectedId}
          onSelect={onSelect}
        />
      )}
    </nav>
  );
}
