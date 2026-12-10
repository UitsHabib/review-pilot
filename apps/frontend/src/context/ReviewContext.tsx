import React, { createContext, useReducer, ReactNode } from 'react';
import {
  reviewReducer,
  initialState,
  ReviewState,
  ReviewAction,
} from '../reducers/reviewReducer';

interface ReviewContextType {
  state: ReviewState;
  dispatch: (action: ReviewAction) => void;
}

export const ReviewContext = createContext<ReviewContextType | undefined>(undefined);

export function ReviewProvider({ children }: { children: ReactNode }) {
  const [state, dispatch] = useReducer(reviewReducer, initialState);

  return (
    <ReviewContext.Provider value={{ state, dispatch }}>
      {children}
    </ReviewContext.Provider>
  );
}

export function useReview() {
  const context = React.useContext(ReviewContext);
  if (context === undefined) {
    throw new Error('useReview must be used within ReviewProvider');
  }
  return context;
}
