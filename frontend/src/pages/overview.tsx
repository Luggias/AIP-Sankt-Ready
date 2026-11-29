import { useEffect, useState } from "react"
import { Link, useSearchParams } from "react-router"

import { AppShell, Deadline, EmptyState, PersonSummary, SessionTime } from "@/components/app-shell"
import { Button } from "@/components/ui/button"
import { errorMessage } from "@/lib/auth"
import { type Session, useOverview } from "@/lib/slots"
import { formatDay } from "@/lib/time"

/** FR-17: upcoming bookings and past sessions, as booker and as owner of the slot. */
export function OverviewPage() {
  const [params, setParams] = useSearchParams()
  const overview = useOverview()
  // Shown once (review of FR-10): read on arrival, then dropped from the address, so a reload or
  // going back does not report the booking or cancellation again.
  const [{ booked, cancelled, teams, rated }] = useState(() => ({
    booked: params.has("booked"),
    rated: params.has("rated"),
    cancelled: params.has("cancelled") ? Number(params.get("cancelled")) || 0 : null,
    teams: params.has("teams"),
  }))
  useEffect(() => {
    if (!params.has("booked") && !params.has("cancelled") && !params.has("rated")) return
    // Only these: other parameters in the address stay (review of PR #13).
    const rest = new URLSearchParams(params)
    rest.delete("booked")
    rest.delete("cancelled")
    rest.delete("teams")
    rest.delete("rated")
    setParams(rest, { replace: true })
  }, [params, setParams])

  // FR-13: after the planned end the app asks for the rating (a running session can be rated too).
  const toRate = overview.data?.past.filter((s) => s.rating === "open") ?? []
  const intro = booked
    ? "Booked. The session is now in your list below."
    : rated
      ? "Thank you. Your rating is saved."
      : undefined

  return (
    <AppShell title="Overview" intro={intro}>
      {cancelled !== null && <CancelledNotice points={cancelled} teams={teams} />}
      {toRate.length > 0 && <RateNotice sessions={toRate} />}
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
          <RatingLine session={s} />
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

/** FR-13: both are asked to rate once the session has ended, for 7 days. */
function RateNotice({ sessions }: { sessions: Session[] }) {
  const [first] = sessions
  return (
    <div role="status" className="mb-10 grid max-w-2xl gap-2 rounded-2xl bg-accent px-5 py-4 text-accent-foreground">
      <p className="font-medium">
        {sessions.length === 1
          ? `How was your session with ${first.partner.name}?`
          : `You can rate ${sessions.length} sessions.`}
      </p>
      <p className="text-sm">You can rate a session until 7 days after it, and your partner sees it after rating you too.</p>
      <span>
        <Button asChild size="sm">
          <Link to={`/sessions/${first.id}/rate`}>{sessions.length === 1 ? "Rate the session" : "Rate the first one"}</Link>
        </Button>
      </span>
    </div>
  )
}

/** FR-13: rate from the start until 7 days after the end; afterwards only the state. */
function RatingLine({ session }: { session: Session }) {
  if (session.rating === "done") return <p className="mt-3 text-sm text-muted-foreground">You rated this session.</p>
  if (session.rating !== "open") return null
  return (
    <p className="mt-3 text-sm">
      <Link to={`/sessions/${session.id}/rate`} className="font-medium underline underline-offset-4">
        Rate this session
      </Link>
    </p>
  )
}
