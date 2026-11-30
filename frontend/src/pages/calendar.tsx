import { type FormEvent, useId, useRef, useState } from "react"
import { Link } from "react-router"

import { AppShell } from "@/components/app-shell"
import { TimeInput } from "@/components/date-time"
import { Choices, Field, FormError } from "@/components/form"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { errorMessage, type Format } from "@/lib/auth"
import {
  type CalendarState,
  type Window,
  WEEKDAYS,
  useCalendar,
  useConnect,
  useCreateFeed,
  useDisconnect,
  useProposals,
  useSetAvailability,
  useSetInvitations,
  useStopFeed,
} from "@/lib/calendar"
import { DURATIONS, FORMATS, label, usePublishSlot } from "@/lib/slots"
import { byDay, formatMoment, formatTimeRange, isAbroad } from "@/lib/time"

/**
 * The student's calendar (CS 1). Sessions get into their calendar by invitations by e-mail
 * (FR-36, FR-37) or by subscribing to the own feed; their calendar's busy times come from the link
 * of a published calendar (FR-31, FR-32) and give proposed slots (FR-33). No sign-in with
 * Microsoft or Google: the HSG tenant does not allow calendar rights for other apps.
 */
export function CalendarPage() {
  const calendar = useCalendar()
  return (
    <AppShell
      title="Calendar"
      intro="Get your sessions into your own calendar, and let Sankt Ready propose slots when your calendar is free."
    >
      {calendar.isPending && <p className="text-muted-foreground">Loading…</p>}
      {calendar.isError && <p className="text-destructive">{errorMessage(calendar.error)}</p>}
      {calendar.data && (
        <div className="grid max-w-3xl gap-14">
          <Sessions state={calendar.data} />
          <BusyTimes state={calendar.data} />
          {calendar.data.connected && <Availability state={calendar.data} />}
        </div>
      )}
    </AppShell>
  )
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  const id = useId()
  return (
    <section aria-labelledby={id} className="grid content-start gap-4">
      <h2 id={id} className="text-xl font-medium tracking-[-0.02em]">
        {title}
      </h2>
      {children}
    </section>
  )
}

/** FR-36, FR-37: invitations by e-mail, or the own feed to subscribe to. */
function Sessions({ state }: { state: CalendarState }) {
  const create = useCreateFeed()
  const stop = useStopFeed()
  const invitations = useSetInvitations()
  const [copied, setCopied] = useState<"yes" | "manual">()
  const link = useRef<HTMLElement>(null)

  async function copy(url: string) {
    try {
      await navigator.clipboard.writeText(url)
      setCopied("yes")
    } catch {
      // The browser refused the clipboard (review): select the link, so Cmd/Ctrl+C copies it.
      const range = document.createRange()
      if (link.current) range.selectNodeContents(link.current)
      window.getSelection()?.removeAllRanges()
      window.getSelection()?.addRange(range)
      setCopied("manual")
    }
  }

  return (
    <Section title="Your sessions in your calendar">
      <p className="text-sm text-muted-foreground">
        {state.invitations
          ? "You get a calendar invitation by e-mail for every booking. Changes to the setup update it, and a cancellation removes it."
          : "You get no calendar invitations by e-mail: your sessions come from your Sankt Ready calendar feed."}
      </p>
      {!state.feed ? (
        <div className="grid justify-items-start gap-2">
          <p className="text-sm">
            Prefer a separate calendar? Subscribe to your own Sankt Ready feed with all your sessions.
          </p>
          <Button variant="outline" size="sm" disabled={create.isPending} onClick={() => create.mutate()}>
            Create my calendar link
          </Button>
        </div>
      ) : (
        <div className="grid gap-4 rounded-2xl bg-muted px-5 py-4 text-sm">
          {state.feed_url ? (
            <div className="grid gap-2">
              <p className="font-medium">Your calendar link. Copy it now: it is shown only once.</p>
              <code ref={link} className="rounded-lg bg-background px-3 py-2 text-xs break-all">
                {state.feed_url}
              </code>
              <div className="flex flex-wrap items-center gap-2">
                <Button size="sm" onClick={() => copy(state.feed_url!)}>
                  {copied === "yes" ? "Copied" : "Copy link"}
                </Button>
                <span className="text-muted-foreground" role="status">
                  {copied === "manual"
                    ? "Your browser does not let us copy. The link is selected: copy it with Cmd+C or Ctrl+C."
                    : "Keep it to yourself, like a password."}
                </span>
              </div>
              <ul className="list-disc pl-5 text-muted-foreground">
                <li>Outlook: Calendar → Add calendar → Subscribe from web.</li>
                <li>Google Calendar: Other calendars → + → From URL.</li>
                <li>Apple Calendar: File → New Calendar Subscription.</li>
              </ul>
              <p className="text-muted-foreground">
                Outlook and Google read subscribed calendars only every few hours; invitations by e-mail are faster.
              </p>
            </div>
          ) : (
            <p>Your calendar link is active. Lost it? Create a new one: the old link stops working.</p>
          )}
          <label className="flex items-start gap-3">
            <input
              type="checkbox"
              className="mt-1 size-4 accent-primary"
              checked={state.invitations}
              disabled={invitations.isPending}
              onChange={(e) => invitations.mutate(e.target.checked)}
            />
            <span>
              Also send me calendar invitations by e-mail
              <span className="block text-muted-foreground">
                With both, every session appears twice in your calendar.
              </span>
            </span>
          </label>
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" size="sm" disabled={create.isPending} onClick={() => create.mutate()}>
              Create a new link
            </Button>
            <Button variant="ghost" size="sm" disabled={stop.isPending} onClick={() => stop.mutate()}>
              Stop the feed
            </Button>
          </div>
        </div>
      )}
      <FormError>
        {(create.isError && errorMessage(create.error)) ||
          (stop.isError && errorMessage(stop.error)) ||
          (invitations.isError && errorMessage(invitations.error))}
      </FormError>
    </Section>
  )
}

/** FR-31, FR-32: connect the calendar by the link of a published calendar. */
function BusyTimes({ state }: { state: CalendarState }) {
  const connect = useConnect()
  const disconnect = useDisconnect()
  const [url, setUrl] = useState("")
  const [consent, setConsent] = useState(false)
  const consentId = useId()

  function submit(event: FormEvent) {
    event.preventDefault()
    connect.mutate(url, { onSuccess: () => setUrl("") })
  }

  if (state.connected) {
    return (
      <Section title="Your busy times">
        <div className="grid justify-items-start gap-3 rounded-2xl bg-muted px-5 py-4 text-sm">
          <p>
            Your calendar is connected.{" "}
            {state.synced_at ? `Last read ${formatMoment(state.synced_at)}.` : ""} Sankt Ready reads only when you
            are busy in the next four weeks, never what you do.
          </p>
          {state.error && (
            <p role="alert" className="text-destructive">
              It could not be read the last time: {state.error}
            </p>
          )}
          <Button variant="outline" size="sm" disabled={disconnect.isPending} onClick={() => disconnect.mutate()}>
            Disconnect and delete my busy times
          </Button>
          <FormError>{disconnect.isError && errorMessage(disconnect.error)}</FormError>
        </div>
      </Section>
    )
  }

  return (
    <Section title="Your busy times">
      <p className="text-sm text-muted-foreground">
        Connect your calendar, and Sankt Ready proposes slots when you are free and warns you when an open slot
        clashes with your calendar. It reads only when you are busy, never titles or participants.
      </p>
      <details className="rounded-2xl bg-muted px-5 py-4 text-sm">
        <summary className="cursor-pointer font-medium">Where do I find the link?</summary>
        <ul className="mt-3 grid list-disc gap-2 pl-5">
          <li>
            Outlook (HSG): Outlook on the web → Settings → Calendar → Shared calendars → Publish a calendar. Choose
            your calendar and “Can view when I’m busy”, publish, and copy the ICS link.
          </li>
          <li>Google Calendar: Settings → your calendar → Integrate calendar → Secret address in iCal format.</li>
          <li>iCloud: in Calendar, share your calendar as a Public Calendar and copy the link.</li>
        </ul>
      </details>
      <form onSubmit={submit} className="grid gap-4" noValidate>
        <Field
          label="Link of your published calendar"
          placeholder="https://… or webcal://…"
          inputMode="url"
          autoComplete="off"
          maxLength={2000}
          value={url}
          onChange={(e) => setUrl(e.target.value)}
        />
        <label htmlFor={consentId} className="flex items-start gap-3 text-sm">
          <input
            id={consentId}
            type="checkbox"
            className="mt-1 size-4 accent-primary"
            checked={consent}
            onChange={(e) => setConsent(e.target.checked)}
          />
          <span>
            I agree that Sankt Ready reads when I am busy in the next four weeks, about every 10 minutes, until I disconnect.
            Disconnecting deletes the link and all busy times.
          </span>
        </label>
        <FormError>{connect.isError && errorMessage(connect.error)}</FormError>
        <Button type="submit" className="justify-self-start" disabled={!consent || !url.trim() || connect.isPending}>
          {connect.isPending ? "Reading your calendar…" : "Connect calendar"}
        </Button>
      </form>
    </Section>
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
    <Section title="Propose slots from your calendar">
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
      {state.minutes && state.windows.length > 0 && <Proposals />}
    </Section>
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

/** The proposals of FR-33; the student picks which to publish (FR-4 rules apply as usual). */
function Proposals() {
  const proposals = useProposals(true)
  const publish = usePublishSlot()
  const [chosen, setChosen] = useState<Set<string>>(new Set())
  const [online, setOnline] = useState(true)
  const [result, setResult] = useState<{ done: number; failed: string[] }>()

  if (proposals.isPending) return <p className="text-sm text-muted-foreground">Looking for free slots…</p>
  if (proposals.isError) return <p className="text-sm text-destructive">{errorMessage(proposals.error)}</p>
  if (!proposals.data.length)
    return (
      <p className="text-sm text-muted-foreground">
        No free slot in these windows in the next four weeks: your calendar, your slots or your sessions take them.
      </p>
    )

  const toggle = (start: string) => {
    const next = new Set(chosen)
    if (next.has(start)) next.delete(start)
    else next.add(start)
    setChosen(next)
  }

  async function publishChosen() {
    const failed: string[] = []
    let done = 0
    for (const p of proposals.data!.filter((p) => chosen.has(p.start))) {
      try {
        await publish.mutateAsync({ start: p.start, format: p.format, duration_minutes: p.duration_minutes, online })
        done += 1
      } catch (error) {
        failed.push(`${formatMoment(p.start)}: ${errorMessage(error)}`)
      }
    }
    setChosen(new Set())
    setResult({ done, failed })
    proposals.refetch()
  }

  return (
    <div className="grid gap-5">
      <p className="text-sm">
        Free in your calendar ({label(proposals.data[0].format)}, {proposals.data[0].duration_minutes} min). Choose
        the ones to publish.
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
                <input type="checkbox" className="sr-only" checked={chosen.has(p.start)} onChange={() => toggle(p.start)} />
                {formatTimeRange(p.start, p.duration_minutes)}
              </label>
            ))}
          </div>
        </fieldset>
      ))}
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
      {result && (
        <div role="status" className="grid gap-1 text-sm">
          {result.done > 0 && (
            <p className="text-success">
              Published {result.done} slot{result.done === 1 ? "" : "s"}. See them under{" "}
              <Link to="/slots" className="underline underline-offset-4">
                My slots
              </Link>
              .
            </p>
          )}
          {result.failed.map((f) => (
            <p key={f} className="text-destructive">
              {f}
            </p>
          ))}
        </div>
      )}
      <Button className="justify-self-start" disabled={!chosen.size || publish.isPending} onClick={publishChosen}>
        {publish.isPending ? "Publishing…" : `Publish ${chosen.size || ""} slot${chosen.size === 1 ? "" : "s"}`}
      </Button>
    </div>
  )
}
