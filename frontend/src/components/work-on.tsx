import { Target } from "lucide-react"
import { type ReactNode, useId } from "react"
import { Link } from "react-router"

import { Button } from "@/components/ui/button"
import { type Format, type Track, useMe } from "@/lib/auth"
import { type Focus, formatScore, type SessionKind, sessionToPractise, useReceived, useSubSheet } from "@/lib/ratings"
import { label, trackLabel } from "@/lib/slots"

/**
 * #53 (decision Lukas, 8.12.2026): the weakest points of the feedback sheet outside the ratings page, so they are
 * seen without opening it. Nothing while there are none (fewer than 2 scores per point) or while loading.
 */
function useWeakest(): { focus: Focus[]; name: (key: string) => string; general: string[] } | null {
  const received = useReceived()
  const sheet = useSubSheet().data
  const focus = received.data?.focus.filter((f) => sheet?.criteria[f.key]) ?? []
  if (!sheet || focus.length === 0) return null
  return { focus, name: (key) => sheet.criteria[key].label, general: sheet.general }
}

/**
 * Design feedback of Lukas (8.12.2026): the tip is told apart at first glance, by a label that says what it is and
 * where it comes from, the points as chips with their mean, and one action. The same card in Overview and Book a slot.
 */
function TipCard({ className, children }: { className: string; children: ReactNode }) {
  const id = useId()
  return (
    <section
      aria-labelledby={id}
      className={`grid max-w-2xl justify-items-start gap-3 rounded-2xl border px-5 py-4 ${className}`}
    >
      <p id={id} className="flex items-center gap-2 text-sm font-medium text-primary">
        <Target aria-hidden className="size-4" />
        Tip from your ratings
      </p>
      {children}
    </section>
  )
}

function WorkOn({ points, name }: { points: Focus[]; name: (key: string) => string }) {
  return (
    <p className="flex flex-wrap items-center gap-2">
      Work on
      {points.map((f, i) => (
        <span
          key={f.key}
          className="inline-flex h-7 items-center gap-1.5 rounded-full bg-primary/10 px-3 text-sm font-medium text-primary"
        >
          {/* read as «Creativity, 3.8 / 5 and Presence, …» (code review) */}
          {i > 0 && <span className="sr-only">and </span>}
          {name(f.key)}
          <span className="sr-only">,</span>
          <span className="tabular-nums">{formatScore(f.mean)} / 5</span>
        </span>
      ))}
    </p>
  )
}

/** Overview: the weakest points, with a link to the tips on the ratings page. */
export function WorkOnNotice() {
  const weakest = useWeakest()
  if (!weakest) return null
  return (
    <TipCard className="mb-10">
      <WorkOn points={weakest.focus} name={weakest.name} />
      <p className="text-sm text-muted-foreground">Your lowest means from the feedback of your partners.</p>
      <Button asChild variant="outline" size="sm">
        <Link to="/ratings">How to practise</Link>
      </Button>
    </TipCard>
  )
}

/**
 * Book a slot: the first weak point a session of the student's tracks trains (Mental math: technical, consulting),
 * with a button that sets format and track when the filters show another kind of session (review of #70 by CS 1:
 * the format alone booked sessions whose sheet does not have the point).
 */
export function PracticeHint({
  format,
  track,
  onChange,
}: {
  format: Format
  track: Track
  onChange: (session: SessionKind) => void
}) {
  const weakest = useWeakest()
  const profile = useMe().data?.profile
  const myTracks = profile?.tracks ?? []
  const current = { format, track }
  const found = weakest?.focus
    .map((f) => ({ f, session: sessionToPractise(f, myTracks, weakest.general, current) }))
    .find((x) => x.session)
  if (!weakest || !found?.session) return null
  const { f: point, session } = found
  const kind = `${label(session.format).toLowerCase()} sessions for ${trackLabel(session.track, profile?.other_track)}`
  const shown = session.format === format && session.track === track
  return (
    <TipCard className="mb-8">
      <WorkOn points={[point]} name={weakest.name} />
      <p className="text-sm text-muted-foreground">
        {kind[0].toUpperCase() + kind.slice(1)} train it{shown ? ", and the filters show them." : "."}
      </p>
      {!shown && (
        <Button variant="outline" size="sm" onClick={() => onChange(session)}>
          Show {kind.replace(" sessions", " slots")}
        </Button>
      )}
    </TipCard>
  )
}
