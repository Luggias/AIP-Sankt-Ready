import { type FormEvent, type ReactNode, useId, useState } from "react"
import { Link } from "react-router"

import { TimeInput } from "@/components/date-time"
import { Choices, FormError } from "@/components/form"
import { SlotTopicFields } from "@/components/slot-topic"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Label } from "@/components/ui/label"
import { errorMessage, type Format } from "@/lib/auth"
import { type CalendarState, type Window, WEEKDAYS, useCalendar, useProposals, useSetAvailability } from "@/lib/calendar"
import { DURATIONS, FORMATS, label, usePublishSlot, useSlotTopic } from "@/lib/slots"
import { byDay, formatMoment, formatTimeRange, isAbroad } from "@/lib/time"

/**
 * FR-33 on the page Publish slots (#49, weekly of 2.12.2026; it was on the calendar page before):
 * weekly windows, then the free times of the connected calendar to publish. The calendar itself is
 * connected on the calendar page.
 */
export function CalendarProposals() {
  const id = useId()
  const calendar = useCalendar()
  return (
    <section aria-labelledby={id} className="grid max-w-3xl content-start gap-4">
      <h2 id={id} className="text-xl font-medium tracking-[-0.02em]">
        Propose slots from your calendar
      </h2>
      {calendar.isPending && <p className="text-sm text-muted-foreground">Loading…</p>}
      {calendar.isError && <p className="text-sm text-destructive">{errorMessage(calendar.error)}</p>}
      {calendar.data &&
        (calendar.data.connected ? (
          <Availability state={calendar.data} />
        ) : (
          <p className="text-sm text-muted-foreground">
            Connect your calendar on the{" "}
            <Link to="/calendar" className="text-foreground underline underline-offset-4">
              calendar page
            </Link>
            , and Sankt Ready proposes slots when you are free.
          </p>
        ))}
    </section>
  )
}

const short = (time: string) => time.slice(0, 5)

/** FR-33: weekly windows, then the proposed slots to publish. */
function Availability({ state }: { state: CalendarState }) {
  const save = useSetAvailability()
  const [windows, setWindows] = useState<Window[]>(() =>
    state.windows.length
      ? state.windows.map((w) => ({ ...w, earliest: short(w.earliest), latest: short(w.latest) }))
      : [{ weekday: 1, earliest: "14:00", latest: "18:00" }],
  )
  const [format, setFormat] = useState<Format>(state.format ?? "case_study")
  const [minutes, setMinutes] = useState(String(state.minutes ?? DURATIONS[state.format ?? "case_study"][0]))
  const lengths = DURATIONS[format]

  function chooseFormat(next: Format) {
    setFormat(next)
    if (!DURATIONS[next].includes(Number(minutes))) setMinutes(String(DURATIONS[next][0]))
  }
  const change = (i: number, patch: Partial<Window>) =>
    setWindows(windows.map((w, j) => (j === i ? { ...w, ...patch } : w)))

  function submit(event: FormEvent) {
    event.preventDefault()
    save.mutate({ windows, minutes: Number(minutes), format })
  }

  return (
    <>
      <form onSubmit={submit} className="grid gap-5" noValidate>
        <p className="text-sm text-muted-foreground">
          When do you usually have time? {isAbroad ? "Times are St. Gallen time." : ""}
        </p>
        <div className="grid gap-3">
          {windows.map((w, i) => (
            <div
              key={i}
              className="grid grid-cols-[6.5rem_6.5rem_auto] items-start gap-2 sm:grid-cols-[1fr_6.5rem_6.5rem_auto]"
            >
              {/* Phones: the day gets its own row above the times. */}
              <div className="col-span-3 sm:col-span-1">
                <WeekdaySelect value={w.weekday} onChange={(weekday) => change(i, { weekday })} />
              </div>
              <TimeInput label="From" value={w.earliest} onChange={(earliest) => change(i, { earliest })} />
              <TimeInput label="To" value={w.latest} onChange={(latest) => change(i, { latest })} />
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="mt-7.5"
                aria-label={`Remove ${WEEKDAYS[w.weekday]} ${w.earliest}–${w.latest}`}
                onClick={() => setWindows(windows.filter((_, j) => j !== i))}
              >
                Remove
              </Button>
            </div>
          ))}
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="justify-self-start"
            onClick={() => setWindows([...windows, { weekday: 3, earliest: "14:00", latest: "18:00" }])}
          >
            Add a time window
          </Button>
        </div>
        <Choices
          legend="Format"
          multiple={false}
          options={FORMATS}
          value={[format]}
          onChange={([f]) => chooseFormat(f as Format)}
        />
        <Choices
          legend="Length"
          multiple={false}
          options={lengths.map((d) => ({ value: String(d), label: `${d} min` }))}
          value={[minutes]}
          onChange={([m]) => setMinutes(m)}
        />
        <FormError>{save.isError && errorMessage(save.error)}</FormError>
        <Button type="submit" className="justify-self-start" disabled={save.isPending}>
          {save.isPending ? "Saving…" : "Show free slots"}
        </Button>
      </form>
      {state.minutes && state.windows.length > 0 && <Proposals shown={save.submittedAt} />}
    </>
  )
}

function WeekdaySelect({ value, onChange }: { value: number; onChange: (weekday: number) => void }) {
  const id = useId()
  return (
    <div className="grid gap-2">
      <Label htmlFor={id}>Day</Label>
      <select
        id={id}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="h-11 w-full rounded-xl border border-input bg-background px-3 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm"
      >
        {WEEKDAYS.map((day, i) => (
          <option key={day} value={i}>
            {day}
          </option>
        ))}
      </select>
    </div>
  )
}

/**
 * The proposals of FR-33; the student picks which to publish (FR-4 rules apply as usual). Track and
 * languages are chosen once for all of them (#49). `shown`: when «Show free slots» was last
 * clicked; new windows clear the choice and the result of the last publishing (approval of #59).
 */
function Proposals({ shown }: { shown: number }) {
  const proposals = useProposals(true)
  const publish = usePublishSlot()
  const topic = useSlotTopic()
  const [chosen, setChosen] = useState<Set<string>>(new Set())
  const [online, setOnline] = useState(true)
  const [missing, setMissing] = useState(false)
  const [result, setResult] = useState<{ done: number; failed: string[] }>()
  const [lastShown, setLastShown] = useState(shown)
  if (shown !== lastShown) {
    setLastShown(shown)
    setChosen(new Set())
    setResult(undefined)
  }

  const toggle = (start: string) => {
    const next = new Set(chosen)
    if (next.has(start)) next.delete(start)
    else next.add(start)
    setChosen(next)
  }

  async function publishChosen() {
    const track = topic.track
    if (!track) {
      setMissing(true)
      return
    }
    const failed: string[] = []
    let done = 0
    for (const p of proposals.data!.filter((p) => chosen.has(p.start))) {
      try {
        await publish.mutateAsync({
          start: p.start,
          format: p.format,
          duration_minutes: p.duration_minutes,
          online,
          track,
          languages: topic.languages,
        })
        done += 1
      } catch (error) {
        failed.push(`${formatMoment(p.start)}: ${errorMessage(error)}`)
      }
    }
    setChosen(new Set())
    setMissing(false)
    setResult({ done, failed })
    proposals.refetch()
  }

  let list: ReactNode
  if (proposals.isPending) list = <p className="text-sm text-muted-foreground">Looking for free slots…</p>
  else if (proposals.isError) list = <p className="text-sm text-destructive">{errorMessage(proposals.error)}</p>
  else if (!proposals.data.length)
    // After publishing the last proposals the list is empty: the result stays (review CS 2 of #59).
    list = (
      <p className="text-sm text-muted-foreground">
        No free slot in these windows in the next four weeks: your calendar, your slots or your sessions take them.
      </p>
    )
  else
    list = (
      <>
        <p className="text-sm">
          Free in your calendar ({label(proposals.data[0].format)}, {proposals.data[0].duration_minutes} min).
          Choose the ones to publish.
        </p>
        {byDay(proposals.data).map((group) => (
          <fieldset key={group.day} className="grid gap-2">
            <legend className="mb-2 text-sm font-medium text-muted-foreground">{group.day}</legend>
            <div className="flex flex-wrap gap-2">
              {group.items.map((p) => (
                <label
                  key={p.start}
                  className={`cursor-pointer rounded-full border px-4 py-2 text-sm select-none has-focus-visible:ring-3 has-focus-visible:ring-ring/50 ${
                    chosen.has(p.start) ? "border-primary bg-primary text-primary-foreground" : "bg-background hover:bg-muted"
                  }`}
                >
                  <Checkbox className="sr-only" checked={chosen.has(p.start)} onCheckedChange={() => toggle(p.start)} />
                  {formatTimeRange(p.start, p.duration_minutes)}
                </label>
              ))}
            </div>
          </fieldset>
        ))}
        <SlotTopicFields topic={topic} missing={missing} />
        <Choices
          legend="Where"
          multiple={false}
          options={[
            { value: "online", label: "Online" },
            { value: "in-person", label: "In person" },
          ]}
          value={[online ? "online" : "in-person"]}
          onChange={([m]) => setOnline(m === "online")}
        />
      </>
    )

  // The status region stays in place, also while loading or without proposals, so a screen
  // reader announces what is put into it (approval of #59 by CS 2).
  return (
    <div className="grid gap-5">
      {list}
      <PublishResult result={result} />
      {proposals.isSuccess && proposals.data.length > 0 && (
        <Button className="justify-self-start" disabled={!chosen.size || publish.isPending} onClick={publishChosen}>
          {publish.isPending ? "Publishing…" : `Publish ${chosen.size || ""} slot${chosen.size === 1 ? "" : "s"}`}
        </Button>
      )}
    </div>
  )
}

/** Always mounted; visually hidden while empty, so it takes no row of the grid. */
function PublishResult({ result }: { result?: { done: number; failed: string[] } }) {
  return (
    <div role="status" className={result ? "grid gap-1 text-sm" : "sr-only"}>
      {result && result.done > 0 && (
        <p className="text-success">
          Published {result.done} slot{result.done === 1 ? "" : "s"}. They are now in your list above.
        </p>
      )}
      {result?.failed.map((f) => (
        <p key={f} className="text-destructive">
          {f}
        </p>
      ))}
    </div>
  )
}
