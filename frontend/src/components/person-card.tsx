import { Fragment, type PointerEvent, type ReactNode, useEffect, useRef, useState } from "react"

import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { formatTiers } from "@/lib/firms"
import { languageName } from "@/lib/languages"
import { GPAS, programmeLabel } from "@/lib/profile"
import { formatScore, RATED_FIELDS, type Scores } from "@/lib/ratings"
import { type Person, type PersonCard, trackLabel } from "@/lib/slots"

/*
 * #51: the profile card in "Book a slot". The name is a button: a mouse opens the card by
 * pointing at it, a keyboard with Enter (focus moves into the card, so the LinkedIn link can be
 * reached; Escape closes it), a finger by tapping. What it shows comes only from the search
 * (PersonCardOut); internships as counts per tier, never the firms.
 */

const OPEN_MS = 250 // a pointer passing over a name does not open its card
const CLOSE_MS = 150 // time to move from the name into the card

/**
 * UI review of CS 2 (decision Lukas, 8.12.2026): the partner's name opens the same card everywhere
 * it stands on its own (not inside a link, like a row of the overview). A deleted account has no
 * card, only its name; so has a partner after the session, when the server sends no card (review of
 * #75 by CS 1).
 */
export function PartnerName({ person }: { person: Person | PersonCard }) {
  if (person.deleted || !hasCard(person)) return <span className="font-medium text-foreground">{person.name}</span>
  return <PersonCardButton person={person} />
}

const hasCard = (person: Person | PersonCard): person is PersonCard => "semester" in person

export function PersonCardButton({ person }: { person: PersonCard }) {
  const [open, setOpen] = useState(false)
  const timer = useRef<number | undefined>(undefined)
  const byHover = useRef(false)
  const content = useRef<HTMLDivElement>(null)

  useEffect(() => () => window.clearTimeout(timer.current), [])

  // Only a mouse hovers; touch and pen get pointer events too, but they tap.
  const hover = (next: boolean) => (event: PointerEvent) => {
    if (event.pointerType !== "mouse") return
    window.clearTimeout(timer.current)
    // Opened by a click, Enter or a tap: it stays until Escape or a click outside, also when the
    // mouse moves away (the focus may be in it, on the LinkedIn link).
    if (!next && open && !byHover.current) return
    timer.current = window.setTimeout(
      () => {
        if (next && !open) byHover.current = true
        setOpen(next)
      },
      next ? OPEN_MS : CLOSE_MS,
    )
  }

  return (
    <Popover
      open={open}
      onOpenChange={(next) => {
        window.clearTimeout(timer.current)
        if (next) byHover.current = false
        setOpen(next)
      }}
    >
      <PopoverTrigger asChild>
        <button
          type="button"
          className="rounded-sm font-medium text-foreground underline decoration-dotted underline-offset-4 outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
          onPointerEnter={hover(true)}
          onPointerLeave={hover(false)}
          onClick={(event) => {
            if (!open || !byHover.current) return // Radix opens or closes it
            // The card is open because the pointer rests on the name. A click keeps it open (a
            // second one closes it); Enter (detail 0) moves the focus into it, to the LinkedIn link.
            event.preventDefault()
            byHover.current = false
            if (event.detail === 0) content.current?.focus()
          }}
        >
          {person.name}
        </button>
      </PopoverTrigger>
      <PopoverContent
        align="start"
        ref={content}
        tabIndex={-1}
        className="w-80 gap-3 p-4"
        aria-label={`Profile of ${person.name}`}
        onPointerEnter={hover(true)}
        onPointerLeave={hover(false)}
        // Opened and closed by pointing: the focus stays where it was, e.g. in a filter field.
        onOpenAutoFocus={(event) => byHover.current && event.preventDefault()}
        onCloseAutoFocus={(event) => byHover.current && event.preventDefault()}
      >
        <CardBody person={person} />
      </PopoverContent>
    </Popover>
  )
}

function CardBody({ person }: { person: PersonCard }) {
  const tiers = formatTiers({ 1: person.internships_tier1, 2: person.internships_tier2, 3: person.internships_tier3 })
  const gpa = GPAS.find((g) => g.value === (person.gpa ?? "none"))?.label
  return (
    <>
      <div>
        <p className="font-medium">{person.name}</p>
        <p className="text-muted-foreground">
          {programmeLabel(person)}, semester {person.semester}
        </p>
        {person.university && <p className="text-muted-foreground">{person.university}</p>}
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5">
        <Row term="Tracks">{person.tracks.map((t) => trackLabel(t, person.other_track)).join(", ")}</Row>
        <Row term="Languages">{person.languages.map(languageName).join(", ")}</Row>
        {person.target_firms.length > 0 && <Row term="Preparing for">{person.target_firms.join(", ")}</Row>}
        <Row term="Internships">{tiers || "None yet"}</Row>
        <Row term="GPA">{gpa}</Row>
      </dl>
      {/* every write goes through app/services/linkedin.py; a link put into the database another
          way is not shown */}
      {person.linkedin_url?.startsWith("https://www.linkedin.com/in/") && (
        <a
          href={person.linkedin_url}
          target="_blank"
          rel="noopener noreferrer"
          className="self-start underline underline-offset-4"
        >
          LinkedIn profile
        </a>
      )}
      {person.scores && <ScoreBars scores={person.scores} count={person.ratings_count} />}
    </>
  )
}

/** The bar spans the scale from 1 to 5, so a 1.0 is empty (review CS 2 of #81). */
const barWidth = (score: number) => `${Math.min(100, Math.max(0, ((score - 1) / 4) * 100))}%`

/**
 * FR-15 in the card: the three averages as thin bars, small and last (wish CS 1, 9.12.2026). The number
 * stays next to each bar; elsewhere the averages remain one line of text (ScoreLine).
 */
function ScoreBars({ scores, count }: { scores: Scores; count?: number | null }) {
  return (
    <div className="grid gap-1.5 border-t pt-3 text-xs">
      <p className="text-muted-foreground">{count ? `Average from ${count} ratings` : "Average ratings"}</p>
      <dl className="grid grid-cols-[auto_1fr_auto] items-center gap-x-2.5 gap-y-1">
        {RATED_FIELDS.map((field) => (
          <Fragment key={field.key}>
            <dt className="text-muted-foreground">{field.label}</dt>
            <dd aria-hidden className="h-1.5 overflow-hidden rounded-full bg-muted">
              <div
                className="h-full rounded-full bg-primary/70"
                style={{ width: barWidth(scores[field.key]) }}
              />
            </dd>
            <dd className="tabular-nums">
              {formatScore(scores[field.key])}
              <span className="sr-only"> out of 5</span>
            </dd>
          </Fragment>
        ))}
      </dl>
    </div>
  )
}

function Row({ term, children }: { term: string; children: ReactNode }) {
  return (
    <>
      <dt className="text-muted-foreground">{term}</dt>
      <dd>{children}</dd>
    </>
  )
}
