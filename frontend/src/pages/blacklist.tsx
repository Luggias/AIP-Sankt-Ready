import { AppShell, EmptyState } from "@/components/app-shell"
import { errorMessage } from "@/lib/auth"
import { type BlacklistPoint, MAX_POINTS, useBlacklist } from "@/lib/ratings"
import { label } from "@/lib/slots"
import { formatDay, formatMoment } from "@/lib/time"

const REASONS = { late_cancellation: "Cancelled less than 24 hours before", no_show: "Reported as a no-show" }

/**
 * Package G (CS 2), FR-27: the student's current points, a suspension (FR-28) and every point with its
 * session and reason. Points expire 120 days after the last one, and after a suspension (FR-30).
 */
export function BlacklistPage() {
  const blacklist = useBlacklist()
  const data = blacklist.data
  return (
    <AppShell
      title="Blacklist"
      intro="Late cancellations and no-shows give points. With more than 3 you are suspended for 120 days."
    >
      {blacklist.isPending && <p className="text-muted-foreground">Loading your points…</p>}
      {blacklist.isError && <p className="text-destructive">{errorMessage(blacklist.error)}</p>}
      {data && (
        <div className="grid max-w-2xl gap-12">
          <section aria-labelledby="now" className="grid gap-3">
            <h2 id="now" className="sr-only">
              Your points now
            </h2>
            <p className="text-5xl font-medium tracking-[-0.03em]">
              {data.points}
              <span className="ml-2 text-xl tracking-normal text-muted-foreground">
                {data.points === 1 ? "point" : "points"} of {MAX_POINTS} allowed
              </span>
            </p>
            {data.suspended_until ? (
              <p role="status" className="rounded-2xl bg-destructive/10 px-5 py-4 text-destructive">
                You are suspended until {formatMoment(data.suspended_until)}. Until then you cannot book or publish
                slots. You get an e-mail when it ends.
              </p>
            ) : (
              <p className="text-muted-foreground">
                {data.points > 0
                  ? "Points expire 120 days after your last one."
                  : "You have no points that count right now."}
              </p>
            )}
            {data.provisional_until && (
              <p className="text-sm text-muted-foreground">
                Provisional until {formatMoment(data.provisional_until)}: a session can be reported as a no-show up to 7
                days after it, and the point counts from its start.
              </p>
            )}
          </section>

          <section aria-labelledby="history" className="grid gap-4">
            <h2 id="history" className="text-xl font-medium tracking-[-0.02em]">
              Your points
            </h2>
            {data.history.length ? (
              <ul className="divide-y border-y">
                {data.history.map((point) => (
                  <PointItem key={`${point.reason}-${point.at}-${point.session_start}`} point={point} />
                ))}
              </ul>
            ) : (
              <EmptyState title="No points so far">Cancel early and show up, and it stays this way.</EmptyState>
            )}
          </section>
        </div>
      )}
    </AppShell>
  )
}

function PointItem({ point }: { point: BlacklistPoint }) {
  return (
    <li className="flex items-start justify-between gap-6 py-4">
      <div className="grid gap-0.5">
        <p className="font-medium">{REASONS[point.reason]}</p>
        <p className="text-sm text-muted-foreground">
          {label(point.format)} with {point.partner}, {formatDay(point.session_start)}
        </p>
        {note(point) && <p className="text-sm text-muted-foreground">{note(point)}</p>}
      </div>
      <p className="shrink-0 text-sm font-medium tabular-nums">+{point.counted}</p>
    </li>
  )
}

/** Why a point counts differently from its usual 1 or 2 (BWL 3's status decides, the server says). */
function note(point: BlacklistPoint): string | null {
  if (point.not_counted_because === "suspension") return "It came during your suspension and does not count."
  if (point.not_counted_because === "free_mutual")
    return "You both reported each other. Your first such case in 120 days does not count for you."
  if (point.mutual) return "You both reported each other, but you had a free case in the last 120 days, so it counts."
  return null
}
