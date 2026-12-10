import { useEffect } from 'react';
import useSWR from 'swr';
import { apiClient } from '../services/api';
import { ReviewTicket, IngestionStatus } from '../types/api';
import { useReview } from '../context/ReviewContext';

export const POLL_INTERVAL_MS = 3000;

export function isIngesting(status: IngestionStatus): boolean {
  return status === 'pending' || status === 'running';
}

export function listPollInterval(tickets: ReviewTicket[] | undefined): number {
  return tickets?.some((t) => isIngesting(t.ingestion_status)) ? POLL_INTERVAL_MS : 0;
}

export function useReviewTickets() {
  const { state, dispatch } = useReview();
  const { data, error, isLoading, mutate } = useSWR<ReviewTicket[]>(
    '/review-tickets',
    () => apiClient.listReviewTickets(),
    {
      revalidateOnFocus: false,
      revalidateOnReconnect: true,
      dedupingInterval: 1000,
      refreshInterval: listPollInterval,
      shouldRetryOnError: true,
    }
  );

  useEffect(() => {
    if (data) {
      dispatch({ type: 'UPDATE_TICKET_LIST', payload: data });
    }
  }, [data, dispatch]);

  useEffect(() => {
    dispatch({ type: 'SET_LOADING', payload: isLoading });
  }, [isLoading, dispatch]);

  useEffect(() => {
    if (error) {
      dispatch({
        type: 'SET_ERROR',
        payload: error instanceof Error ? error.message : 'Unknown error',
      });
    }
  }, [error, dispatch]);

  return {
    tickets: state.ticketList,
    isLoading: state.loading,
    error: state.error,
    mutate,
  };
}
