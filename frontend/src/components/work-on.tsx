import { Link } from "react-router"

import { Button } from "@/components/ui/button"
import type { Format } from "@/lib/auth"
import { type Focus, formatScore, useReceived, useSubSheet } from "@/lib/ratings"
import { label } from "@/lib/slots"

/**
 * #53 (decision Lukas, 8.12.2026): the weakest points of the feedback sheet outside the ratings page, so they are
 * seen without opening it. Nothing while there are none (fewer than 2 scores per point) or while loading.
 */
function useWeakest(): { focus: Focus[]; name: (key: string) => string } | null {
  const received = useReceived()
  const sheet = useSubSheet().data
  const focus = received.data?.focus.filter((f) => sheet?.criteria[f.key]) ?? []
  if (!sheet || focus.length === 0) return null
  return { focus, name: (key) => sheet.criteria[key].label }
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
 * Book a slot: the first weak point that one format trains (Mental math: technical), with a button to that format
 * when another one is chosen. Points of every sheet (presence, communication) need no hint here.
 */
export function PracticeHint({ format, onFormat }: { format: Format; onFormat: (format: Format) => void }) {
  const weakest = useWeakest()
  const point = weakest?.focus.find((f) => f.formats.length === 1)
  if (!weakest || !point) return null
  const trains = point.formats[0]
  return (
    <div className="mb-8 grid max-w-3xl justify-items-start gap-2 rounded-2xl border px-5 py-4 text-sm">
      <p>
        <span className="font-medium">{weakest.name(point.key)}</span> is one of your weakest points (
        {formatScore(point.mean)} / 5). {label(trains)} sessions train it.
      </p>
      {format !== trains && (
        <Button variant="outline" size="sm" onClick={() => onFormat(trains)}>
          Show {label(trains).toLowerCase()} slots
        </Button>
      )}
    </div>
  )
}
