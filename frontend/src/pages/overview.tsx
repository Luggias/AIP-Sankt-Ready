import { Paperclip } from "lucide-react"
import { useEffect, useState } from "react"
import { Link, useSearchParams } from "react-router"

import { AppShell, Deadline, EmptyState, PersonSummary, SessionTime } from "@/components/app-shell"
import { JoinCallPanel } from "@/components/join-call"
import { RatingDetails } from "@/components/received-ratings"
import { WorkOnNotice } from "@/components/work-on"
import { Button } from "@/components/ui/button"
import { errorMessage } from "@/lib/auth"
import { callHref, callPhase, useNow } from "@/lib/call"
import { sourceName, useCalendar } from "@/lib/calendar"
import { atStart, firstName, type Session, useOverview } from "@/lib/slots"
import { formatDay, formatMoment } from "@/lib/time"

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
      {overview.data && <OpenCalls sessions={overview.data.upcoming.concat(overview.data.past)} />}
      {cancelled !== null && <CancelledNotice points={cancelled} teams={teams} />}
      {overview.data && (overview.data.points > 0 || overview.data.suspended_until) && (
        <PointsNotice points={overview.data.points} suspendedUntil={overview.data.suspended_until} />
      )}
      {toRate.length > 0 && <RateNotice sessions={toRate} />}
      <WorkOnNotice />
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
 * #50: with several calendars, each failing one by its name.
 */
function CalendarNotice() {
  const calendar = useCalendar()
  const failing = (calendar.data?.sources ?? []).filter((s) => s.failing && s.synced_at)
  if (!failing.length) return null
  const several = (calendar.data?.sources.length ?? 0) > 1
  return (
    <div role="status" className="mb-10 grid max-w-2xl justify-items-start gap-1 rounded-2xl bg-muted px-5 py-4 text-sm">
      {failing.map((source) => (
        <p key={source.id} className="font-medium">
          {several ? `Your calendar “${sourceName(source)}”` : "Your calendar"} has not been read since{" "}
          {formatMoment(source.synced_at!)}.
        </p>
      ))}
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
            <SessionTime
              start={s.start}
              minutes={s.duration_minutes}
              format={s.format}
              online={s.online}
              track={s.track}
              languages={s.languages}
            />
          </div>
          <PersonSummary prefix={s.role === "booker" ? "With" : "Booked by"} person={s.partner} />
          <FilesLine session={s} />
          <CallLine session={s} />
          {upcoming && <SetupLine session={s} />}
          <RatingLine session={s} />
          {s.received && (
            <details className="mt-3 text-sm">
              <summary className="cursor-pointer font-medium">{s.partner.deleted ? "Your partner" : firstName(s.partner.name)}'s rating of you</summary>
              <div className="mt-2 grid gap-2">
                <RatingDetails rating={s.received} />
              </div>
            </details>
          )}
        </li>
      ))}
    </ul>
  )
}

/** ADR-0006: every call that is open right now, first on the page (a running session is listed
 * under "Past" once its planned end has passed, but its call stays open for 30 minutes). */
function OpenCalls({ sessions }: { sessions: Session[] }) {
  const now = useNow()
  const open = sessions.filter(
    (s) =>
      s.call_available &&
      s.call_opens_at &&
      s.call_closes_at &&
      callPhase(s.call_opens_at, s.call_closes_at, now) === "open",
  )
  if (!open.length) return null
  return (
    <div className="mb-10 grid max-w-3xl gap-3">
      {open.map((s) => (
        <JoinCallPanel key={s.id} bookingId={s.id} partner={firstName(s.partner.name)} />
      ))}
    </div>
  )
}

/** #55 (decision Lukas, 8.12.2026): the partner added files to read; quiet, with a link to them. */
function FilesLine({ session }: { session: Session }) {
  const n = session.partner_files
  if (!n) return null
  return (
    <Link
      to={`/sessions/${session.id}#files`}
      className="mt-1 inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
    >
      <Paperclip aria-hidden className="size-3.5" />
      {n === 1 ? "1 file" : `${n} files`} from {firstName(session.partner.name)}
    </Link>
  )
}

/** ADR-0006: in the list, the call as well: when it opens, a join button while it is open. */
function CallLine({ session }: { session: Session }) {
  const now = useNow()
  if (!session.video_call || !session.call_opens_at || !session.call_closes_at) return null
  const phase = callPhase(session.call_opens_at, session.call_closes_at, now)
  if (phase === "ended") return null
  // No Zoom keys on the server, or suspended: the token would be refused (review of #34 by CS 2)
  if (!session.call_available)
    return <p className="mt-2 text-sm text-muted-foreground">Video call in Sankt Ready, not available right now</p>
  if (phase === "before") {
    return (
      <p className="mt-2 text-sm text-muted-foreground">
        Video call in Sankt Ready, opens {formatMoment(session.call_opens_at)}
      </p>
    )
  }
  return (
    <Button asChild size="sm" className="mt-3">
      <a href={callHref(session.id)}>Join the call</a>
    </Button>
  )
}

/** FR-11: where the setup stands, and the way to it. */
function SetupLine({ session }: { session: Session }) {
  const partner = firstName(session.partner.name)
  const [text, action, urgent] = {
    none: ["No setup yet.", "Propose a setup", true],
    draft: ["The setup needs a meeting link or a place.", "Complete the setup", true],
    you: [`${atStart(partner)} proposed a setup.`, "Check and agree", true],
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

/** FR-13: both are asked to rate once the session has ended, for 7 days; each session with its own button. */
function RateNotice({ sessions }: { sessions: Session[] }) {
  return (
    <section
      aria-labelledby="to-rate"
      className="mb-10 grid max-w-2xl gap-3 rounded-2xl bg-accent px-5 py-4 text-accent-foreground"
    >
      <h2 id="to-rate" className="font-medium">
        {sessions.length === 1 ? "How was your session?" : "How were your sessions?"}
      </h2>
      <ul className="grid gap-2">
        {sessions.map((s) => (
          <li key={s.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
            <span className="text-sm">
              With {s.partner.name}, {formatDay(s.start)}
            </span>
            <Button asChild size="sm">
              <Link to={`/sessions/${s.id}/rate`}>Rate</Link>
            </Button>
          </li>
        ))}
      </ul>
      <p className="text-sm">You can rate a session until 7 days after it. Your partner sees your rating after rating you too.</p>
    </section>
  )
}

/** FR-27, FR-28: blacklist points are easy to miss in the menu, so the overview mentions them. */
function PointsNotice({ points, suspendedUntil }: { points: number; suspendedUntil: string | null }) {
  return (
    <div role="status" className="mb-10 grid max-w-2xl gap-1 rounded-2xl bg-destructive/10 px-5 py-4 text-destructive">
      <p className="font-medium">
        {suspendedUntil
          ? `You are suspended until ${formatMoment(suspendedUntil)}.`
          : `You have ${points} blacklist ${points === 1 ? "point" : "points"}. With more than 3 you are suspended.`}
      </p>
      <p>
        <Link to="/blacklist" className="underline underline-offset-4">
          See your points
        </Link>
      </p>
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
