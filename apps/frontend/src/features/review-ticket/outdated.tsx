// Results are outdated once the PR head moved after the run that produced them.
// Rows from before head tracking have no recorded head and are not flagged.
export function isOutdated(ranAtSha: string | null | undefined, headSha: string | null): boolean {
  return Boolean(ranAtSha && headSha && ranAtSha !== headSha);
}

export function OutdatedNotice({ what }: { what: string }) {
  return (
    <p role="status" className="text-sm rounded border border-st-waiting-dot/40 bg-st-waiting-bg text-st-waiting-fg px-3 py-2">
      The PR changed after this {what} ran. Re-run it to cover the latest commits.
    </p>
  );
}
