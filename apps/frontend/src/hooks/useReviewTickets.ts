import { useEffect } from 'react';
import useSWR from 'swr';
import { apiClient } from '../services/api';
import { ReviewTicket } from '../types/api';
import { useReview } from '../context/ReviewContext';

export function useReviewTickets() {
  const { state, dispatch } = useReview();
  const { data, error, isLoading, mutate } = useSWR<ReviewTicket[]>(
    '/review-tickets',
    () => apiClient.listReviewTickets(),
    {
      revalidateOnFocus: false,
      revalidateOnReconnect: true,
      dedupingInterval: 60000,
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
