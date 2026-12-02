import { type FormEvent, useId, useRef, useState } from "react"
import { Link } from "react-router"

import { AppShell } from "@/components/app-shell"
import { Field, FormError } from "@/components/form"
import { Button } from "@/components/ui/button"
import { errorMessage } from "@/lib/auth"
import {
  type CalendarState,
  useCalendar,
  useConnect,
  useCreateFeed,
  useDisconnect,
  useSetInvitations,
  useStopFeed,
} from "@/lib/calendar"
import { formatMoment } from "@/lib/time"

/**
 * The student's calendar (CS 1). Sessions get into their calendar by invitations by e-mail
 * (FR-36, FR-37) or by subscribing to the own feed; their calendar's busy times come from the link
 * of a published calendar (FR-31, FR-32) and give proposed slots (FR-33), which are chosen on the
 * page Publish slots since #49. No sign-in with Microsoft or Google: the HSG tenant does not allow
 * calendar rights for other apps.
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
            are busy in the next four weeks, never what you do. The free times are proposed under{" "}
            <Link to="/slots" className="underline underline-offset-4">
              Publish slots
            </Link>
            .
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
        Connect your calendar, and Sankt Ready proposes slots under Publish slots when you are free and warns you
        when an open slot clashes with your calendar. It reads only when you are busy, never titles or participants.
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
