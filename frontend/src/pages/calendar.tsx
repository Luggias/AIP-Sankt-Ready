import {
  CalendarArrowDown,
  CalendarArrowUp,
  CalendarDays,
  CircleAlert,
  Copy,
  ExternalLink,
  type LucideIcon,
  Pencil,
  Trash2,
} from "lucide-react"
import { type FormEvent, type ReactNode, useId, useRef, useState } from "react"
import { Link } from "react-router"

import { AppShell } from "@/components/app-shell"
import { Field, FormError } from "@/components/form"
import { Loading } from "@/components/loading"
import { type ChipTone, StatusChip } from "@/components/status-chip"
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { errorMessage } from "@/lib/auth"
import {
  type CalendarSource,
  type CalendarState,
  sourceName,
  useCalendar,
  useConnect,
  useCreateFeed,
  useDisconnect,
  useRename,
  useSetInvitations,
  useStopFeed,
  useWeek,
  type Week,
} from "@/lib/calendar"
import { formatMoment, HOME_ZONE, isAbroad } from "@/lib/time"

/**
 * The student's calendar (CS 1). Sessions get into their calendar by invitations by e-mail
 * (FR-36, FR-37) or by subscribing to the own feed; their busy times come from the links of up to
 * three published calendars (FR-31, FR-32, #50) and give proposed slots (FR-33), which are chosen on
 * the page Publish slots since #49. No sign-in with Microsoft or Google: the HSG tenant does not
 * allow calendar rights for other apps. In the account menu since #50, not in the main links.
 */
export function CalendarPage() {
  const calendar = useCalendar()
  return (
    <AppShell
      title="Calendar"
      intro="Get your sessions into your own calendar, and let Sankt Ready know when you are busy, to propose slots when you are free."
    >
      {calendar.isPending && <Loading label="Loading your calendars…" />}
      {calendar.isError && <p className="text-destructive">{errorMessage(calendar.error)}</p>}
      {calendar.data && (
        <div className="grid max-w-3xl gap-14">
          <StatusCards state={calendar.data} />
          <Sessions state={calendar.data} />
          <BusyTimes state={calendar.data} />
        </div>
      )}
    </AppShell>
  )
}

/**
 * Feedback of Lukas (8.12.2026): at a glance whether both directions work, before the details. Each card leads to its
 * section; the chips are those of the overview (status-chip.tsx).
 */
function StatusCards({ state }: { state: CalendarState }) {
  const sessions: [string, ChipTone] =
    state.invitations && state.feed
      ? ["By invitation and feed", "done"]
      : state.invitations
        ? ["By e-mail invitation", "done"]
        : state.feed
          ? ["By calendar feed", "done"]
          : ["Not in your calendar", "due"]
  const read = state.sources.map((s) => s.synced_at).filter((t): t is string => t !== null).sort().at(-1)
  const busy: [string, ChipTone] = !state.connected
    ? ["Not connected", "waiting"]
    : state.sources.some((s) => s.error || s.failing)
      ? ["A calendar cannot be read", "due"]
      : [state.sources.length === 1 ? "1 calendar connected" : `${state.sources.length} calendars connected`, "done"]
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <StatusCard
        href="#sessions"
        icon={CalendarArrowDown}
        title="Your sessions in your calendar"
        chip={sessions}
        text={
          state.invitations || state.feed
            ? "New bookings, changes and cancellations reach your calendar."
            : "Turn on invitations or a feed, or you only see your sessions here."
        }
      />
      <StatusCard
        href="#busy"
        icon={CalendarArrowUp}
        title="Your busy times for Sankt Ready"
        chip={busy}
        text={
          state.connected
            ? read
              ? `Last read ${formatMoment(read)}.`
              : "Not read yet."
            : "Connect a calendar, and Sankt Ready proposes slots when you are free."
        }
      />
    </div>
  )
}

function StatusCard({
  href,
  icon: Icon,
  title,
  chip,
  text,
}: {
  href: string
  icon: LucideIcon
  title: string
  chip: [string, ChipTone]
  text: string
}) {
  return (
    <a
      href={href}
      className="grid content-start justify-items-start gap-2.5 rounded-2xl border px-5 py-4 transition-colors duration-(--t1) hover:bg-muted focus-visible:bg-muted focus-visible:outline-none"
    >
      <span className="flex items-center gap-2 font-medium">
        <Icon aria-hidden className="size-5 text-primary" />
        {title}
      </span>
      <StatusChip tone={chip[1]}>{chip[0]}</StatusChip>
      <span className="text-sm text-muted-foreground">{text}</span>
    </a>
  )
}

function Section({ id, title, children }: { id?: string; title: string; children: ReactNode }) {
  const titleId = useId()
  return (
    <section id={id} aria-labelledby={titleId} className="grid scroll-mt-24 content-start gap-4">
      <h2 id={titleId} tabIndex={-1} className="text-xl focus:outline-none font-medium tracking-[-0.02em]">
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
    <Section id="sessions" title="Your sessions in your calendar">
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
                <Button size="sm" variant="outline" onClick={() => copy(state.feed_url!)}>
                  <Copy aria-hidden />
                  {copied === "yes" ? "Copied" : "Copy link"}
                </Button>
                <span className="text-muted-foreground" role="status">
                  {copied === "manual"
                    ? "Your browser does not let us copy. The link is selected: copy it with Cmd+C or Ctrl+C."
                    : "Keep it to yourself, like a password."}
                </span>
              </div>
              <Subscribe url={state.feed_url} />
              <p className="text-muted-foreground">
                Outlook and Google read subscribed calendars only every few hours; invitations by e-mail are faster.
              </p>
            </div>
          ) : (
            <p>Your calendar link is active. Lost it? Create a new one: the old link stops working.</p>
          )}
          <label className="flex items-start gap-3">
            <Checkbox
              className="mt-1"
              checked={state.invitations}
              disabled={invitations.isPending}
              onCheckedChange={(checked) => invitations.mutate(checked)}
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

/**
 * Feedback of Lukas (8.12.2026): subscribe in one click instead of steps to follow. Each calendar opens its own
 * "add by link" page with the feed filled in; Apple Calendar opens webcal:// links itself.
 */
function Subscribe({ url }: { url: string }) {
  const webcal = url.replace(/^https?:\/\//, "webcal://")
  const targets = [
    {
      label: "Outlook",
      app: false,
      href: `https://outlook.office.com/calendar/0/addfromweb?url=${encodeURIComponent(url)}&name=Sankt%20Ready`,
    },
    {
      label: "Google Calendar",
      href: `https://calendar.google.com/calendar/r?cid=${encodeURIComponent(webcal)}`,
      app: false,
    },
    { label: "Apple Calendar", href: webcal, app: true }, // the browser hands it to Calendar: no empty tab
  ]
  return (
    <div className="grid gap-2">
      <p className="text-muted-foreground">Or add it in one click:</p>
      <div className="flex flex-wrap gap-2">
        {targets.map((t) => (
          <Button key={t.label} size="sm" asChild>
            {t.app ? (
              <a href={t.href}>{t.label}</a>
            ) : (
              <a href={t.href} target="_blank" rel="noreferrer noopener">
                {t.label}
                <ExternalLink aria-hidden />
                <span className="sr-only">(opens in a new tab)</span>
              </a>
            )}
          </Button>
        ))}
      </div>
    </div>
  )
}

/**
 * FR-31, FR-32: connect calendars by the links of published calendars, up to max_sources (#50, e.g. one for
 * the university and one for work). Busy in any of them is busy.
 */
function BusyTimes({ state }: { state: CalendarState }) {
  return (
    <Section id="busy" title="Your busy times">
      {state.connected ? (
        <p className="text-sm text-muted-foreground">
          Sankt Ready reads only when you are busy in the next four weeks, never what you do. You count as busy when
          any of your calendars says so. The free times are proposed under{" "}
          <Link to="/slots" className="text-foreground underline underline-offset-4">
            Publish slots
          </Link>
          .
        </p>
      ) : (
        <p className="text-sm text-muted-foreground">
          Connect your calendar, and Sankt Ready proposes slots under Publish slots when you are free and warns you
          when an open slot clashes with your calendar. It reads only when you are busy, never titles or participants.
          You can connect up to {state.max_sources} calendars, for example one for the university and one for work.
        </p>
      )}
      {state.connected && <WeekView />}
      {state.sources.length > 0 && (
        <ul className="grid gap-3">
          {state.sources.map((source) => (
            <SourceItem key={source.id} source={source} />
          ))}
        </ul>
      )}
      {state.sources.length < state.max_sources ? (
        // A new key when the last one is removed, so the form opens again on its own.
        <ConnectForm key={state.connected ? "more" : "first"} first={!state.connected} />
      ) : (
        <p className="text-sm text-muted-foreground">
          These are {state.max_sources} calendars, the most you can connect. Remove one to add another.
        </p>
      )}
    </Section>
  )
}

const FROM_HOUR = 7 // the view shows 7:00 to 22:00; a busy time outside is cut off there
const TO_HOUR = 22
const HOUR_MS = 3_600_000

/**
 * Feedback of Lukas (8.12.2026): what Sankt Ready read, the seven days from today, so a wrong link or an old calendar
 * shows at once. Times only, as stored (FR-32); the student's own sessions in plum, busy times in grey.
 */
function WeekView() {
  const week = useWeek()
  if (!week.data) return week.isError ? <FormError>{errorMessage(week.error)}</FormError> : null
  const days = daysOf(week.data)
  return (
    <figure className="grid gap-3 rounded-2xl border px-5 py-4">
      <figcaption className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 text-sm">
        <span className="flex items-center gap-2 font-medium">
          <CalendarDays aria-hidden className="size-4 text-primary" />
          What Sankt Ready sees, the next 7 days
        </span>
        <span className="flex items-center gap-4 text-muted-foreground">
          <span className="flex items-center gap-1.5">
            <span aria-hidden className="size-2.5 rounded-sm bg-foreground/25" />
            Busy
          </span>
          <span className="flex items-center gap-1.5">
            <span aria-hidden className="size-2.5 rounded-sm bg-primary" />
            Your sessions
          </span>
        </span>
      </figcaption>
      <div aria-hidden className="grid grid-cols-[2rem_repeat(7,minmax(0,1fr))] gap-1.5 text-xs text-muted-foreground">
        <span />
        {days.map((d) => (
          <span key={d.label} className="truncate text-center">
            {d.label}
          </span>
        ))}
        <span className="relative h-40">
          {[FROM_HOUR, 12, 17, TO_HOUR].map((h) => (
            <span key={h} className="absolute right-0 -translate-y-1/2 tabular-nums" style={{ top: `${place(h)}%` }}>
              {h}
            </span>
          ))}
        </span>
        {days.map((d) => (
          <span key={d.label} className="relative h-40 overflow-hidden rounded-md bg-muted">
            {d.blocks.map((b, i) => (
              <span
                key={i}
                className={`absolute inset-x-0 rounded-[3px] ${b.session ? "bg-primary" : "bg-foreground/25"}`}
                style={{ top: `${b.top}%`, height: `${Math.max(b.height, 2)}%` }}
                title={b.text}
              />
            ))}
          </span>
        ))}
      </div>
      {/* the same as text, for screen readers */}
      <ul className="sr-only">
        {days.map((d) => (
          <li key={d.label}>
            {d.label}: {d.blocks.length ? d.blocks.map((b) => b.text).join(", ") : "free"}
          </li>
        ))}
      </ul>
      <p className="text-xs text-muted-foreground">
        From {FROM_HOUR}:00 to {TO_HOUR}:00{isAbroad && ", in St. Gallen time"}. Something missing or wrong? Check that the right calendar is published, then
        wait for the next read.
      </p>
    </figure>
  )
}

/** Where an hour of the day lies in the view, in percent of its height. */
const place = (hours: number) => ((Math.min(Math.max(hours, FROM_HOUR), TO_HOUR) - FROM_HOUR) / (TO_HOUR - FROM_HOUR)) * 100

/** The date ("YYYY-MM-DD") and the hour of the day of a moment in St. Gallen. */
const zurich = new Intl.DateTimeFormat("en-CA", {
  timeZone: HOME_ZONE,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
})
function inZurich(moment: number) {
  const part = Object.fromEntries(zurich.formatToParts(moment).map((p) => [p.type, p.value]))
  return { date: `${part.year}-${part.month}-${part.day}`, hours: Number(part.hour) + Number(part.minute) / 60 }
}

/**
 * The seven days of the week from its start, each with its blocks cut to the day. In St. Gallen time, like the
 * window the server sends, and by the clock, not by 24 hours, so a day with a time change draws right (code review).
 */
function daysOf(week: Week) {
  const first = Date.parse(week.start)
  const time = new Intl.DateTimeFormat("en-GB", { timeZone: HOME_ZONE, hour: "2-digit", minute: "2-digit" })
  const label = new Intl.DateTimeFormat("en-GB", { timeZone: HOME_ZONE, weekday: "short", day: "numeric" })
  const items = [
    ...week.busy.map((i) => ({ ...i, session: false })),
    ...week.sessions.map((i) => ({ ...i, session: true })),
  ].map((i) => {
    const start = Date.parse(i.start)
    const end = Date.parse(i.end)
    return { ...i, start, end, from: inZurich(start), to: inZurich(end) }
  })
  return Array.from({ length: 7 }, (_, n) => {
    const noon = first + (n * 24 + 12) * HOUR_MS // midday never falls on another date, time change or not
    const { date } = inZurich(noon)
    const blocks = items.flatMap((item) => {
      if (date < item.from.date || date > item.to.date) return []
      const from = date === item.from.date ? item.from.hours : 0
      const to = date === item.to.date ? item.to.hours : 24
      if (to <= Math.max(from, FROM_HOUR) || from >= TO_HOUR) return [] // outside the view (the text says 7 to 22)
      const what = item.session ? "your session" : "busy"
      return [
        {
          session: item.session,
          top: place(from),
          height: place(to) - place(from),
          text: `${what} ${time.format(item.start)} to ${time.format(item.end)}`,
        },
      ]
    })
    return { label: label.format(noon), blocks }
  })
}

/**
 * One connected calendar. Review of #60 by CS 2: it can be renamed without connecting it again,
 * and removing it asks first, since with three calendars a click lands on the wrong one more easily.
 */
function SourceItem({ source }: { source: CalendarSource }) {
  const disconnect = useDisconnect()
  const name = sourceName(source)
  const [renaming, setRenaming] = useState(false)
  const [removing, setRemoving] = useState(false)
  const removed = useRef(false)
  const renameButton = useRef<HTMLButtonElement>(null)
  // Feedback of Lukas (8.12.2026): where each calendar stands, in the chips of the overview.
  // Review of #77 by CS 1: `failing` first. It is an error that lasts 24 h (busy.failing), when the overview
  // shows its note too; before that, an error says only that the last read failed.
  const [label, tone]: [string, ChipTone] = source.failing
    ? ["Not read for a day", "due"]
    : source.error
      ? ["Can't be read", "due"]
      : source.synced_at
        ? ["Working", "done"]
        : ["Not read yet", "waiting"]

  function change(open: boolean) {
    if (!open) disconnect.reset()
    setRemoving(open)
  }

  function remove() {
    disconnect.mutate(source.id, {
      onSuccess: () => {
        removed.current = true
        setRemoving(false)
      },
    })
  }

  function doneRenaming() {
    setRenaming(false)
    requestAnimationFrame(() => renameButton.current?.focus()) // back to where it started
  }

  return (
    <li className="grid gap-3 rounded-2xl bg-muted px-5 py-4 text-sm">
      {renaming ? (
        <RenameForm source={source} onDone={doneRenaming} />
      ) : (
        <div className="flex items-start gap-3">
          <CalendarDays aria-hidden className="mt-0.5 size-5 shrink-0 text-muted-foreground" />
          <div className="grid min-w-0 flex-1 justify-items-start gap-1.5">
            <p className="font-medium break-all">{name}</p>
            <StatusChip tone={tone} icon={source.error ? CircleAlert : undefined}>
              {label}
            </StatusChip>
            <p className="text-muted-foreground">
              {source.name && <span className="break-all">{source.host}. </span>}
              {source.synced_at
                ? `Last read ${formatMoment(source.synced_at)}.`
                : source.error
                  ? "Never read so far."
                  : "It is read within a few minutes."}
            </p>
          </div>
          <div className="flex shrink-0 gap-1">
            <Button
              ref={renameButton}
              variant="ghost"
              size="icon"
              aria-label={`Rename ${name}`}
              title="Rename"
              onClick={() => setRenaming(true)}
            >
              <Pencil aria-hidden />
            </Button>
            <AlertDialog open={removing} onOpenChange={change}>
              <AlertDialogTrigger asChild>
                <Button variant="ghost" size="icon" aria-label={`Remove ${name}`} title="Remove">
                  <Trash2 aria-hidden />
                </Button>
              </AlertDialogTrigger>
              <AlertDialogContent
                onCloseAutoFocus={(event) => {
                  if (!removed.current) return // kept: back to the button, as Radix does
                  event.preventDefault() // the row is gone: to the heading of the section
                  document.querySelector<HTMLElement>("#busy h2")?.focus()
                }}
              >
                <AlertDialogTitle>
                  Remove <span className="break-all">{name}</span>?
                </AlertDialogTitle>
                <AlertDialogDescription>
                  Its link and its busy times are deleted. Sankt Ready no longer knows when you are busy in it.
                </AlertDialogDescription>
                <FormError>{disconnect.isError && errorMessage(disconnect.error)}</FormError>
                <div className="flex flex-wrap justify-end gap-2">
                  <AlertDialogCancel asChild>
                    <Button variant="ghost" disabled={disconnect.isPending}>
                      Keep it
                    </Button>
                  </AlertDialogCancel>
                  <Button variant="destructive" disabled={disconnect.isPending} onClick={remove}>
                    {disconnect.isPending ? "Removing…" : "Remove the calendar"}
                  </Button>
                </div>
              </AlertDialogContent>
            </AlertDialog>
          </div>
        </div>
      )}
      {source.error && (
        <p role="alert" className="text-destructive">
          It could not be read the last time: {source.error}
        </p>
      )}
    </li>
  )
}

// The server allows 40 characters, counted after the spaces and in code points; the browser
// counts what is typed, in UTF-16 units. So it only stops long pastes here, and the server says
// what is too long (re-review of #60 by CS 2).
const NAME_TYPED_MAX = 80

/** A new name for a connected calendar; empty shows the host of its link again. */
function RenameForm({ source, onDone }: { source: CalendarSource; onDone: () => void }) {
  const rename = useRename()
  const [name, setName] = useState(source.name ?? "")

  function submit(event: FormEvent) {
    event.preventDefault()
    rename.mutate({ id: source.id, name }, { onSuccess: onDone })
  }

  return (
    <form onSubmit={submit} className="grid w-full gap-3" noValidate>
      <Field
        label={`Name of the calendar from ${source.host}`}
        placeholder="For example Uni or Work"
        hint="Without a name, the calendar shows as the website of its link."
        autoComplete="off"
        autoFocus
        maxLength={NAME_TYPED_MAX}
        value={name}
        onChange={(e) => setName(e.target.value)}
      />
      <FormError>{rename.isError && errorMessage(rename.error)}</FormError>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" size="sm" disabled={rename.isPending}>
          Save name
        </Button>
        <Button type="button" variant="ghost" size="sm" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  )
}

/** Where to find the link, one calendar at a time; Outlook first, the calendar of the HSG. */
const HELP = [
  {
    label: "Outlook (HSG)",
    steps: [
      "Open Outlook on the web, then Settings, Calendar, Shared calendars.",
      "Under Publish a calendar, choose your calendar and “Can view when I’m busy”.",
      "Publish, and copy the ICS link.",
    ],
  },
  {
    label: "Google",
    steps: [
      "Open Google Calendar on the web, then Settings.",
      "Choose your calendar, then Integrate calendar.",
      "Copy the Secret address in iCal format.",
    ],
  },
  {
    label: "iCloud",
    steps: ["In Calendar, share your calendar as a Public Calendar.", "Copy the link."],
  },
]

function LinkHelp() {
  const [shown, setShown] = useState(0)
  return (
    <div className="grid gap-3 rounded-2xl bg-muted px-5 py-4 text-sm">
      <p className="font-medium">Where do I find the link?</p>
      <div className="flex flex-wrap gap-1" role="group" aria-label="Your calendar">
        {HELP.map((h, i) => (
          <Button
            key={h.label}
            size="sm"
            variant={i === shown ? "default" : "ghost"}
            aria-pressed={i === shown}
            onClick={() => setShown(i)}
          >
            {h.label}
          </Button>
        ))}
      </div>
      <ol className="grid list-decimal gap-1.5 pl-5">
        {HELP[shown].steps.map((step) => (
          <li key={step}>{step}</li>
        ))}
      </ol>
    </div>
  )
}

/** The link of one more calendar, with a name of the student's choice and explicit consent (FR-31). */
function ConnectForm({ first }: { first: boolean }) {
  const connect = useConnect()
  const [open, setOpen] = useState(first)
  const [url, setUrl] = useState("")
  const [name, setName] = useState("")
  const [consent, setConsent] = useState(false)
  const consentId = useId()

  /** Empty again, also the error of the last try (review of #60 by CS 2: a 409 stayed under the form). */
  function close() {
    connect.reset()
    setUrl("")
    setName("")
    setConsent(false) // each calendar gets its own consent
    setOpen(false)
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    connect.mutate({ url, name }, { onSuccess: close })
  }

  if (!open)
    return (
      <Button variant="outline" size="sm" className="justify-self-start" onClick={() => setOpen(true)}>
        Add another calendar
      </Button>
    )

  return (
    <div className="grid gap-4">
      <LinkHelp />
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
        <Field
          label="Name (optional)"
          placeholder="For example Uni or Work"
          hint="Without a name, the calendar shows as the website of its link. Each calendar needs its own name."
          autoComplete="off"
          maxLength={NAME_TYPED_MAX}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <label htmlFor={consentId} className="flex items-start gap-3 text-sm">
          <Checkbox id={consentId} className="mt-1" checked={consent} onCheckedChange={setConsent} />
          <span>
            I agree that Sankt Ready reads when I am busy in this calendar in the next four weeks, about every 10
            minutes, until I remove it. Removing it deletes the link and its busy times.
          </span>
        </label>
        <FormError>{connect.isError && errorMessage(connect.error)}</FormError>
        <div className="flex flex-wrap gap-2">
          <Button type="submit" disabled={!consent || !url.trim() || connect.isPending}>
            {connect.isPending ? "Reading your calendar…" : first ? "Connect calendar" : "Add calendar"}
          </Button>
          {!first && (
            <Button type="button" variant="ghost" onClick={close}>
              Cancel
            </Button>
          )}
        </div>
      </form>
    </div>
  )
}
