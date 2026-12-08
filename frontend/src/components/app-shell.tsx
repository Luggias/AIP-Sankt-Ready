import type { ReactNode } from "react"

import { SiteHeader } from "@/components/site-header"
import type { Format, Track } from "@/lib/auth"
import { languageName } from "@/lib/languages"
import { formatScore, SCORE_FIELDS, type Scores } from "@/lib/ratings"
import { label, type Person, trackLabel } from "@/lib/slots"
import { formatDay, formatMoment, formatTimeRange, HOME_ZONE, isAbroad } from "@/lib/time"

/** Frame of the pages for logged-in students. */
export function AppShell({ title, intro, children }: { title: string; intro?: ReactNode; children: ReactNode }) {
  return (
    <div className="min-h-svh">
      <SiteHeader />
      <main className="mx-auto max-w-[1200px] px-4 pt-10 pb-24 sm:px-6 sm:pt-14">
        <h1 className="max-w-3xl text-title font-normal text-balance">{title}</h1>
        {intro && <p className="mt-4 max-w-2xl leading-relaxed text-muted-foreground">{intro}</p>}
        <div className="mt-10">{children}</div>
      </main>
    </div>
  )
}

export function EmptyState({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="self-start rounded-[1.5rem] border border-dashed px-6 py-10">
      <p className="font-medium">{title}</p>
      <p className="mt-2 max-w-md text-sm leading-relaxed text-muted-foreground">{children}</p>
    </div>
  )
}

/**
 * When a session takes place, in the viewer's time zone. For a viewer outside St. Gallen
 * (exchange semester), the St. Gallen time follows, because the partner is usually there.
 * Since #49 also the track and the languages of the slot; slots published before have neither.
 */
export function SessionTime({
  start,
  minutes,
  format,
  online,
  track = null,
  languages = [],
}: {
  start: string
  minutes: number
  format: Format
  online: boolean
  track?: Track | null
  languages?: string[]
}) {
  const details = [
    label(format),
    track && label(track),
    languages.map(languageName).join(", "),
    online ? "Online" : "In person",
  ]
  return (
    <p className="text-lg tabular-nums">
      {formatTimeRange(start, minutes)}
      <span className="ml-3 text-sm text-muted-foreground">{details.filter(Boolean).join(" · ")}</span>
      {isAbroad && (
        <span className="mt-0.5 block text-sm text-muted-foreground">
          {formatDay(start, HOME_ZONE) !== formatDay(start) && `${formatDay(start, HOME_ZONE)}, `}
          {formatTimeRange(start, minutes, HOME_ZONE)} in St. Gallen
        </span>
      )}
    </p>
  )
}

/** FR-12 (review of PR #8): until when both must agree to the setup, or the session is cancelled. */
export function Deadline({ iso }: { iso: string }) {
  return (
    <p className="text-sm text-muted-foreground">
      Agree by {formatMoment(iso)}
      {isAbroad && ` (${formatMoment(iso, HOME_ZONE)} in St. Gallen)`}, or the session is cancelled automatically.
    </p>
  )
}

/**
 * The same summary of a person everywhere a slot or session is shown (review of PR #5 by CS 1):
 * name, programme, what they prepare for (if given), and tracks and languages. The format belongs to
 * each slot (Session 2), so it is shown with the time, not here.
 */
/** `name`: what stands for the name, e.g. the button of the card in the search (#51). */
export function PersonSummary({ prefix, person, name }: { prefix?: string; person: Person; name?: ReactNode }) {
  if (person.deleted) {
    // #52: nothing left to show but that the account is gone
    return (
      <p className="mt-1 text-sm text-muted-foreground">
        {prefix && `${prefix} `}a deleted account
      </p>
    )
  }
  const names = new Intl.DisplayNames(["en"], { type: "language" })
  const tags = [
    ...person.tracks.map((t) => trackLabel(t, person.other_track)),
    ...person.languages.map((l) => names.of(l) ?? l),
  ]
  return (
    <div className="mt-1 grid gap-1.5 text-sm text-muted-foreground">
      <p>
        {prefix && `${prefix} `}
        {name ?? <span className="font-medium text-foreground">{person.name}</span>}, {person.programme}
      </p>
      {person.target_firms.length > 0 && <p>Preparing for {person.target_firms.join(", ")}</p>}
      {person.scores && <ScoreLine scores={person.scores} count={person.ratings_count} />}
      <ul className="flex flex-wrap gap-1.5" aria-label={`${person.name}: tracks and languages`}>
        {tags.map((tag) => (
          <li key={tag} className="rounded-full bg-muted px-2.5 py-0.5 text-xs">
            {tag}
          </li>
        ))}
      </ul>
    </div>
  )
}

/** FR-15: the averages others gave, from 3 ratings on (performance stays private, FR-16). */
export function ScoreLine({ scores, count }: { scores: Scores; count?: number | null }) {
  return (
    <p aria-label="Average ratings from 1 to 5">
      {SCORE_FIELDS.filter((f) => f.key !== "performance")
        .map((f) => `${f.label} ${formatScore(scores[f.key as keyof Scores])}`)
        .join(" · ")}
      {count ? <span className="text-muted-foreground"> · from {count} ratings</span> : null}
    </p>
  )
}
