import { useEffect, useRef, useState } from 'react';
import { apiClient } from '../services/api';
import { AnalysisLogLine } from '../types/api';

const LOG_POLL_MS = 1500;

// Accumulates the analysis output. Polls while `active`, plus once more when the run ends
// so the last lines are not missed. Stale lines from a previous run are dropped on restart.
export function useAnalysisLog(ticketId: string, active: boolean, hasRun: boolean) {
  const [lines, setLines] = useState<AnalysisLogLine[]>([]);
  const lastId = useRef(0);
  const wasActive = useRef(false);

  useEffect(() => {
    let cancelled = false;

    const poll = async () => {
      try {
        const fresh = await apiClient.getAnalysisLog(ticketId, lastId.current);
        if (cancelled || fresh.length === 0) return;
        lastId.current = fresh[fresh.length - 1].id;
        setLines((prev) => [...prev, ...fresh]);
      } catch {
        // Transient failure: the next poll retries.
      }
    };

    if (active && !wasActive.current) {
      lastId.current = 0;
      setLines([]);
    }
    const justFinished = wasActive.current && !active;
    wasActive.current = active;

    if (active) {
      void poll();
      const timer = setInterval(poll, LOG_POLL_MS);
      return () => {
        cancelled = true;
        clearInterval(timer);
      };
    }
    if (justFinished || (hasRun && lastId.current === 0)) void poll();
    return () => {
      cancelled = true;
    };
  }, [ticketId, active, hasRun]);

  return lines;
}
