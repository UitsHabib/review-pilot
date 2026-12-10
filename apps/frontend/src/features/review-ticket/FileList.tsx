import { ChangedFile, ChangeType } from '../../types/api';

const BADGE_STYLES: Record<ChangeType, string> = {
  added: 'bg-green-100 text-green-800',
  modified: 'bg-yellow-100 text-yellow-800',
  removed: 'bg-red-100 text-red-800',
  renamed: 'bg-blue-100 text-blue-800',
};

interface FileListProps {
  files: ChangedFile[];
  selectedId: string | null;
  onSelect: (file: ChangedFile) => void;
}

export function FileList({ files, selectedId, onSelect }: FileListProps) {
  if (files.length === 0) {
    return <p className="text-sm text-slate-600">No changed files.</p>;
  }

  return (
    <ul className="divide-y divide-slate-200 border border-slate-200 rounded">
      {files.map((file) => (
        <li key={file.id}>
          <button
            type="button"
            onClick={() => onSelect(file)}
            className={`w-full flex items-center justify-between gap-3 p-3 text-left text-sm hover:bg-slate-50 ${
              file.id === selectedId ? 'bg-slate-100' : ''
            }`}
          >
            <span className="flex items-center gap-2 min-w-0">
              <span
                className={`px-2 py-0.5 rounded-full text-xs font-medium ${BADGE_STYLES[file.change_type]}`}
              >
                {file.change_type}
              </span>
              <span className="truncate font-mono text-slate-900">
                {file.previous_path ? `${file.previous_path} → ${file.file_path}` : file.file_path}
              </span>
            </span>
            <span className="font-mono shrink-0">
              <span className="text-green-700">+{file.additions}</span>{' '}
              <span className="text-red-700">-{file.deletions}</span>
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}
