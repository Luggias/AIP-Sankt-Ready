import type { LucideIcon } from "lucide-react"
import { Clock, Languages, MapPin, Video } from "lucide-react"
import type { ReactNode } from "react"

import { FORMAT_ICON } from "@/components/icons"
import { PartnerName } from "@/components/person-card"
import { RIDGE } from "@/components/ridge-progress"
import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"
import type { Format, Track } from "@/lib/auth"
import { languageName } from "@/lib/languages"
import { programmeLabel } from "@/lib/profile"
import { formatScore, RATED_FIELDS, type Scores } from "@/lib/ratings"
import { label, type Person, type PersonCard, trackLabel } from "@/lib/slots"
import { formatDay, formatMoment, formatTimeRange, HOME_ZONE, isAbroad } from "@/lib/time"

/** Frame of the pages for logged-in students. */
/** `aside`: something small next to the title, such as the blacklist points of the overview. */
export function AppShell({
  title,
  intro,
  aside,
  children,
}: {
  title: string
  intro?: ReactNode
  aside?: ReactNode
  children: ReactNode
}) {
  return (
    <div className="flex min-h-svh flex-col">
      <SiteHeader />
      <main className="mx-auto w-full max-w-[1200px] px-4 pt-10 pb-24 sm:px-6 sm:pt-14">
        <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
          <h1 className="max-w-3xl text-title font-normal text-balance">{title}</h1>
          {aside}
        </div>
        {intro && <p className="mt-4 max-w-2xl leading-relaxed text-muted-foreground">{intro}</p>}
        <div className="mt-10">{children}</div>
      </main>
      <SiteFooter />
    </div>
  )
}

export function EmptyState({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="self-start rounded-[1.5rem] border border-dashed px-6 py-10">
      {/* the ridge of the onboarding, quiet: an empty place, not an error (design review of CS 2) */}
      <svg aria-hidden viewBox="0 -4 680 54" className="mb-5 h-5 w-36 overflow-visible">
        <path d={RIDGE} fill="none" stroke="var(--chart-2)" strokeWidth={6} strokeLinecap="round" />
      </svg>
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
  const kind = [label(format), track && label(track)].filter(Boolean).join(", ")
  return (
    <div className="grid gap-1">
      <p className="text-lg tabular-nums">{formatTimeRange(start, minutes)}</p>
      <p className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted-foreground">
        <Detail icon={FORMAT_ICON[format]}>{kind}</Detail>
        {languages.length > 0 && <Detail icon={Languages}>{languages.map(languageName).join(", ")}</Detail>}
        <Detail icon={online ? Video : MapPin}>{online ? "Online" : "In person"}</Detail>
      </p>
      {isAbroad && (
        <p className="text-sm text-muted-foreground">
          {formatDay(start, HOME_ZONE) !== formatDay(start) && `${formatDay(start, HOME_ZONE)}, `}
          {formatTimeRange(start, minutes, HOME_ZONE)} in St. Gallen
        </p>
      )}
    </div>
  )
}

/** A detail with its icon, so the line can be scanned without reading it (design proposal of CS 2). */
function Detail({ icon: Icon, children }: { icon: LucideIcon; children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <Icon aria-hidden className="size-3.5 shrink-0" />
      {children}
    </span>
  )
}

/** FR-12 (review of PR #8): until when both must agree to the setup, or the session is cancelled. */
export function Deadline({ iso }: { iso: string }) {
  return (
    <p className="flex items-start gap-1.5 text-sm text-muted-foreground">
      <Clock aria-hidden className="mt-[0.2em] size-3.5 shrink-0" />
      <span>
        Agree by {formatMoment(iso)}
        {isAbroad && ` (${formatMoment(iso, HOME_ZONE)} in St. Gallen)`}, or the session is cancelled automatically.
      </span>
    </p>
  )
}

/**
 * The same summary of a person everywhere a slot or session is shown (review of PR #5 by CS 1):
 * name, programme, what they prepare for (if given), and tracks and languages. The format belongs to
 * each slot (Session 2), so it is shown with the time, not here.
 */
/** The name opens the person's card, as in the search (#51; since the UI review of CS 2 also for a partner until
 * the session ended). */
export function PersonSummary({ prefix, person }: { prefix?: string; person: Person | PersonCard }) {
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
        <PartnerName person={person} />, {programmeLabel(person)}
        {person.university && `, ${person.university}`}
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
      {RATED_FIELDS.map((f) => `${f.label} ${formatScore(scores[f.key])}`)
        .join(", ")}
      {count ? <span className="text-muted-foreground">, from {count} ratings</span> : null}
    </p>
  )
}
