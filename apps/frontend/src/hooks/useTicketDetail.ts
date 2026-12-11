import { useEffect, useState } from 'react';
import useSWR from 'swr';
import { apiClient } from '../services/api';
import { ChangedFile, FileSort, ReviewTicketDetail } from '../types/api';
import { POLL_INTERVAL_MS, isIngesting } from './useReviewTickets';

export function isAnalyzing(ticket: ReviewTicketDetail): boolean {
  return (
    ticket.ingestion_status === 'completed' &&
    (ticket.analysis_status === 'pending' || ticket.analysis_status === 'running')
  );
}

export function isUnderstanding(ticket: ReviewTicketDetail): boolean {
  return (
    ticket.ingestion_status === 'completed' &&
    (ticket.understanding_status === 'pending' || ticket.understanding_status === 'running')
  );
}

export function isFindingRunning(ticket: ReviewTicketDetail): boolean {
  return (
    ticket.ingestion_status === 'completed' &&
    (ticket.findings_status === 'pending' || ticket.findings_status === 'running')
  );
}

export function useTicketDetail(ticketId: string, sort: FileSort = 'path') {
  const ticketKey = `/review-tickets/${ticketId}`;
  const [pollMs, setPollMs] = useState(0);
  const {
    data: ticket,
    error,
    isLoading,
    mutate,
  } = useSWR<ReviewTicketDetail>(ticketKey, () => apiClient.getReviewTicket(ticketId), {
    revalidateOnFocus: false,
    dedupingInterval: 1000,
    refreshInterval: pollMs,
  });

  // SWR only starts polling when the interval value changes, so track it as state.
  useEffect(() => {
    const active =
      ticket &&
      (isIngesting(ticket.ingestion_status) || isAnalyzing(ticket) || isUnderstanding(ticket) || isFindingRunning(ticket));
    setPollMs(active ? POLL_INTERVAL_MS : 0);
  }, [ticket]);

  // Status and sort are part of the key so files reload when ingestion or analysis
  // finishes and when the sort changes; they also refresh while analysis is running.
  const analyzing = ticket ? isAnalyzing(ticket) || isUnderstanding(ticket) : false;
  const { data: files } = useSWR<ChangedFile[]>(
    ticket ? [`${ticketKey}/files`, ticket.ingestion_status, ticket.analysis_status, ticket.understanding_status, sort] : null,
    () => apiClient.getTicketFiles(ticketId, sort),
    {
      revalidateOnFocus: false,
      keepPreviousData: true,
      refreshInterval: analyzing ? POLL_INTERVAL_MS : 0,
    }
  );

  return { ticket, files: files ?? [], error, isLoading, mutate };
}
