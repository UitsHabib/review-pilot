import { PRCommit } from '../../types/api';

export function CommitList({ commits }: { commits: PRCommit[] }) {
  if (commits.length === 0) {
    return <p className="text-sm text-muted">No commits.</p>;
  }

  return (
    <ul className="divide-y divide-line border border-line rounded">
      {commits.map((commit) => (
        <li key={commit.id} className="p-3 text-sm">
          <p className="text-ink font-medium whitespace-pre-line">
            {commit.message.split('\n')[0]}
          </p>
          <p className="text-muted">
            <code>{commit.sha.slice(0, 7)}</code> • {commit.author}
          </p>
        </li>
      ))}
    </ul>
  );
}
