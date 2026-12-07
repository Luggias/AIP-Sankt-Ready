import { type FormEvent, useEffect, useId, useState } from "react"
import { Link, useParams } from "react-router"

import { AppShell, Deadline, PersonSummary, SessionTime } from "@/components/app-shell"
import { Choices, Field, FormError } from "@/components/form"
import { JoinCallPanel } from "@/components/join-call"
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { errorMessage, useMe } from "@/lib/auth"
import { CALL_LABEL, callPhase, useNow } from "@/lib/call"
import {
  type Setup,
  type SetupFields,
  teamsMeetingUrl,
  useAgreeSetup,
  useCancelSession,
  useSaveSetup,
  useSendEntryAgain,
  useSetup,
} from "@/lib/slots"
import { formatDay, formatMoment, formatTimeRange, HOME_ZONE, isAbroad } from "@/lib/time"

const firstName = (name: string) => name.split(" ")[0]

/**
 * FR-11: the two students agree on the setup of one session. Either proposes by saving (that
 * counts as their agreement once there is a link or a place); the other agrees to exactly the
 * version they see. Any change asks the other to agree again (FR-12), and the deadline for it is
 * shown. Until the start, either can cancel the session here (FR-10).
 */
export function SessionPage() {
  const id = useParams().id ?? ""
  const bookingId = /^\d{1,9}$/.test(id) ? Number(id) : null // "/sessions/abc" is not a session
  const setup = useSetup(bookingId)
  // Unsaved edits in the form: agreeing would then agree to something else than what is shown.
  const [dirty, setDirty] = useState(false)

  if (bookingId === null) {
    return (
      <AppShell title="Session">
        <p className="text-destructive">Session not found.</p>
        <Button asChild variant="outline" className="mt-6">
          <Link to="/overview">Back to the overview</Link>
        </Button>
      </AppShell>
    )
  }
  if (setup.isPending) {
    return (
      <AppShell title="Session">
        <p className="text-muted-foreground">Loading…</p>
      </AppShell>
    )
  }
  if (setup.isError) {
    return (
      <AppShell title="Session">
        <p className="text-destructive">{errorMessage(setup.error)}</p>
        <Button asChild variant="outline" className="mt-6">
          <Link to="/overview">Back to the overview</Link>
        </Button>
      </AppShell>
    )
  }
  const data = setup.data
  return (
    <AppShell title={`Session with ${firstName(data.partner.name)}`}>
      <div className="grid max-w-3xl gap-10">
        {data.online && data.video_call && <OpenCall setup={data} />}
        <section aria-label="When and with whom" className="grid gap-1">
          <p className="text-sm text-muted-foreground">{formatDay(data.start)}</p>
          <SessionTime
            start={data.start}
            minutes={data.duration_minutes}
            format={data.format}
            online={data.online}
            track={data.track}
            languages={data.languages}
          />
          {data.online && data.location.startsWith("https://") && (
            <p className="text-sm">
              <MeetingLink href={data.location} />
            </p>
          )}
          {data.online && data.video_call && <JoinCall setup={data} />}
          {!data.online && data.location && <p className="text-sm">{data.location}</p>}
          <PersonSummary prefix="With" person={data.partner} />
        </section>
        <Status setup={data} dirty={dirty} />
        {data.editable && <DeclinedEntry setup={data} />}
        {data.editable ? (
          <SetupForm setup={data} onDirty={setDirty} />
        ) : (
          <Summary setup={data} />
        )}
        {data.editable && <CancelSession setup={data} />}
        <Link to="/overview" className="justify-self-start text-sm underline underline-offset-4">
          Back to the overview
        </Link>
      </div>
    </AppShell>
  )
}

function Status({ setup, dirty }: { setup: Setup; dirty: boolean }) {
  const agree = useAgreeSetup(setup.booking_id)
  const partner = firstName(setup.partner.name)
  const both = setup.agreed_by_me && setup.agreed_by_partner

  let text: string
  if (both) text = "You both agreed on this setup."
  else if (setup.agreed_by_partner) text = `${partner} proposed this setup. Check it and agree, or change it.`
  else if (setup.agreed_by_me) text = `Waiting for ${partner} to agree.`
  else if (setup.proposed) text = "The setup still needs a meeting link or a place. Then both agree."
  else text = `Agree on the setup with ${partner}: propose one below.`

  return (
    <div
      role="status"
      className={`grid gap-3 rounded-2xl px-5 py-4 text-sm ${both ? "bg-primary/8" : "bg-muted"}`}
    >
      <p>{text}</p>
      {setup.agree_by && <Deadline iso={setup.agree_by} />}
      {setup.editable && setup.agreed_by_partner && !setup.agreed_by_me && setup.version && (
        <div className="grid justify-items-start gap-2">
          <Button size="sm" disabled={agree.isPending || dirty} onClick={() => agree.mutate(setup.version!)}>
            {agree.isPending ? "Agreeing…" : "Agree to this setup"}
          </Button>
          {dirty && (
            <p className="text-muted-foreground">You have unsaved changes below: save or discard them first.</p>
          )}
          <FormError>{agree.isError && errorMessage(agree.error)}</FormError>
        </div>
      )}
    </div>
  )
}

/**
 * #66: the student declined the calendar invitation (Outlook then removes the entry and its
 * reminder). The session still takes place; the entry can come again, once per decline. Mounted
 * also without a decline, so that the answer to the click stays once the hint is gone (review of
 * #67: a callback of `mutate` is not called after its component is gone).
 */
function DeclinedEntry({ setup }: { setup: Setup }) {
  const again = useSendEntryAgain(setup.booking_id)
  if (!setup.entry_declined) {
    return again.isSuccess ? (
      <p role="status" className="text-sm text-muted-foreground">
        Sent. Check your inbox.
      </p>
    ) : null
  }
  return (
    <div role="status" className="grid justify-items-start gap-3 rounded-2xl bg-muted px-5 py-4 text-sm">
      <p>
        You declined the calendar invitation, so the session may no longer be in your calendar. It still takes
        place: to call it off, cancel it below.
      </p>
      <Button
        size="sm"
        variant="outline"
        disabled={again.isPending}
        onClick={() => again.mutate(undefined)}
      >
        {again.isPending ? "Sending…" : "Add it to my calendar again"}
      </Button>
      <FormError>{again.isError && errorMessage(again.error)}</FormError>
    </div>
  )
}

interface FormFields {
  focus: string
  online: boolean
  call: boolean // online: the video call in Sankt Ready instead of a link (ADR-0006)
  link: string // kept apart, so switching Online / In person loses neither (review of PR #8)
  place: string
  preparation: string
}

const toForm = (setup: Setup): FormFields => ({
  focus: setup.focus,
  online: setup.online,
  // Online defaults to the video call in Sankt Ready while nothing is saved (nothing to set up)
  call: setup.proposed ? setup.video_call : setup.video_call_available,
  link: setup.online ? setup.location : "",
  place: setup.online ? "" : setup.location,
  preparation: setup.preparation,
})

const toSetup = (f: FormFields): SetupFields => {
  const call = f.online && f.call
  return {
    focus: f.focus.trim(),
    online: f.online,
    location: call ? "" : (f.online ? f.link : f.place).trim(),
    video_call: call,
    preparation: f.preparation.trim(),
  }
}

// A link in the place of a session in person, as app/schemas.py LINKISH: "://", "www.", a dot
// with a letter right after it, like in a domain (also the full stops of other scripts), or an IP
// address. Checked as looks_like_link does: on the place as mails and calendars show it, without
// invisible characters, with the dots that only look like one as "." (NFKC), without combining
// marks, and without abbreviations of single letters like "z.B." (ABBREVIATION)
const LINKISH = /:\/\/|\bwww\.|[\p{L}\p{N}_][.\u3002\uff0e\uff61]\p{L}|\b\d{1,3}(?:\.\d{1,3}){3}\b/iu
const INVISIBLE = /[\p{Cc}\p{Cf}\u115f\u1160\u3164\uffa0\u2800]/gu
const ABBREVIATION = /(?<![\p{L}\p{N}_])\p{L}\.(?:\p{L}\.)+(?![\p{L}\p{N}_])/gu
const PLACE_WITH_LINK =
  "Write the place without a link, and with a space after a dot (St. Gallen, 2. OG)."

function looksLikeLink(place: string): boolean {
  const shown = place.replace(INVISIBLE, "").normalize("NFKC").replace(/\p{M}/gu, "")
  return LINKISH.test(shown.replace(ABBREVIATION, " "))
}

/** The partner's values where they differ from one's own edits, for the notice (review of PR #8:
 * "shown above" only showed the place or link, not focus and preparation). */
function differences(mine: SetupFields, theirs: SetupFields): [string, string][] {
  const rows: [string, string][] = []
  if (mine.online !== theirs.online) rows.push(["Where", theirs.online ? "Online" : "In person"])
  if (mine.video_call !== theirs.video_call) rows.push(["How", theirs.video_call ? CALL_LABEL : "Meeting link"])
  if (mine.location !== theirs.location && !theirs.video_call)
    rows.push([theirs.online ? "Meeting link" : "Place", theirs.location || "(empty)"])
  if (mine.focus !== theirs.focus) rows.push(["Focus", theirs.focus || "(empty)"])
  if (mine.preparation !== theirs.preparation) rows.push(["Preparation", theirs.preparation || "(empty)"])
  return rows
}

const same = (a: SetupFields, b: SetupFields) =>
  a.focus === b.focus &&
  a.online === b.online &&
  a.location === b.location &&
  a.video_call === b.video_call &&
  a.preparation === b.preparation

function SetupForm({ setup, onDirty }: { setup: Setup; onDirty: (dirty: boolean) => void }) {
  const save = useSaveSetup(setup.booking_id)
  const me = useMe()
  const [fields, setFields] = useState(() => toForm(setup))
  const [base, setBase] = useState(setup) // the version the form started from
  const [error, setError] = useState<string>()
  const update = (changes: Partial<FormFields>) => setFields({ ...fields, ...changes })
  const partner = firstName(setup.partner.name)
  // Against the form's own start, not the saved setup: with nothing saved the form preselects the
  // video call, which is no edit (review of #34 by CS 2: a partner's proposal looked overtaken)
  const edited = !same(toSetup(fields), toSetup(toForm(base)))

  // A new version arrived (the partner's change, or our own save). Without own edits, or when it is
  // exactly what we typed, the form follows it; otherwise the edits stay and a notice explains.
  if (setup.version !== base.version && (!edited || same(toSetup(fields), setup))) {
    setBase(setup)
    if (!same(toSetup(fields), setup)) setFields(toForm(setup))
  }
  const overtaken = setup.version !== base.version
  const changed = !same(toSetup(fields), setup)
  useEffect(() => onDirty(changed && setup.proposed), [changed, setup.proposed, onDirty])

  function submit(event: FormEvent) {
    event.preventDefault()
    const body = toSetup(fields)
    if (body.online && body.location && !/^https:\/\/\S+$/.test(body.location)) {
      setError("Paste the meeting link, starting with https://.")
      return
    }
    // In person no link, not even a bare domain: calendars make it clickable as the place
    if (!body.online && looksLikeLink(body.location)) {
      setError(PLACE_WITH_LINK)
      return
    }
    setError(undefined)
    save.mutate(body)
  }

  return (
    <form className="grid gap-6" onSubmit={submit} noValidate>
      <h2 className="text-xl font-medium tracking-[-0.02em]">Setup</h2>
      {overtaken && (
        <div role="alert" className="grid justify-items-start gap-2 rounded-2xl bg-muted px-5 py-4 text-sm">
          <p>
            {partner} changed the setup in the meantime. Where {partner}&apos;s version differs from your edits:
          </p>
          <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-[auto_1fr]">
            {differences(toSetup(fields), setup).map(([label, value]) => (
              <div key={label} className="contents">
                <dt className="text-muted-foreground">{label}</dt>
                <dd className="whitespace-pre-wrap break-words">{value}</dd>
              </div>
            ))}
          </dl>
          <p>Your edits below are kept; saving them replaces {partner}&apos;s version.</p>
          <button
            type="button"
            className="underline underline-offset-4"
            onClick={() => {
              setFields(toForm(setup))
              setBase(setup)
            }}
          >
            Discard my edits and show {partner}&apos;s version
          </button>
        </div>
      )}
      <Choices
        legend="Where"
        multiple={false}
        options={[
          { value: "online", label: "Online" },
          { value: "in_person", label: "In person" },
        ]}
        value={[fields.online ? "online" : "in_person"]}
        onChange={([where]) =>
          // Back to online without a link yet: the video call again, as the default
          update({
            online: where === "online",
            ...(where === "online" && !fields.link.trim() && setup.video_call_available ? { call: true } : {}),
          })
        }
      />
      {fields.online && (setup.video_call_available || fields.call) && (
        <Choices
          legend="How"
          multiple={false}
          options={[
            { value: "call", label: CALL_LABEL },
            { value: "link", label: "Meeting link" },
          ]}
          value={[fields.call ? "call" : "link"]}
          onChange={([how]) => update({ call: how === "call" })}
        />
      )}
      {fields.online && fields.call ? (
        <p className="-mt-2 text-sm text-muted-foreground">
          You both join the call on this page, from 10 minutes before the start. Nothing to set up and no link to
          share. It runs on Zoom, with servers in Germany and the Netherlands; nothing is recorded.
        </p>
      ) : fields.online ? (
        <Field
          label="Meeting link"
          hint={
            // Only while there is no link yet: otherwise the second student would create a second
            // meeting with its own invitation (review of the Teams button).
            fields.link.trim() ? (
              "Paste a Teams, Zoom or Google Meet link."
            ) : (
              <>
                <a
                  href={teamsMeetingUrl(setup, me.data?.profile?.name)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="font-medium text-foreground underline underline-offset-4"
                >
                  Create a Teams meeting
                </a>{" "}
                with the time and {partner} filled in; one of you is enough. Save it in Teams ({partner} gets the
                invitation), then paste its link here. A Zoom or Google Meet link works too.
              </>
            )
          }
          placeholder="https://…"
          inputMode="url"
          maxLength={500}
          value={fields.link}
          error={error}
          onChange={(e) => update({ link: e.target.value })}
        />
      ) : (
        <Field
          label="Place"
          hint="Where on campus or elsewhere, as exact as needed to find each other."
          placeholder="e.g. Library, group room 3"
          maxLength={500}
          value={fields.place}
          onChange={(e) => update({ place: e.target.value })}
        />
      )}
      <Field
        label="Focus (optional)"
        hint="What do you want to practise?"
        placeholder="e.g. market sizing case, then fit questions"
        maxLength={200}
        value={fields.focus}
        onChange={(e) => update({ focus: e.target.value })}
      />
      <TextArea
        label="Preparation (optional)"
        hint="What each of you prepares, e.g. a case to bring or a CV to read."
        value={fields.preparation}
        onChange={(preparation) => update({ preparation })}
      />
      <FormError>{save.isError && errorMessage(save.error)}</FormError>
      <div className="grid justify-items-start gap-2">
        <Button type="submit" disabled={save.isPending || (setup.proposed && !changed)}>
          {save.isPending ? "Saving…" : setup.proposed ? "Save changes" : "Propose this setup"}
        </Button>
        <p className="text-sm text-muted-foreground">
          {setup.proposed && setup.agreed_by_partner
            ? `Changes ask ${partner} to agree again.`
            : `${partner} sees the setup in their overview and agrees to it.`}
        </p>
      </div>
    </form>
  )
}

function TextArea({
  label,
  hint,
  value,
  onChange,
}: {
  label: string
  hint: string
  value: string
  onChange: (value: string) => void
}) {
  const id = useId()
  return (
    <div className="grid gap-2">
      <Label htmlFor={id}>{label}</Label>
      <textarea
        id={id}
        rows={4}
        maxLength={2000}
        aria-describedby={`${id}-hint`}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full rounded-xl border border-input bg-background px-4 py-3 text-base outline-none transition-colors placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm"
      />
      <p id={`${id}-hint`} className="text-sm text-muted-foreground">
        {hint}
      </p>
    </div>
  )
}

/**
 * FR-10: cancel until the start. A pop-up asks first, since it cannot be undone. Less than 24 hours
 * before the start it gives a blacklist point; the page says so before and in the pop-up.
 */
function CancelSession({ setup }: { setup: Setup }) {
  const cancel = useCancelSession(setup.booking_id, setup.teams_meeting)
  const [open, setOpen] = useState(false)
  const partner = firstName(setup.partner.name)
  const free = setup.free_cancel_until
  const cost = free
    ? `Cancelling is free until ${formatMoment(free)}${isAbroad ? ` (${formatMoment(free, HOME_ZONE)} in St. Gallen)` : ""}. After that it gives you one blacklist point.`
    : "It starts in less than 24 hours, so cancelling now gives you one blacklist point."

  function change(next: boolean) {
    if (cancel.isPending) return
    if (next) cancel.reset() // no error from an earlier try (review of FR-10)
    setOpen(next)
  }

  return (
    <section aria-labelledby="cancel" className="grid justify-items-start gap-3 border-t pt-8 text-sm">
      <h2 id="cancel" className="text-base font-medium">
        Cancel the session
      </h2>
      <p className="text-muted-foreground">Can’t make it? {cost}</p>
      <AlertDialog open={open} onOpenChange={change}>
        <AlertDialogTrigger asChild>
          <Button variant="outline" size="sm">
            Cancel session
          </Button>
        </AlertDialogTrigger>
        <AlertDialogContent>
          <AlertDialogTitle>
            Cancel your session with {partner} on {formatDay(setup.start)}, {formatTimeRange(setup.start, setup.duration_minutes)}?
          </AlertDialogTitle>
          <AlertDialogDescription>
            {setup.role === "owner"
              ? "Your slot is withdrawn as well, so nobody else can book it."
              : "The slot becomes free for others again."}
          </AlertDialogDescription>
          <p className={free ? "text-muted-foreground" : "font-medium text-destructive"}>
            {free ? "Cancelling now gives you no blacklist point." : cost}
          </p>
          <FormError>{cancel.isError && errorMessage(cancel.error)}</FormError>
          <div className="flex flex-wrap justify-end gap-2">
            <AlertDialogCancel asChild>
              <Button variant="ghost" disabled={cancel.isPending}>
                Keep the session
              </Button>
            </AlertDialogCancel>
            <Button variant="destructive" disabled={cancel.isPending} onClick={() => cancel.mutate()}>
              {cancel.isPending ? "Cancelling…" : "Yes, cancel the session"}
            </Button>
          </div>
        </AlertDialogContent>
      </AlertDialog>
    </section>
  )
}

/** After the start: the agreed setup, read only. */
function Summary({ setup }: { setup: Setup }) {
  const rows: [string, string][] = [
    setup.video_call
      ? ["Meeting", CALL_LABEL]
      : [setup.online ? "Meeting link" : "Place", setup.location || "Not set"],
    ["Focus", setup.focus || "Not set"],
    ["Preparation", setup.preparation || "Not set"],
  ]
  return (
    <dl className="grid gap-4">
      {rows.map(([term, value]) => (
        <div key={term} className="grid gap-1">
          <dt className="text-sm text-muted-foreground">{term}</dt>
          <dd className="whitespace-pre-line">
            {term === "Meeting link" && value.startsWith("https://") ? <MeetingLink href={value} /> : value}
          </dd>
        </div>
      ))}
    </dl>
  )
}

/**
 * ADR-0006: the video call opens 10 minutes before the start and closes 30 minutes after the planned
 * end; the server checks the same times. While it is open, the join panel comes first on the page.
 * The call has its own page (call.html), loaded in full, so Zoom's code and its styles stay off all
 * other pages.
 */
function OpenCall({ setup }: { setup: Setup }) {
  const now = useNow()
  if (!setup.call_available || callPhase(setup.call_opens_at, setup.call_closes_at, now) !== "open") return null
  return <JoinCallPanel bookingId={setup.booking_id} partner={firstName(setup.partner.name)} />
}

/** Before and after the call: when it opens, or that it ended (the panel above while it is open). */
function JoinCall({ setup }: { setup: Setup }) {
  const now = useNow()
  const phase = callPhase(setup.call_opens_at, setup.call_closes_at, now)
  if (phase === "ended") return <p className="text-sm">{CALL_LABEL}: the call has ended.</p>
  // No Zoom keys on the server, or suspended: the token would be refused (review of #34 by CS 2)
  if (!setup.call_available) return <p className="text-sm">{CALL_LABEL}: not available right now.</p>
  if (phase === "before") {
    return (
      <p className="text-sm">
        {CALL_LABEL}. You can join from {formatMoment(setup.call_opens_at)}.
      </p>
    )
  }
  return null // open: the panel at the top of the page
}

function MeetingLink({ href }: { href: string }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className="break-all underline underline-offset-4">
      {href}
    </a>
  )
}
