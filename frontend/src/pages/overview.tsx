import { Link, useSearchParams } from "react-router"

import { AppShell, EmptyState, PersonLine } from "@/components/app-shell"
import { Button } from "@/components/ui/button"
import { errorMessage } from "@/lib/auth"
import { type Session, useOverview } from "@/lib/slots"
import { formatDay, formatTimeRange } from "@/lib/time"

/** FR-17: upcoming bookings and past sessions, as booker and as owner of the slot. */
export function OverviewPage() {
  const [params] = useSearchParams()
  const overview = useOverview()

  return (
    <AppShell title="Overview" intro={params.get("booked") ? "Booked. The session is now in your list below." : undefined}>
      {overview.isPending && <p className="text-muted-foreground">Loading your sessions…</p>}
      {overview.isError && <p className="text-destructive">{errorMessage(overview.error)}</p>}
      {overview.data && (
        <div className="grid gap-14 lg:grid-cols-2 lg:gap-16">
          <section className="grid content-start gap-4" aria-labelledby="upcoming">
            <h2 id="upcoming" className="text-xl font-medium tracking-[-0.02em]">
              Upcoming
            </h2>
            {overview.data.upcoming.length ? (
              <SessionList sessions={overview.data.upcoming} />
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

function SessionList({ sessions }: { sessions: Session[] }) {
  return (
    <ul className="divide-y border-y">
      {sessions.map((s) => (
        <li key={s.id} className="py-4">
          <p className="text-sm text-muted-foreground">{formatDay(s.start)}</p>
          <p className="mt-0.5 text-lg tabular-nums">
            {formatTimeRange(s.start, s.duration_minutes)}
            <span className="ml-3 text-sm text-muted-foreground">{s.online ? "Online" : "In person"}</span>
          </p>
          <PersonLine prefix={s.role === "booker" ? "With" : "Booked by"} person={s.partner} detail="preparing" />
        </li>
      ))}
    </ul>
  )
}
