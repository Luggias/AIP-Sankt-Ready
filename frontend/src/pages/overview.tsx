import { CalendarClock, CalendarX2, ChevronDown, ChevronRight, CircleAlert, Paperclip, Star } from "lucide-react"
import { useEffect, useState } from "react"
import { Link, useSearchParams } from "react-router"

import { AppShell, Deadline, EmptyState, ScoreLine, SessionTime } from "@/components/app-shell"
import { PartnerName } from "@/components/person-card"
import { Avatar } from "@/components/avatar"
import { JoinCallPanel } from "@/components/join-call"
import { Loading } from "@/components/loading"
import { MailBlockedNotice } from "@/components/mail-blocked"
import { RatingDetails } from "@/components/received-ratings"
import { SessionSteps } from "@/components/session-steps"
import { type ChipTone, StatusChip } from "@/components/status-chip"
import { WorkOnNotice } from "@/components/work-on"
import { Button } from "@/components/ui/button"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { errorMessage } from "@/lib/auth"
import { callHref, callPhase, useNow } from "@/lib/call"
import { sourceName, useCalendar } from "@/lib/calendar"
import { programmeLabel } from "@/lib/profile"
import { atStart, firstName, label, type Session, useOverview } from "@/lib/slots"
import { dateTile, formatDay, formatMoment, formatShortDate, formatTimeRange } from "@/lib/time"

/** FR-17: upcoming bookings and past sessions, as booker and as owner of the slot. */
export function OverviewPage() {
  const [params, setParams] = useSearchParams()
  const overview = useOverview()
  // Shown once (review of FR-10): read on arrival, then dropped from the address, so a reload or
  // going back does not report the booking or cancellation again.
  const [{ cancelled, teams }] = useState(() => ({
    cancelled: params.has("cancelled") ? Number(params.get("cancelled")) || 0 : null,
    teams: params.has("teams"),
  }))
  useEffect(() => {
    if (!params.has("cancelled")) return
    // Only these: other parameters in the address stay (review of PR #13).
    const rest = new URLSearchParams(params)
    rest.delete("cancelled")
    rest.delete("teams")
    setParams(rest, { replace: true })
  }, [params, setParams])

  // FR-13: after the planned end the app asks for the rating (a running session can be rated too).
  const toRate = overview.data?.past.filter((s) => s.rating === "open") ?? []
  const points = overview.data && !overview.data.suspended_until ? overview.data.points : 0
  return (
    <AppShell title="Overview" aside={points > 0 && <PointsChip points={points} />}>
      {overview.data && <OpenCalls sessions={overview.data.upcoming.concat(overview.data.past)} />}
      {cancelled !== null && <CancelledNotice points={cancelled} teams={teams} />}
      {overview.data?.suspended_until && <SuspendedNotice until={overview.data.suspended_until} />}
      <MailBlockedNotice />
      {toRate.length > 0 && <RateNotice sessions={toRate} />}
      <WorkOnNotice />
      <CalendarNotice />
      {overview.isPending && <Loading label="Loading your sessions…" />}
      {overview.isError && <p className="text-destructive">{errorMessage(overview.error)}</p>}
      {overview.data && (
        <div className="grid gap-14 lg:grid-cols-2 lg:gap-16">
          <section className="grid content-start gap-4" aria-labelledby="upcoming">
            <h2 id="upcoming" className="text-xl font-medium tracking-[-0.02em]">
              Upcoming
            </h2>
            {overview.data.upcoming.length ? (
              <>
                <NextSession session={overview.data.upcoming[0]} />
                {overview.data.upcoming.length > 1 && (
                  <>
                    <h3 className="mt-6 text-sm font-medium text-muted-foreground">Later</h3>
                    <LaterSessions sessions={overview.data.upcoming.slice(1)} />
                  </>
                )}
              </>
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
              <SessionRows sessions={overview.data.past} />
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

/**
 * Design review of CS 2: the first upcoming session as one block, with where it stands and the one
 * thing to do next, so the overview answers "what now?" without reading every line.
 */
function NextSession({ session }: { session: Session }) {
  const tile = dateTile(session.start)
  const partner = firstName(session.partner.name)
  // FR-13: a running session can be rated already. Rating comes first then, but the session page
  // stays one click away: the meeting link or place, "End session" and "Change" are there (review
  // of #74 by CS 1)
  const rating = session.rating === "open"
  const page = `/sessions/${session.id}`
  const [action, primary] = rating
    ? ["View session", false]
    : ({
        none: ["Propose a setup", true],
        draft: ["Complete the setup", true],
        you: ["Check and agree", true],
        partner: ["View session", false],
        agreed: ["View session", false],
      }[session.setup] as [string, boolean])
  return (
    <article aria-label={`Next session, with ${session.partner.name}`} className="grid gap-5 rounded-[1.5rem] bg-card p-5 sm:p-6">
      <div className="flex items-start gap-4">
        <p
          aria-hidden
          className="grid w-14 shrink-0 justify-items-center rounded-2xl bg-background py-2 text-xs text-muted-foreground shadow-[inset_0_0_0_1px_var(--border)]"
        >
          {tile.weekday}
          <span className="text-2xl leading-tight text-foreground tabular-nums">{tile.day}</span>
          {tile.month}
        </p>
        <div className="min-w-0 flex-1">
          <p className="sr-only">{formatDay(session.start)}</p>
          <SessionTime
            start={session.start}
            minutes={session.duration_minutes}
            format={session.format}
            online={session.online}
            track={session.track}
            languages={session.languages}
          />
        </div>
      </div>
      <div className="flex items-center gap-3">
        <Avatar name={session.partner.name} />
        <p className="min-w-0 text-sm text-muted-foreground">
          {session.role === "booker" ? "With" : "Booked by"}{" "}
          <PartnerName person={session.partner} />, {programmeLabel(session.partner)}
        </p>
      </div>
      {/* FR-15: the partner's averages, as in the search (review of #74 by CS 1) */}
      {session.partner.scores && (
        <div className="-mt-2 pl-12 text-sm text-muted-foreground">
          <ScoreLine scores={session.partner.scores} count={session.partner.ratings_count} />
        </div>
      )}
      <SessionSteps at={rating ? 3 : session.setup === "agreed" ? 2 : 1} />
      <FilesLine session={session} />
      <CallLine session={session} />
      <div className="grid justify-items-start gap-2">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          {rating && (
            <Button asChild>
              <Link to={`${page}/rate`}>Rate this session</Link>
            </Button>
          )}
          <Button asChild variant={primary ? "default" : "outline"}>
            <Link to={page}>{action}</Link>
          </Button>
          {rating ? <RatingChip session={session} /> : <SetupChip session={session} partner={partner} />}
        </div>
        {session.agree_by && <Deadline iso={session.agree_by} />}
      </div>
    </article>
  )
}

function SetupChip({ session, partner }: { session: Session; partner: string }) {
  // #54 (feedback of Lukas, 8.12.2026): an open proposal to move or cancel comes first. Except one's own new time while
  // the setup is due on one: that stays to do at any time (code review); one's own cancellation makes the setup moot
  const proposal = session.proposal
  const setupDue = session.setup === "none" || session.setup === "draft" || session.setup === "you"
  if (proposal && !(proposal.by_me && proposal.kind === "time" && setupDue)) {
    const cancel = proposal.kind === "cancel"
    const what = cancel ? "to cancel" : "a new time"
    return (
      <StatusChip tone={proposal.by_me ? "waiting" : "due"} icon={cancel ? CalendarX2 : CalendarClock}>
        {proposal.by_me ? `You proposed ${what}` : `${atStart(partner)} proposes ${what}`}
      </StatusChip>
    )
  }
  const [text, tone] = {
    none: ["No setup yet", "due"],
    draft: ["Setup needs a link or a place", "due"],
    you: [`${atStart(partner)} proposed a setup`, "due"],
    partner: [`Waiting for ${partner} to agree`, "waiting"],
    agreed: ["Setup agreed", "done"],
  }[session.setup] as [string, ChipTone]
  return <StatusChip tone={tone}>{text}</StatusChip>
}

/** The state of a past session: rate it, rated, or nothing left to do. */
function RatingChip({ session }: { session: Session }) {
  if (session.rating === "done") return <StatusChip tone="done">Rated</StatusChip>
  if (session.rating !== "open") return null
  return (
    <StatusChip tone="due" icon={Star}>
      {/* with the time: the window closes at the planned end plus 7 days (review of #74 by CS 1) */}
      {session.rate_until ? `Rate by ${formatMoment(session.rate_until)}` : "Rate it"}
    </StatusChip>
  )
}

const LATER_SHOWN = 3

/** Design feedback of Lukas (8.12.2026): with many sessions the first 3 under «Later», the rest on request. */
function LaterSessions({ sessions }: { sessions: Session[] }) {
  const [all, setAll] = useState(false)
  const hidden = sessions.length - LATER_SHOWN
  return (
    <>
      <SessionRows sessions={all ? sessions : sessions.slice(0, LATER_SHOWN)} upcoming />
      {hidden > 0 && (
        <Button
          variant="ghost"
          size="sm"
          className="justify-self-start"
          aria-expanded={all}
          onClick={() => setAll(!all)}
        >
          <ChevronDown aria-hidden className={`transition-transform duration-(--t1) ${all ? "rotate-180" : ""}`} />
          {all ? "Show fewer" : `Show ${hidden} more`}
        </Button>
      )}
    </>
  )
}

/**
 * Design review of CS 2: one quiet row per session, the whole row leads to it. Person and time to the
 * left, the state as a chip, an arrow that moves on hover. Details live on the session page.
 */
function SessionRows({ sessions, upcoming = false }: { sessions: Session[]; upcoming?: boolean }) {
  return (
    <ul className="divide-y border-y">
      {sessions.map((s) => {
        const partner = firstName(s.partner.name)
        // FR-13: rating comes first once it is open, also for a running session still under "Later"
        const rateNow = s.rating === "open" || (!upcoming && s.rating === "done")
        const chip = rateNow ? (
          <RatingChip session={s} />
        ) : upcoming ? (
          <SetupChip session={s} partner={partner} />
        ) : null
        // a running session ("Later") leads to its page, a past one still to rate to the rating
        const href = !upcoming && s.rating === "open" ? `/sessions/${s.id}/rate` : `/sessions/${s.id}`
        return (
          <li key={s.id} className="py-1.5">
            <Link
              to={href}
              className="-mx-3 grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-x-3 rounded-2xl px-3 py-2.5 transition-colors duration-(--t1) hover:bg-muted focus-visible:bg-muted focus-visible:outline-none"
            >
              <Avatar name={s.partner.name} />
              <span className="grid min-w-0 justify-items-start gap-1">
                <span className="truncate font-medium">{s.partner.name}</span>
                <span className="text-sm text-muted-foreground">
                  {formatShortDate(s.start)}, {formatTimeRange(s.start, s.duration_minutes)}, {label(s.format)}
                  {s.partner_files > 0 && (
                    <span className="ml-2 inline-flex items-center gap-1 align-middle">
                      <Paperclip aria-hidden className="size-3.5" />
                      <span className="sr-only">Files: </span>
                      {s.partner_files}
                    </span>
                  )}
                </span>
                {chip && <span className="sm:hidden">{chip}</span>}
              </span>
              <span className="flex items-center gap-3">
                {chip && <span className="hidden sm:inline-flex">{chip}</span>}
                <ChevronRight aria-hidden className="go-arrow size-4 text-muted-foreground" />
              </span>
            </Link>
            {upcoming && s.agree_by && s.setup !== "agreed" && (
              <div className="pb-2 pl-12">
                <Deadline iso={s.agree_by} />
              </div>
            )}
            {s.received && (
              <details className="pb-2 pl-12 text-sm">
                <summary className="font-medium">{s.partner.deleted ? "Your partner" : partner}'s rating of you</summary>
                <div className="mt-2 grid gap-2">
                  <RatingDetails rating={s.received} />
                </div>
              </details>
            )}
          </li>
        )
      })}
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
              With <PartnerName person={s.partner} />, {formatDay(s.start)}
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

/**
 * FR-27, FR-28: blacklist points are easy to miss in the menu, so the overview mentions them. Design feedback of
 * Lukas (8.12.2026): small next to the title while nothing is blocked, the sentence and the link in a pop-up.
 */
function PointsChip({ points }: { points: number }) {
  return (
    <Popover>
      <PopoverTrigger className="inline-flex h-7 items-center gap-1.5 rounded-full bg-destructive/10 pr-3 pl-2 text-sm font-medium text-destructive transition-colors duration-(--t1) hover:bg-destructive/15 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none">
        <CircleAlert aria-hidden className="size-4" />
        {points} blacklist {points === 1 ? "point" : "points"}
      </PopoverTrigger>
      <PopoverContent align="start" className="gap-2 p-4">
        <p>With more than 3 points you are suspended and cannot book or publish slots.</p>
        <Link to="/blacklist" className="self-start underline underline-offset-4">
          See your points
        </Link>
      </PopoverContent>
    </Popover>
  )
}

/** A suspension blocks booking, so it stays a box everyone sees (decision Lukas, 8.12.2026). */
function SuspendedNotice({ until }: { until: string }) {
  return (
    <div role="status" className="mb-10 grid max-w-2xl gap-1 rounded-2xl bg-destructive/10 px-5 py-4 text-destructive">
      <p className="font-medium">You are suspended until {formatMoment(until)}.</p>
      <p>
        <Link to="/blacklist" className="underline underline-offset-4">
          See your points
        </Link>
      </p>
    </div>
  )
}
