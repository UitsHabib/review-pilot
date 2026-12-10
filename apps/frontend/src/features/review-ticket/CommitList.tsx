import { PRCommit } from '../../types/api';

export function CommitList({ commits }: { commits: PRCommit[] }) {
  if (commits.length === 0) {
    return <p className="text-sm text-slate-600">No commits.</p>;
  }

  return (
    <ul className="divide-y divide-slate-200 border border-slate-200 rounded">
      {commits.map((commit) => (
        <li key={commit.id} className="p-3 text-sm">
          <p className="text-slate-900 font-medium whitespace-pre-line">
            {commit.message.split('\n')[0]}
          </p>
          <p className="text-slate-600">
            <code>{commit.sha.slice(0, 7)}</code> • {commit.author}
          </p>
        </li>
      ))}
    </ul>
  );
}
