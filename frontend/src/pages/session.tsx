import { ArrowLeft, CalendarX2, CircleStop, PhoneOff } from "lucide-react"
import { type FormEvent, useEffect, useId, useState } from "react"
import { Link, useParams } from "react-router"

import { AppShell, Deadline, PersonSummary, SessionTime } from "@/components/app-shell"
import { Choices, Field, FormError } from "@/components/form"
import { JoinCallPanel } from "@/components/join-call"
import { Loading } from "@/components/loading"
import { SessionFiles } from "@/components/session-files"
import { SessionSteps } from "@/components/session-steps"
import { type ChipTone, StatusChip } from "@/components/status-chip"
import { toast } from "@/components/toast"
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
import { DatePicker, TimeInput } from "@/components/date-time"
import { CALL_LABEL, callPhase, useNow } from "@/lib/call"
import {
  atStart,
  firstName,
  type Setup,
  type SetupFields,
  teamsMeetingUrl,
  useAcceptProposal,
  useAcceptSetupProposal,
  useAgreeSetup,
  useCancelSession,
  useDropProposal,
  useDropSetupProposal,
  useEndSession,
  usePropose,
  useSaveSetup,
  useSendEntryAgain,
  useSetup,
} from "@/lib/slots"
import {
  formatDay,
  formatMoment,
  formatTimeRange,
  HOME_ZONE,
  isAbroad,
  localDate,
  toLocalParts,
  toUtcIso,
} from "@/lib/time"

const NO_SHOW_DELAY_MS = 15 * 60_000 // FR-26: a no-show from 15 minutes after the start (NO_SHOW_DELAY)
const pointsOf = (n: number) => `${n} blacklist point${n > 1 ? "s" : ""}`

/**
 * FR-11: the two students agree on the setup of one session. Either proposes by saving (that
 * counts as their agreement once there is a link or a place); the other agrees to exactly the
 * version they see. Any change asks the other to agree again (FR-12), and the deadline for it is
 * shown. Within 24 hours of the start, once both agreed, a change waits for the other to accept it,
 * and the agreed setup applies until then (A12). Until the start, either can cancel the session
 * here (FR-10), or propose a new time or to cancel together (#54); during the session, either can
 * end it for both (#54).
 */
export function SessionPage() {
  const id = useParams().id ?? ""
  const bookingId = /^\d{1,9}$/.test(id) ? Number(id) : null // "/sessions/abc" is not a session
  const setup = useSetup(bookingId)
  // Unsaved edits in the form: agreeing would then agree to something else than what is shown.
  const [dirty, setDirty] = useState(false)
  // Why a proposal (#54) or a change to the frozen setup (A12) went under one's answer; shown until
  // the next one comes
  const [goneProposal, setGoneProposal] = useState<string | null>(null)
  const [goneChange, setGoneChange] = useState<string | null>(null)

  if (bookingId === null) {
    return (
      <AppShell title="Session">
        <p className="text-destructive">Session not found.</p>
        <Button asChild variant="outline" className="mt-6">
          <Link to="/overview">
            <ArrowLeft aria-hidden />
            Back to the overview
          </Link>
        </Button>
      </AppShell>
    )
  }
  if (setup.isPending) {
    return (
      <AppShell title="Session">
        <Loading label="Loading the session…" />
      </AppShell>
    )
  }
  if (setup.isError) {
    return (
      <AppShell title="Session">
        <p className="text-destructive">{errorMessage(setup.error)}</p>
        <Button asChild variant="outline" className="mt-6">
          <Link to="/overview">
            <ArrowLeft aria-hidden />
            Back to the overview
          </Link>
        </Button>
      </AppShell>
    )
  }
  const data = setup.data
  return (
    <AppShell title={`Session with ${firstName(data.partner.name)}`}>
      <div className="grid max-w-3xl gap-10">
        {data.ended_at && <Ended setup={data} />}
        {data.online && data.video_call && !data.ended_at && <OpenCall setup={data} />}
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
          <Steps setup={data} />
          <EndSession setup={data} />
        </section>
        {data.proposal ? (
          <ProposalStatus setup={data} onGone={setGoneProposal} />
        ) : (
          <FormError>{goneProposal}</FormError>
        )}
        {data.setup_proposal ? (
          <SetupProposalStatus setup={data} onGone={setGoneChange} />
        ) : (
          <FormError>{goneChange}</FormError>
        )}
        <Status setup={data} dirty={dirty} />
        {data.editable && <DeclinedEntry setup={data} />}
        {data.editable ? (
          <SetupForm setup={data} onDirty={setDirty} />
        ) : (
          <Summary setup={data} />
        )}
        <SessionFiles bookingId={bookingId} partner={firstName(data.partner.name)} />
        {/* keyed by the start: after a move, the form starts from the new time */}
        {data.editable && <ChangeSession key={data.start} setup={data} />}
        {data.editable && <CancelSession setup={data} />}
        <Link to="/overview" className="inline-flex items-center gap-1.5 justify-self-start text-sm underline underline-offset-4">
          <ArrowLeft aria-hidden className="size-4" />
          Back to the overview
        </Link>
      </div>
    </AppShell>
  )
}

/**
 * The steps until the session is over: the setup is open (1) or agreed (2). Afterwards they are
 * not shown, since this page does not know whether one rated already (code review CS 2); `now`
 * from useNow, so they go when the session ends with the page open.
 */
function Steps({ setup }: { setup: Setup }) {
  const now = useNow()
  const end = Date.parse(setup.start) + setup.duration_minutes * 60_000
  if (setup.ended_at || end <= now) return null
  return (
    <div className="mt-4">
      <SessionSteps at={setup.agreed_by_me && setup.agreed_by_partner ? 2 : 1} />
    </div>
  )
}

function Status({ setup, dirty }: { setup: Setup; dirty: boolean }) {
  const agree = useAgreeSetup(setup.booking_id)
  const partner = firstName(setup.partner.name)
  const both = setup.agreed_by_me && setup.agreed_by_partner

  // design proposal of CS 2: the same chip as in the overview, the sentence says what to do
  let text: string
  let chip: [ChipTone, string]
  if (both) {
    text = "You both agreed on this setup."
    chip = ["done", "Setup agreed"]
  } else if (setup.agreed_by_partner) {
    text = `${atStart(partner)} proposed this setup. Check it and agree, or change it.`
    chip = ["due", `${atStart(partner)} proposed a setup`]
  } else if (setup.agreed_by_me) {
    text = `Waiting for ${partner} to agree.`
    chip = ["waiting", `Waiting for ${partner} to agree`]
  } else if (setup.proposed) {
    text = "The setup still needs a meeting link or a place. Then both agree."
    chip = ["due", "Setup needs a link or a place"]
  } else {
    text = `Agree on the setup with ${partner}: propose one below.`
    chip = ["due", "No setup yet"]
  }

  return (
    <div
      role="status"
      className={`grid gap-3 rounded-2xl px-5 py-4 text-sm ${both ? "bg-primary/8" : "bg-muted"}`}
    >
      <p className="grid justify-items-start gap-2">
        {/* hidden from screen readers: the sentence after it says the same in the live region */}
        <span aria-hidden className="contents">
          <StatusChip tone={chip[0]}>{chip[1]}</StatusChip>
        </span>
        {text}
      </p>
      {setup.agree_by && <Deadline iso={setup.agree_by} />}
      {setup.editable && setup.agreed_by_partner && !setup.agreed_by_me && setup.version && (
        <div className="grid justify-items-start gap-2">
          <Button
            size="sm"
            disabled={agree.isPending || dirty}
            onClick={() => agree.mutate(setup.version!, { onSuccess: () => toast("Setup agreed") })}
          >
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
  // A12: the partner's open change to the frozen setup. Proposed exactly as it is, the server takes
  // it as accepting it (setup._propose_change); otherwise it replaces it (re-review of #62 by CS 2).
  const theirs = setup.setup_frozen && setup.setup_proposal && !setup.setup_proposal.by_me ? setup.setup_proposal : null
  const accepts = theirs !== null && same(toSetup(fields), theirs)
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
    // the toast repeats the verb of the button (design review of CS 2)
    const done = accepts
      ? "Change accepted"
      : setup.setup_frozen
        ? "Change proposed"
        : setup.proposed
          ? "Changes saved"
          : "Setup proposed"
    save.mutate(body, {
      // A12: a change to the frozen setup only waits for the partner (shown above the form), so
      // the form shows the agreed setup again
      onSuccess: (next) => {
        // Without a link or a place the server keeps it a draft and agrees to nothing (setup.py,
        // complete), so the toast says what is missing (review of #74 by CS 1)
        toast(
          next.setup_frozen || next.agreed_by_me ? done : "Setup saved. It still needs a meeting link or a place.",
        )
        if (!next.setup_frozen || !next.setup_proposal?.by_me) return
        setFields(toForm(next))
        setBase(next)
      },
    })
  }

  return (
    <form className="grid gap-6" onSubmit={submit} noValidate>
      <h2 className="text-xl font-medium tracking-[-0.02em]">Setup</h2>
      {overtaken && (
        <div role="alert" className="grid justify-items-start gap-2 rounded-2xl bg-muted px-5 py-4 text-sm">
          <p>
            {atStart(partner)} changed the setup in the meantime. Where {partner}&apos;s version differs from your edits:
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
          You both join the call on this page, from 15 minutes before the start. Nothing to set up and no link to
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
          {save.isPending
            ? "Saving…"
            : accepts
              ? "Accept this change"
              : setup.setup_frozen
                ? "Propose this change"
                : setup.proposed
                  ? "Save changes"
                  : "Propose this setup"}
        </Button>
        <p className="text-sm text-muted-foreground">
          {accepts
            ? `This is the change ${partner} proposed: accepting it makes it the setup you both agreed on.`
            : setup.setup_frozen
              ? `Less than 24 hours before the start, a change only applies once ${partner} accepts it; until then the setup you agreed on stays.${
                  theirs ? ` It replaces ${partner}’s proposed change, and ${partner} gets an e-mail.` : ""
                }`
              : setup.proposed && setup.agreed_by_partner
                ? `Changes ask ${partner} to agree again.`
                : `${atStart(partner)} sees the setup in their overview and agrees to it.`}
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
          <Button variant="destructive" size="sm">
            <CalendarX2 aria-hidden />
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
              <CalendarX2 aria-hidden />
              {cancel.isPending ? "Cancelling…" : "Yes, cancel the session"}
            </Button>
          </div>
        </AlertDialogContent>
      </AlertDialog>
    </section>
  )
}

/** #54: the time of a proposal as the page shows sessions, with the St. Gallen time when abroad. */
function proposedTime(start: string, minutes: number) {
  const here = `${formatDay(start)}, ${formatTimeRange(start, minutes)}`
  return isAbroad ? `${here} (${formatTimeRange(start, minutes, HOME_ZONE)} in St. Gallen)` : here
}

/**
 * #54: the open proposal. The partner's can be accepted or declined, one's own withdrawn; nothing
 * changes until it is accepted. Accepting a cancellation asks first, since it cannot be undone.
 * Answered when it is no longer open, the card goes and the page says why (`onGone`, as for A12).
 */
function ProposalStatus({ setup, onGone }: { setup: Setup; onGone: (message: string | null) => void }) {
  const proposal = setup.proposal!
  const accept = useAcceptProposal(setup.booking_id, onGone, setup.teams_meeting)
  const drop = useDropProposal(setup.booking_id, onGone)
  useEffect(() => onGone(null), [onGone]) // a proposal is open again: the note about the last one goes
  const [open, setOpen] = useState(false)
  const partner = firstName(setup.partner.name)
  const busy = accept.isPending || drop.isPending
  // The points as BWL 2's rule gave them when it was proposed, for the one who proposed it; they
  // stay when it is accepted later (reviews of #61 by CS 2)
  const points = proposal.points
  const what =
    proposal.kind === "time"
      ? `to move the session to ${proposedTime(proposal.start!, setup.duration_minutes)}`
      : points === 0
        ? "to cancel the session, without a blacklist point for either of you"
        : proposal.by_me
          ? `to cancel the session; you get ${pointsOf(points)} for it`
          : `to cancel the session; ${partner} gets ${pointsOf(points)} for it, you none`
  const error = (accept.isError && errorMessage(accept.error)) || (drop.isError && errorMessage(drop.error))

  function change(next: boolean) {
    if (accept.isPending) return
    if (next) accept.reset()
    setOpen(next)
  }

  return (
    <div role="status" className="grid gap-3 rounded-2xl bg-accent px-5 py-4 text-sm text-accent-foreground">
      <p className="font-medium">{proposal.by_me ? `You proposed ${what}.` : `${atStart(partner)} proposes ${what}.`}</p>
      <p>
        {proposal.by_me ? `Waiting for ${partner}. ` : "Nothing changes unless you accept. "}
        Open until {formatMoment(proposal.expires_at)}.
      </p>
      <div className="flex flex-wrap gap-2">
        {proposal.by_me ? (
          <Button size="sm" variant="outline" disabled={busy} onClick={() => drop.mutate(proposal.created_at)}>
            {drop.isPending ? "Withdrawing…" : "Withdraw"}
          </Button>
        ) : (
          <>
            {proposal.kind === "time" ? (
              <Button size="sm" disabled={busy} onClick={() => accept.mutate(proposal.created_at)}>
                {accept.isPending ? "Accepting…" : "Accept new time"}
              </Button>
            ) : (
              <AlertDialog open={open} onOpenChange={change}>
                <AlertDialogTrigger asChild>
                  <Button size="sm" disabled={busy}>
                    Agree to cancel
                  </Button>
                </AlertDialogTrigger>
                <AlertDialogContent>
                  <AlertDialogTitle>
                    Cancel your session with {partner} on {formatDay(setup.start)},{" "}
                    {formatTimeRange(setup.start, setup.duration_minutes)}?
                  </AlertDialogTitle>
                  <AlertDialogDescription>
                    {points === 0
                      ? "You both agree, so nobody gets a blacklist point."
                      : `${atStart(partner)} gets ${pointsOf(points)} for it, as the one who proposed it; you get none.`}
                    {setup.role === "owner" && " Your slot becomes free for others again."}
                  </AlertDialogDescription>
                  <FormError>{accept.isError && errorMessage(accept.error)}</FormError>
                  <div className="flex flex-wrap justify-end gap-2">
                    <AlertDialogCancel asChild>
                      <Button variant="ghost" disabled={accept.isPending}>
                        Keep the session
                      </Button>
                    </AlertDialogCancel>
                    <Button
                      variant="destructive"
                      disabled={accept.isPending}
                      onClick={() => accept.mutate(proposal.created_at)}
                    >
                      {accept.isPending ? "Cancelling…" : "Yes, cancel the session"}
                    </Button>
                  </div>
                </AlertDialogContent>
              </AlertDialog>
            )}
            <Button size="sm" variant="outline" disabled={busy} onClick={() => drop.mutate(proposal.created_at)}>
              {drop.isPending ? "Declining…" : "Decline"}
            </Button>
          </>
        )}
      </div>
      {!open && <FormError>{error}</FormError>}
    </div>
  )
}

/**
 * A12: a change to the frozen setup (both agreed, less than 24 hours before the start). The agreed
 * setup applies until the partner accepts it; the partner's can be accepted or declined, one's own
 * withdrawn. It lapses at the start. Answered when it is no longer open, the card goes and the page
 * says why (`onGone`; review of #62 by CS 2).
 */
function SetupProposalStatus({ setup, onGone }: { setup: Setup; onGone: (message: string | null) => void }) {
  const change = setup.setup_proposal!
  const accept = useAcceptSetupProposal(setup.booking_id, onGone)
  const drop = useDropSetupProposal(setup.booking_id, onGone)
  useEffect(() => onGone(null), [onGone]) // a change is open again: the note about the last one goes
  const partner = firstName(setup.partner.name)
  const busy = accept.isPending || drop.isPending
  const error = (accept.isError && errorMessage(accept.error)) || (drop.isError && errorMessage(drop.error))

  return (
    <div role="status" className="grid gap-3 rounded-2xl bg-accent px-5 py-4 text-sm text-accent-foreground">
      <p className="font-medium">
        {change.by_me ? "You proposed a change to the setup:" : `${atStart(partner)} proposes a change to the setup:`}
      </p>
      <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-[auto_1fr]">
        {differences(setup, change).map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="text-muted-foreground">{label}</dt>
            <dd className="whitespace-pre-wrap break-words">{value}</dd>
          </div>
        ))}
      </dl>
      <p>
        {change.by_me
          ? `Waiting for ${partner}. Until then the setup you both agreed on applies.`
          : "The setup you both agreed on applies unless you accept."}{" "}
        Open until the start.
      </p>
      <div className="flex flex-wrap gap-2">
        {change.by_me ? (
          <Button size="sm" variant="outline" disabled={busy} onClick={() => drop.mutate(change.created_at)}>
            {drop.isPending ? "Withdrawing…" : "Withdraw"}
          </Button>
        ) : (
          <>
            <Button size="sm" disabled={busy} onClick={() => accept.mutate(change.created_at)}>
              {accept.isPending ? "Accepting…" : "Accept change"}
            </Button>
            <Button size="sm" variant="outline" disabled={busy} onClick={() => drop.mutate(change.created_at)}>
              {drop.isPending ? "Declining…" : "Decline"}
            </Button>
          </>
        )}
      </div>
      <FormError>{error}</FormError>
    </div>
  )
}

/**
 * #54: propose a new time (same length and format) or to cancel together. The partner accepts
 * or declines on this page and gets a mail; until then nothing changes. A new proposal replaces the
 * open one. The server checks the time again (future, 90 days, no overlap for either of the two).
 */
function ChangeSession({ setup }: { setup: Setup }) {
  const propose = usePropose(setup.booking_id)
  const partner = firstName(setup.partner.name)
  const current = toLocalParts(setup.start)
  const [chosenDate, setDate] = useState(current.date)
  const today = localDate(0)
  const date = chosenDate < today ? today : chosenDate // a page left open overnight, as in slots.tsx
  const [time, setTime] = useState(current.time)
  const [sent, setSent] = useState<"time" | "cancel" | null>(null)
  // The current time is filled in: only a changed one can be proposed (review of #61 by CS 2)
  const unchanged = date === current.date && time === current.time
  const replaces = setup.proposal
    ? setup.proposal.by_me
      ? " It replaces your open proposal."
      : ` It replaces ${partner}’s proposal.`
    : ""

  function send(body: { kind: "time" | "cancel"; start?: string }) {
    setSent(null)
    propose.mutate(body, {
      onSuccess: () => {
        setSent(body.kind)
        toast(body.kind === "time" ? "New time proposed" : "Cancellation proposed")
      },
    })
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    send({ kind: "time", start: toUtcIso(date, time) })
  }

  return (
    <section aria-labelledby="change" className="grid gap-6 border-t pt-8 text-sm">
      <div className="grid gap-1">
        <h2 id="change" className="text-base font-medium">
          Move or cancel together
        </h2>
        <p className="text-muted-foreground">
          {atStart(partner)} gets an e-mail and accepts or declines here. Until then nothing changes.{replaces}
        </p>
      </div>
      <form onSubmit={submit} className="grid max-w-md gap-3" aria-label="Propose a new time">
        <div className="grid grid-cols-[1fr_8rem] gap-3">
          <DatePicker label="New day" value={date} onChange={setDate} min={today} max={localDate(90)} />
          <TimeInput label="New start" value={time} onChange={setTime} />
        </div>
        <p className="text-muted-foreground">
          Same length and format ({setup.duration_minutes} min).
          {isAbroad && " Times are in your time zone."}
        </p>
        <Button
          type="submit"
          variant="outline"
          size="sm"
          className="justify-self-start"
          disabled={propose.isPending || unchanged}
        >
          Propose new time
        </Button>
      </form>
      {setup.proposal?.by_me && setup.proposal.kind === "cancel" ? (
        // feedback of Lukas (8.12.2026): proposing the same again only sent the mail a second time
        <p className="text-muted-foreground">You proposed to cancel, see above. {atStart(partner)} accepts or declines it.</p>
      ) : (
        <div className="grid justify-items-start gap-2">
          <p className="text-muted-foreground">
            {setup.agreed_cancel_points === 0
              ? `If ${partner} agrees to cancel, nobody gets a blacklist point.`
              : `If ${partner} agrees to cancel, you get ${pointsOf(setup.agreed_cancel_points)} for it, as the one who proposed it.`}
          </p>
          <Button variant="outline" size="sm" disabled={propose.isPending} onClick={() => send({ kind: "cancel" })}>
            Propose to cancel
          </Button>
        </div>
      )}
      <FormError>{propose.isError && errorMessage(propose.error)}</FormError>
      {sent && (
        <p role="status" className="text-success">
          {sent === "time" ? "New time proposed." : "Cancellation proposed."} {atStart(partner)} gets an e-mail.
        </p>
      )}
    </section>
  )
}

/**
 * #54: either of the two ends the session for both, from its start until its planned end. The call
 * then closes for both, and the page goes on to the rating. A pop-up asks first.
 */
function EndSession({ setup, onDark = false }: { setup: Setup; onDark?: boolean }) {
  const now = useNow()
  const end = useEndSession(setup.booking_id)
  const [open, setOpen] = useState(false)
  const start = Date.parse(setup.start)
  if (setup.ended_at || now < start || now >= start + setup.duration_minutes * 60_000) return null
  // online with our call, while it is open: in the banner at the top, next to the call (decision Lukas, 10.12.2026)
  if (!onDark && callOpen(setup, now)) return null
  // A12: ended before then, neither can report a no-show; in the video call the one who stayed
  // still can, if only they joined it (ratings.ENDED_EARLY, re-review of #62 by CS 2)
  const early = now < start + NO_SHOW_DELAY_MS
  const partner = firstName(setup.partner.name)

  function change(next: boolean) {
    if (end.isPending) return
    if (next) end.reset()
    setOpen(next)
  }

  return (
    <AlertDialog open={open} onOpenChange={change}>
      <AlertDialogTrigger asChild>
        {/* red, as it ends something for good; tinted, not filled, so "Join the call" stays the main button */}
        <Button
          variant="destructive"
          size={onDark ? "lg" : "sm"}
          className={
            onDark
              ? "h-12 bg-red-400/20 px-5 text-red-100 hover:bg-red-400/30 focus-visible:ring-red-200/50"
              : "mt-3 justify-self-start"
          }
        >
          {setup.video_call ? <PhoneOff aria-hidden /> : <CircleStop aria-hidden />}
          End session for both
        </Button>
      </AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogTitle>End the session for both of you?</AlertDialogTitle>
        <AlertDialogDescription>
          {setup.video_call ? "The video call closes for both. " : ""}Then you rate {partner}. This cannot be
          undone.
          {early &&
            ` It is less than 15 minutes after the start: ending now means neither of you can report a no-show.${
              setup.video_call ? ` If ${partner} joined the video call and you did not, ${partner} can still report you.` : ""
            }`}
        </AlertDialogDescription>
        <FormError>{end.isError && errorMessage(end.error)}</FormError>
        <div className="flex flex-wrap justify-end gap-2">
          <AlertDialogCancel asChild>
            <Button variant="ghost" disabled={end.isPending}>
              Keep going
            </Button>
          </AlertDialogCancel>
          <Button variant="destructive" disabled={end.isPending} onClick={() => end.mutate()}>
            {end.isPending ? "Ending…" : "Yes, end it"}
          </Button>
        </div>
      </AlertDialogContent>
    </AlertDialog>
  )
}

/** #54: one of the two ended the session early, and who (review of #61 by CS 2): on to the rating. */
function Ended({ setup }: { setup: Setup }) {
  const by = { me: " by you", partner: ` by ${firstName(setup.partner.name)}`, none: "" }[setup.ended_by ?? "none"]
  return (
    <div role="status" className="grid justify-items-start gap-3 rounded-2xl bg-muted px-5 py-4 text-sm">
      <p>
        This session was ended{by} at {formatMoment(setup.ended_at!)}.
      </p>
      <Button asChild size="sm">
        <Link to={`/sessions/${setup.booking_id}/rate`}>Rate {firstName(setup.partner.name)}</Link>
      </Button>
    </div>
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
 * ADR-0006: the video call opens 15 minutes before the start (#76) and closes 30 minutes after the planned
 * end; the server checks the same times. While it is open, the join panel comes first on the page.
 * The call has its own page (call.html), loaded in full, so Zoom's code and its styles stay off all
 * other pages.
 */
/** Our video call of an online session is open: the banner at the top, with "End session for both" in it. */
function callOpen(setup: Setup, now: number): boolean {
  return (
    setup.online &&
    setup.video_call &&
    !setup.ended_at &&
    setup.call_available &&
    callPhase(setup.call_opens_at, setup.call_closes_at, now) === "open"
  )
}

function OpenCall({ setup }: { setup: Setup }) {
  const now = useNow()
  if (!callOpen(setup, now)) return null
  return (
    <JoinCallPanel bookingId={setup.booking_id} partner={firstName(setup.partner.name)}>
      <EndSession setup={setup} onDark />
    </JoinCallPanel>
  )
}

/** Before and after the call: when it opens, or that it ended (the panel above while it is open). */
function JoinCall({ setup }: { setup: Setup }) {
  const now = useNow()
  const phase = callPhase(setup.call_opens_at, setup.call_closes_at, now)
  if (phase === "ended" || setup.ended_at) return <p className="text-sm">{CALL_LABEL}: the call has ended.</p>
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
