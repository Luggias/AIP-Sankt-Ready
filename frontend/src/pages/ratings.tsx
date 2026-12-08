import { Link } from "react-router"

import { AppShell, EmptyState, ScoreLine } from "@/components/app-shell"
import { Loading } from "@/components/loading"
import { RatingsChart } from "@/components/ratings-chart"
import { ReceivedList } from "@/components/received-ratings"
import { errorMessage, type Track, useMe } from "@/lib/auth"
import {
  type CriterionStat,
  type Focus,
  formatScore,
  sessionToPractise,
  type SubSheet,
  useReceived,
  useSubSheet,
} from "@/lib/ratings"
import { label, trackLabel } from "@/lib/slots"

/**
 * #53 (weekly of 2.12.2026): the ratings the student received. What others see (FR-15), the scores over time, the
 * criteria of the feedback sheet with their means, and what to work on: the two weakest criteria by fixed rules
 * (no LLM), with what a 5 looks like and the newest comments. Only the student sees this page (FR-16); the server
 * computes the means from the revealed ratings.
 */
export function RatingsPage() {
  const received = useReceived()
  const sheetQuery = useSubSheet()
  const profile = useMe().data?.profile
  const myTracks = profile?.tracks ?? []
  const sheet = sheetQuery.data
  const data = received.data
  const scored = data?.ratings.filter((r) => !r.no_show) ?? []
  return (
    <AppShell
      title="Your ratings"
      intro="What your partners gave you. A rating shows here once you rated that session too, or 7 days after it."
    >
      {received.isPending && <Loading label="Loading your ratings…" />}
      {received.isError && <p className="text-destructive">{errorMessage(received.error)}</p>}
      {data && (
        <div className="grid max-w-3xl gap-14">
          <section aria-labelledby="public" className="grid gap-2">
            <h2 id="public" className="text-xl font-medium tracking-[-0.02em]">
              What others see
            </h2>
            {data.scores ? (
              <ScoreLine scores={data.scores} />
            ) : (
              <p className="text-muted-foreground">Others see your averages from 3 ratings on.</p>
            )}
            <p className="text-sm text-muted-foreground">
              Everything else on this page is only for you: the performance, the feedback sheet and the summaries.
            </p>
          </section>

          <section aria-labelledby="history" className="grid gap-4">
            <h2 id="history" className="text-xl font-medium tracking-[-0.02em]">
              Over time
            </h2>
            {scored.length >= 2 ? (
              <RatingsChart ratings={scored} />
            ) : (
              <EmptyState title="Not enough ratings yet">The charts show up from 2 ratings with scores.</EmptyState>
            )}
          </section>

          <section aria-labelledby="focus" className="grid gap-4">
            <h2 id="focus" className="text-xl font-medium tracking-[-0.02em]">
              What to work on
            </h2>
            {data.focus.length > 0 && !sheet ? (
              <p className="text-muted-foreground">
                {sheetQuery.isError ? "The feedback sheet could not be loaded. Try again later." : "Loading…"}
              </p>
            ) : data.focus.length > 0 && sheet ? (
              <ul className="grid gap-4">
                {data.focus.map((f) => (
                  <FocusItem key={f.key} focus={f} sheet={sheet} myTracks={myTracks} otherTrack={profile?.other_track} />
                ))}
              </ul>
            ) : data.focus_possible ? (
              // decision Lukas (8.12.2026): only a mean below 4 is something to work on; the server knows the minimum
              <EmptyState title="Nothing to work on right now">
                Every point with enough scores is at 4 or above. Points below 4 show up here.
              </EmptyState>
            ) : (
              <EmptyState title="Not enough data yet">
                Your weakest points show up once a point of the feedback sheet has a few scores.
              </EmptyState>
            )}
          </section>

          {data.criteria.length > 0 && sheet && (
            <section aria-labelledby="criteria" className="grid gap-4">
              <h2 id="criteria" className="text-xl font-medium tracking-[-0.02em]">
                Feedback sheet, all points
              </h2>
              <ul className="grid gap-3">
                {data.criteria.map((c) => (
                  <CriterionItem
                    key={c.key}
                    stat={c}
                    sheet={sheet}
                    weak={data.focus.some((f) => f.key === c.key)}
                  />
                ))}
              </ul>
            </section>
          )}

          <section aria-labelledby="received" className="grid gap-4">
            <h2 id="received" className="text-xl font-medium tracking-[-0.02em]">
              Every rating
            </h2>
            <ReceivedList ratings={data.ratings} />
          </section>
        </div>
      )}
    </AppShell>
  )
}

const scores = (n: number) => `${n} ${n === 1 ? "score" : "scores"}`

function FocusItem({
  focus,
  sheet,
  myTracks,
  otherTrack,
}: {
  focus: Focus
  sheet: SubSheet
  myTracks: Track[]
  otherTrack?: string | null // the name of «Other» (#51), as everywhere else
}) {
  const criterion = sheet.criteria[focus.key]
  const session = sessionToPractise(focus, myTracks, sheet.general) // format and track (review of #70)
  if (!criterion) return null
  return (
    <li className="grid gap-2 rounded-2xl border px-5 py-4">
      <p className="flex items-baseline justify-between gap-4">
        <span className="font-medium">{criterion.label}</span>
        <span className="text-sm text-muted-foreground tabular-nums">
          {formatScore(focus.mean)} / 5 from {scores(focus.count)}
        </span>
      </p>
      {focus.tip && (
        <p className="text-sm">
          <span className="font-medium">How to practise: </span>
          {focus.tip}
        </p>
      )}
      <p className="text-sm">
        <span className="text-muted-foreground">A 5 looks like this: </span>
        {criterion.high}
      </p>
      {session && (
        <Link
          to={`/find?${new URLSearchParams({ format: session.format, track: session.track })}`}
          className="justify-self-start text-sm underline underline-offset-4"
        >
          Book a {label(session.format).toLowerCase()} session for {trackLabel(session.track, otherTrack)} to practise it
        </Link>
      )}
      {focus.comments.length > 0 && (
        <ul className="grid gap-1 border-l-2 pl-3 text-sm text-muted-foreground">
          {focus.comments.map((c, i) => (
            <li key={i} className="break-words whitespace-pre-line">
              {c}
            </li>
          ))}
        </ul>
      )}
    </li>
  )
}

/** `weak`: one of the points to work on, in plum; the others in lavender (design review of CS 2). */
function CriterionItem({ stat, sheet, weak }: { stat: CriterionStat; sheet: SubSheet; weak: boolean }) {
  const criterion = sheet.criteria[stat.key]
  if (!criterion) return null
  return (
    <li className="grid gap-1.5">
      <p className="flex items-baseline justify-between gap-4 text-sm">
        <span className={weak ? "font-medium" : undefined}>{criterion.label}</span>
        <span className="text-muted-foreground tabular-nums">
          {formatScore(stat.mean)} from {scores(stat.count)}
        </span>
      </p>
      {/* 1 is the empty bar, 5 the full one */}
      <div className="h-1.5 rounded-full bg-muted" aria-hidden>
        <div
          className={`h-full rounded-full ${weak ? "bg-primary" : "bg-chart-2"}`}
          style={{ width: `${((stat.mean - 1) / 4) * 100}%` }}
        />
      </div>
    </li>
  )
}
