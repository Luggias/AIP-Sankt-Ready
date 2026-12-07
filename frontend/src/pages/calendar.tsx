import { type FormEvent, useId, useRef, useState } from "react"
import { Link } from "react-router"

import { AppShell } from "@/components/app-shell"
import { Field, FormError } from "@/components/form"
import { Button } from "@/components/ui/button"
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
} from "@/lib/calendar"
import { formatMoment } from "@/lib/time"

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
      {calendar.isPending && <p className="text-muted-foreground">Loading…</p>}
      {calendar.isError && <p className="text-destructive">{errorMessage(calendar.error)}</p>}
      {calendar.data && (
        <div className="grid max-w-3xl gap-14">
          <Sessions state={calendar.data} />
          <BusyTimes state={calendar.data} />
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

/**
 * FR-31, FR-32: connect calendars by the links of published calendars, up to max_sources (#50, e.g. one for
 * the university and one for work). Busy in any of them is busy.
 */
function BusyTimes({ state }: { state: CalendarState }) {
  return (
    <Section title="Your busy times">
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

/**
 * One connected calendar. Review of #60 by CS 2: it can be renamed without connecting it again,
 * and removing it asks first, since with three calendars a click lands on the wrong one more easily.
 */
function SourceItem({ source }: { source: CalendarSource }) {
  const disconnect = useDisconnect()
  const name = sourceName(source)
  const [action, setAction] = useState<"rename" | "remove" | null>(null)

  function keep() {
    disconnect.reset()
    setAction(null)
  }

  return (
    <li className="grid justify-items-start gap-3 rounded-2xl bg-muted px-5 py-4 text-sm">
      {action === "rename" ? (
        <RenameForm source={source} onDone={() => setAction(null)} />
      ) : (
        <div className="grid gap-0.5">
          <p className="font-medium break-all">{name}</p>
          <p className="text-muted-foreground">
            {source.name && <span className="break-all">{source.host} · </span>}
            {source.synced_at ? `Last read ${formatMoment(source.synced_at)}.` : "Not read yet."}
          </p>
        </div>
      )}
      {source.error && (
        <p role="alert" className="text-destructive">
          It could not be read the last time: {source.error}
        </p>
      )}
      {action === "remove" && (
        <div className="grid gap-3">
          <p>
            Remove <span className="font-medium break-all">{name}</span>? Its link and its busy times are deleted.
          </p>
          <div className="flex flex-wrap gap-2">
            <Button
              variant="destructive"
              size="sm"
              disabled={disconnect.isPending}
              onClick={() => disconnect.mutate(source.id)}
            >
              Remove and delete its busy times
            </Button>
            <Button variant="ghost" size="sm" onClick={keep}>
              Keep it
            </Button>
          </div>
          <FormError>{disconnect.isError && errorMessage(disconnect.error)}</FormError>
        </div>
      )}
      {action === null && (
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" aria-label={`Rename ${name}`} onClick={() => setAction("rename")}>
            Rename
          </Button>
          <Button variant="outline" size="sm" aria-label={`Remove ${name}`} onClick={() => setAction("remove")}>
            Remove
          </Button>
        </div>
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
          <input
            id={consentId}
            type="checkbox"
            className="mt-1 size-4 accent-primary"
            checked={consent}
            onChange={(e) => setConsent(e.target.checked)}
          />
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
