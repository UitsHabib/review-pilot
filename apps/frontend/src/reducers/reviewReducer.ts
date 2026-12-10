import { ReviewTicket } from '../types/api';

export interface ReviewState {
  selectedTicket: ReviewTicket | null;
  ticketList: ReviewTicket[];
  workflowStatus: Record<string, string>;
  loading: boolean;
  error: string | null;
}

export type ReviewAction =
  | { type: 'SELECT_TICKET'; payload: ReviewTicket }
  | { type: 'UPDATE_TICKET_LIST'; payload: ReviewTicket[] }
  | { type: 'SET_WORKFLOW_STATUS'; payload: { ticketId: string; status: string } }
  | { type: 'SET_LOADING'; payload: boolean }
  | { type: 'SET_ERROR'; payload: string | null }
  | { type: 'CLEAR_SELECTED_TICKET' };

export const initialState: ReviewState = {
  selectedTicket: null,
  ticketList: [],
  workflowStatus: {},
  loading: false,
  error: null,
};

export function reviewReducer(state: ReviewState, action: ReviewAction): ReviewState {
  switch (action.type) {
    case 'SELECT_TICKET':
      return { ...state, selectedTicket: action.payload };
    case 'UPDATE_TICKET_LIST':
      return { ...state, ticketList: action.payload };
    case 'SET_WORKFLOW_STATUS':
      return {
        ...state,
        workflowStatus: {
          ...state.workflowStatus,
          [action.payload.ticketId]: action.payload.status,
        },
      };
    case 'SET_LOADING':
      return { ...state, loading: action.payload };
    case 'SET_ERROR':
      return { ...state, error: action.payload };
    case 'CLEAR_SELECTED_TICKET':
      return { ...state, selectedTicket: null };
    default:
      return state;
  }
}
