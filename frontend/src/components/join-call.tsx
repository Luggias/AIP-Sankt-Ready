/**
 * ADR-0006: joining the video call of a session. The call opens 15 minutes before the start (#76) and
 * closes 30 minutes after the planned end; the server checks the same times (app/api/call.py).
 * While it is open, the join button is the most important thing on the overview and the session
 * page, so it comes first there, large and in the brand colour.
 */
import { Video } from "lucide-react"
import type { ReactNode } from "react"

import { Button } from "@/components/ui/button"
import { callHref } from "@/lib/call"

/** The call is open: a panel that cannot be missed, with the partner's name. */
export function JoinCallPanel({ bookingId, partner, children }: { bookingId: number; partner: string; children?: ReactNode }) {
  return (
    <section
      aria-label="Video call"
      className="flex flex-wrap items-center justify-between gap-4 rounded-2xl bg-primary px-5 py-4 text-primary-foreground sm:px-6 sm:py-5"
    >
      <div className="grid gap-0.5">
        <p className="flex items-center gap-2 text-lg font-medium">
          <span className="relative flex size-2.5" aria-hidden>
            <span className="absolute inline-flex size-full rounded-full bg-primary-foreground/70 motion-safe:animate-ping" />
            <span className="relative inline-flex size-2.5 rounded-full bg-primary-foreground" />
          </span>
          Your call with {partner} is open
        </p>
        <p className="text-sm opacity-85">Join now; {partner} joins on the same page.</p>
      </div>
      {/* children: on the session page "End session for both", next to the call it closes; on a phone below "Join" */}
      <div className="flex flex-wrap-reverse items-center gap-3">
        {children}
        <Button asChild size="lg" variant="secondary" className="h-12 px-6 text-base">
          <a href={callHref(bookingId)}>
            <Video aria-hidden />
            Join the call
          </a>
        </Button>
      </div>
    </section>
  )
}
