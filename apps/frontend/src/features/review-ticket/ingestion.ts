import { ReviewTicket } from '../../types/api';

const ERROR_MESSAGES: Record<string, string> = {
  not_found: 'Pull request not found. Check the URL and your access to the repository.',
  auth: 'GitHub authentication failed. Run `gh auth login` and retry.',
  rate_limited: 'GitHub rate limit reached. Wait a few minutes and retry.',
  invalid_url: 'The pull request URL is not valid.',
  timeout: 'Fetching the pull request timed out.',
  start_failed: 'Could not start the import. Try again.',
  interrupted: 'The app closed before the import finished. Retry to fetch the PR.',
  legacy: 'This ticket was created before PR data was imported. Retry to fetch it.',
  unknown: 'Fetching the pull request failed unexpectedly.',
};

export function ingestionErrorMessage(code: string | null): string {
  return (code && ERROR_MESSAGES[code]) || ERROR_MESSAGES.unknown;
}

export function ingestionLabel(ticket: Pick<ReviewTicket, 'ingestion_status'>): string {
  switch (ticket.ingestion_status) {
    case 'pending':
      return 'Queued';
    case 'running':
      return 'Importing';
    case 'failed':
      return 'Import failed';
    default:
      return 'Imported';
  }
}
