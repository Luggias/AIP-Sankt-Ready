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

/** Overview: «Work on: Mental math (2.5) and Communication (2.7)», with a link to the tips. */
export function WorkOnNotice() {
  const weakest = useWeakest()
  if (!weakest) return null
  const points = weakest.focus.map((f) => `${weakest.name(f.key)} (${formatScore(f.mean)})`).join(" and ")
  return (
    <section
      aria-labelledby="work-on"
      className="mb-10 flex max-w-2xl flex-wrap items-center justify-between gap-x-6 gap-y-2 rounded-2xl border px-5 py-4"
    >
      <p id="work-on" className="text-sm">
        <span className="font-medium">Work on: </span>
        {points}, from the feedback your partners gave you.
      </p>
      <Link to="/ratings" className="text-sm underline underline-offset-4">
        How to practise
      </Link>
    </section>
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
    <div className="mb-8 grid max-w-3xl justify-items-start gap-2 rounded-2xl border px-5 py-4 text-sm">
      <p>
        <span className="font-medium">{weakest.name(point.key)}</span> is one of your weakest points (
        {formatScore(point.mean)} / 5). {kind[0].toUpperCase() + kind.slice(1)} train it
        {shown ? ", and the filters show them." : "."}
      </p>
      {!shown && (
        <Button variant="outline" size="sm" onClick={() => onChange(session)}>
          Show {kind.replace(" sessions", " slots")}
        </Button>
      )}
    </div>
  )
}
