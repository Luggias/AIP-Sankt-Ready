/**
 * ADR-0006: the times of the video call, shared by the overview and the session page. The call
 * opens 10 minutes before the start and closes 30 minutes after the planned end; the server checks
 * the same times (app/api/call.py).
 */
import { useEffect, useState } from "react";

export const CALL_LABEL = "Video call in Sankt Ready";

export const callHref = (bookingId: number) =>
  `/call.html?session=${bookingId}`;

/** The current time, renewed every 15 seconds: the join button appears and goes by itself. */
export function useNow() {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 15_000);
    return () => clearInterval(timer);
  }, []);
  return now;
}

export type CallPhase = "before" | "open" | "ended";

export function callPhase(
  opensAt: string,
  closesAt: string,
  now: number,
): CallPhase {
  if (now < Date.parse(opensAt)) return "before";
  return now > Date.parse(closesAt) ? "ended" : "open";
}
