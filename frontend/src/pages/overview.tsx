import { useEffect, useState } from "react"
import { Link, useSearchParams } from "react-router"

import { AppShell, Deadline, EmptyState, PersonSummary, SessionTime } from "@/components/app-shell"
import { Button } from "@/components/ui/button"
import { errorMessage } from "@/lib/auth"
import { useCalendar } from "@/lib/calendar"
import { type Session, useOverview } from "@/lib/slots"
import { formatDay, formatMoment } from "@/lib/time"

/** FR-17: upcoming bookings and past sessions, as booker and as owner of the slot. */
export function OverviewPage() {
  const [params, setParams] = useSearchParams()
  const overview = useOverview()
  // Shown once (review of FR-10): read on arrival, then dropped from the address, so a reload or
  // going back does not report the booking or cancellation again.
  const [{ booked, cancelled, teams }] = useState(() => ({
    booked: params.has("booked"),
    cancelled: params.has("cancelled") ? Number(params.get("cancelled")) || 0 : null,
    teams: params.has("teams"),
  }))
  useEffect(() => {
    if (!params.has("booked") && !params.has("cancelled")) return
    // Only these: other parameters in the address stay (review of PR #13).
    const rest = new URLSearchParams(params)
    rest.delete("booked")
    rest.delete("cancelled")
    rest.delete("teams")
    setParams(rest, { replace: true })
  }, [params, setParams])

  return (
    <AppShell title="Overview" intro={booked ? "Booked. The session is now in your list below." : undefined}>
      {cancelled !== null && <CancelledNotice points={cancelled} teams={teams} />}
      <CalendarNotice />
      {overview.isPending && <p className="text-muted-foreground">Loading your sessions…</p>}
      {overview.isError && <p className="text-destructive">{errorMessage(overview.error)}</p>}
      {overview.data && (
        <div className="grid gap-14 lg:grid-cols-2 lg:gap-16">
          <section className="grid content-start gap-4" aria-labelledby="upcoming">
            <h2 id="upcoming" className="text-xl font-medium tracking-[-0.02em]">
              Upcoming
            </h2>
            {overview.data.upcoming.length ? (
              <SessionList sessions={overview.data.upcoming} upcoming />
            ) : (
              <EmptyState title="Nothing booked yet">
                Book a slot of someone else, or publish your own so others can book you.
                <span className="mt-4 flex flex-wrap gap-2">
                  <Button asChild size="sm">
                    <Link to="/find">Book a slot</Link>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link to="/slots">Publish slots</Link>
                  </Button>
                </span>
              </EmptyState>
            )}
          </section>
          <section className="grid content-start gap-4" aria-labelledby="past">
            <h2 id="past" className="text-xl font-medium tracking-[-0.02em]">
              Past sessions
            </h2>
            {overview.data.past.length ? (
              <SessionList sessions={overview.data.past} />
            ) : (
              <p className="text-sm text-muted-foreground">Your sessions appear here once they have taken place.</p>
            )}
          </section>
        </div>
      )}
    </AppShell>
  )
}

/**
 * FR-10: after cancelling, clearly visible, with the point if there was one. ``teams``: the setup had
 * a Teams link, whose meeting stays in the calendars; we cannot remove it (review of the Teams button).
 */
function CancelledNotice({ points, teams }: { points: number; teams: boolean }) {
  return (
    <div role="status" className="mb-10 grid max-w-2xl gap-1 rounded-2xl bg-destructive/10 px-5 py-4 text-destructive">
      <p className="font-medium">Session cancelled.</p>
      {points > 0 && <p>You received one blacklist point for cancelling less than 24 hours before the start.</p>}
      {teams && (
        <p>
          The Teams meeting stays in your calendar. If you created it, cancel it in Teams, so it disappears for both
          of you; otherwise remove it from your calendar.
        </p>
      )}
    </div>
  )
}

/**
 * Idea of CS 2 (review of PR #14): a connected calendar that could not be read for 24 hours. Its busy
 * times are out of date, which otherwise only the calendar page shows. The mail is CS 2's (package H).
 */
function CalendarNotice() {
  const calendar = useCalendar()
  const state = calendar.data
  if (!state?.failing || !state.synced_at) return null
  return (
    <div role="status" className="mb-10 grid max-w-2xl justify-items-start gap-1 rounded-2xl bg-muted px-5 py-4 text-sm">
      <p className="font-medium">Your calendar could not be read since {formatMoment(state.synced_at)}.</p>
      <p className="text-muted-foreground">
        Proposed slots and the notes about busy times may be out of date.{" "}
        <Link to="/calendar" className="text-foreground underline underline-offset-4">
          Check the link on the calendar page
        </Link>
        .
      </p>
    </div>
  )
}

function SessionList({ sessions, upcoming = false }: { sessions: Session[]; upcoming?: boolean }) {
  return (
    <ul className="divide-y border-y">
      {sessions.map((s) => (
        <li key={s.id} className="py-4">
          <p className="text-sm text-muted-foreground">{formatDay(s.start)}</p>
          <div className="mt-0.5">
            <SessionTime start={s.start} minutes={s.duration_minutes} format={s.format} online={s.online} />
          </div>
          <PersonSummary prefix={s.role === "booker" ? "With" : "Booked by"} person={s.partner} />
          {upcoming && <SetupLine session={s} />}
        </li>
      ))}
    </ul>
  )
}

/** FR-11: where the setup stands, and the way to it. */
function SetupLine({ session }: { session: Session }) {
  const partner = session.partner.name.split(" ")[0]
  const [text, action, urgent] = {
    none: ["No setup yet.", "Propose a setup", true],
    draft: ["The setup needs a meeting link or a place.", "Complete the setup", true],
    you: [`${partner} proposed a setup.`, "Check and agree", true],
    partner: [`Waiting for ${partner} to agree to the setup.`, "View setup", false],
    agreed: ["Setup agreed.", "View setup", false],
  }[session.setup] as [string, string, boolean]
  return (
    <div className="mt-3 grid gap-1 text-sm">
      <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className={urgent ? "font-medium" : "text-muted-foreground"}>{text}</span>
        <Link to={`/sessions/${session.id}`} className="underline underline-offset-4">
          {action}
        </Link>
      </p>
      {session.agree_by && <Deadline iso={session.agree_by} />}
    </div>
  )
}
