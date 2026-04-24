import React from "react";
import type { UploadEvent, UploadProgress } from "../types/api";

const TERMINAL_STATUSES = ["completed", "failed", "corrupted"] as const;
type TerminalStatus = (typeof TERMINAL_STATUSES)[number];

function isTerminal(status: string): status is TerminalStatus {
  return TERMINAL_STATUSES.includes(status as TerminalStatus);
}

/**
 * Subscribes to SSE progress events for a given upload.
 * Returns monotonic UploadProgress or null when no uploadId is provided.
 * Per D-09: processed field never decreases (Math.max clamp).
 * Per D-08: closes EventSource on terminal status (completed/failed/corrupted).
 *
 * The backend sends named SSE events ("snapshot", "progress") so we use
 * addEventListener rather than onmessage (onmessage only fires for unnamed events).
 */
export function useUploadProgress(uploadId?: string): UploadProgress | null {
  const [state, setState] = React.useState<UploadProgress | null>(null);

  React.useEffect(() => {
    if (!uploadId) {
      setState(null);
      return;
    }

    const es = new EventSource(`/api/uploads/${uploadId}/events`);

    function handleEvent(ev: MessageEvent<string>) {
      const data = JSON.parse(ev.data) as UploadEvent;
      setState((prev) => ({
        status: data.status,
        // D-09: monotonicity clamp — processed never decreases within a session
        processed: Math.max(prev?.processed ?? 0, data.processed),
        total: data.total ?? prev?.total ?? null,
        high_impact: data.high_impact,
      }));
      if (isTerminal(data.status)) {
        es.close(); // D-08: client-side close stops browser reconnect loop
      }
    }

    // Named events from the backend ("snapshot" on connect, "progress" during ingest).
    es.addEventListener("snapshot", handleEvent);
    es.addEventListener("progress", handleEvent);

    es.onerror = () => {
      // Browser handles reconnect automatically (D-08 rationale).
      // Snapshot path on reconnect guarantees monotonicity (D-07).
      // No-op: do not surface transient SSE errors.
    };

    return () => {
      es.close();
    };
  }, [uploadId]);

  return state;
}
