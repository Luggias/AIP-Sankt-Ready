import { Link, useSearchParams } from "react-router"

import { AppShell, Deadline, EmptyState, PersonSummary, SessionTime } from "@/components/app-shell"
import { Button } from "@/components/ui/button"
import { errorMessage } from "@/lib/auth"
import { type Session, useOverview } from "@/lib/slots"
import { formatDay } from "@/lib/time"

/** FR-17: upcoming bookings and past sessions, as booker and as owner of the slot. */
export function OverviewPage() {
  const [params] = useSearchParams()
  const overview = useOverview()

  return (
    <AppShell title="Overview" intro={notice(params)}>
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

/** The line under the title after booking (FR-7) or cancelling (FR-10). */
function notice(params: URLSearchParams): string | undefined {
  if (params.get("booked")) return "Booked. The session is now in your list below."
  const cancelled = params.get("cancelled")
  if (cancelled === null) return undefined
  const point = Number(cancelled) > 0 ? " You received one blacklist point for cancelling less than 24 hours before the start." : ""
  return `Cancelled. The other student was told by e-mail.${point}`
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
