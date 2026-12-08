import { AppShell, EmptyState } from "@/components/app-shell"
import { Loading } from "@/components/loading"
import { PointsPeaks } from "@/components/points-peaks"
import { errorMessage } from "@/lib/auth"
import { type BlacklistPoint, type PointRules, useBlacklist } from "@/lib/ratings"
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
      intro="Late cancellations and no-shows give points. Too many, and you are suspended for a while."
    >
      {blacklist.isPending && <Loading label="Loading your points…" />}
      {blacklist.isError && <p className="text-destructive">{errorMessage(blacklist.error)}</p>}
      {data && (
        <div className="grid max-w-2xl gap-12">
          <section aria-labelledby="now" className="grid gap-3">
            <h2 id="now" className="sr-only">
              Your points now
            </h2>
            <PointsPeaks
              points={data.points}
              max={data.rules.max_points}
              suspended={data.suspended_until !== null}
            />
            <p className="text-5xl font-medium tracking-[-0.03em]">
              {data.points}
              <span className="ml-2 text-xl tracking-normal text-muted-foreground">
                {data.points === 1 ? "point" : "points"} of {data.rules.max_points} allowed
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
                  <PointItem
                    key={`${point.reason}-${point.at}-${point.session_start}`}
                    point={point}
                    window={data.rules.mutual_free_days}
                  />
                ))}
              </ul>
            ) : (
              <EmptyState title="No points so far">Cancel early and show up, and it stays this way.</EmptyState>
            )}
          </section>

          <HowPointsWork rules={data.rules} />
        </div>
      )}
    </AppShell>
  )
}

function PointItem({ point, window }: { point: BlacklistPoint; window: number }) {
  return (
    <li className="flex items-start justify-between gap-6 py-4">
      <div className="grid gap-0.5">
        <p className="font-medium">{REASONS[point.reason]}</p>
        <p className="text-sm text-muted-foreground">
          {label(point.format)} with {point.partner}, {formatDay(point.session_start)}
        </p>
        {note(point, window) && <p className="text-sm text-muted-foreground">{note(point, window)}</p>}
      </div>
      <p className="shrink-0 text-sm font-medium tabular-nums">+{point.counted}</p>
    </li>
  )
}

/** Why a point counts differently from its usual 1 or 2 (BWL 3's status decides, the server says). */
function note(point: BlacklistPoint, days: number): string | null {
  if (point.not_counted_because === "suspension") return "It came during your suspension and does not count."
  if (point.not_counted_because === "free_mutual")
    return `You both reported each other. Your first such case in ${days} days does not count for you.`
  if (point.mutual) return `You both reported each other, but you had a free case in the last ${days} days, so it counts.`
  return null
}

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`

/**
 * #53: how points work, with the values the server takes from the domain modules (BWL 2: when a cancellation is
 * late; BWL 3: points, suspension, expiry, the free mutual no-show), so this page copies none of them.
 */
function HowPointsWork({ rules }: { rules: PointRules }) {
  const items = [
    [
      "Late cancellation",
      `Cancelling less than ${rules.late_cancellation_hours} hours before the start gives ${plural(rules.points.late_cancellation, "point")}.`,
    ],
    [
      "No-show",
      `Not coming gives ${plural(rules.points.no_show, "point")}. Your partner can report it from ${rules.no_show_after_minutes} minutes after the start until ${plural(rules.no_show_report_days, "day")} after the session; the point counts from its start.`,
    ],
    [
      "Suspension",
      `With more than ${plural(rules.max_points, "point")} you are suspended for ${rules.suspension_days} days: you cannot book or publish slots, and your upcoming sessions are cancelled. Points that come during a suspension do not add to it.`,
    ],
    ["Expiry", `Points expire ${rules.expiry_days} days after your last new one.`],
    [
      "Both reported",
      `If you both report each other as a no-show, the first such case in ${rules.mutual_free_days} days does not count for you.`,
    ],
    [
      "How to avoid them",
      // review of #70 by CS 1: what an agreed cancellation costs is BWL 2's rule (#57 may make it depend on the
      // time), and the session page says it; this page promises no number for it
      `Cancel more than ${rules.late_cancellation_hours} hours ahead. If it is later, propose the cancellation on the session page: it says what an agreed cancellation costs.`,
    ],
  ] as const
  return (
    <section aria-labelledby="how" className="grid gap-4">
      <h2 id="how" className="text-xl font-medium tracking-[-0.02em]">
        How points work
      </h2>
      <dl className="grid gap-4 sm:grid-cols-[10rem_1fr] sm:gap-x-6">
        {items.map(([term, text]) => (
          <div key={term} className="contents">
            <dt className="font-medium">{term}</dt>
            <dd className="-mt-3 text-muted-foreground sm:mt-0">{text}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}
