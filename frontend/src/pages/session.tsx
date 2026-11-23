import { type FormEvent, useId, useState } from "react"
import { Link, useParams } from "react-router"

import { AppShell, PersonSummary, SessionTime } from "@/components/app-shell"
import { Choices, Field, FormError } from "@/components/form"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { errorMessage } from "@/lib/auth"
import { type Setup, type SetupFields, useAgreeSetup, useSaveSetup, useSetup } from "@/lib/slots"
import { formatDay } from "@/lib/time"

const firstName = (name: string) => name.split(" ")[0]

/**
 * FR-11: the two students agree on the setup of one session. Either proposes by saving (that
 * counts as their agreement once there is a link or a place); the other agrees to exactly the
 * version they see. Any change asks the other to agree again (FR-12). The deadline of FR-12 is
 * not shown yet: it waits for the decision on bookings made shortly before the start.
 */
export function SessionPage() {
  const bookingId = Number(useParams().id)
  const setup = useSetup(bookingId)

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
        <section aria-label="When and with whom" className="grid gap-1">
          <p className="text-sm text-muted-foreground">{formatDay(data.start)}</p>
          <SessionTime start={data.start} minutes={data.duration_minutes} online={data.online} />
          {data.online && data.location.startsWith("https://") && (
            <p className="text-sm">
              <MeetingLink href={data.location} />
            </p>
          )}
          {!data.online && data.location && <p className="text-sm">{data.location}</p>}
          <PersonSummary prefix="With" person={data.partner} />
        </section>
        <Status setup={data} />
        {data.editable ? (
          // A new version from the server (saved by either) starts the form again from it.
          <SetupForm key={data.version ?? "new"} setup={data} />
        ) : (
          <Summary setup={data} />
        )}
        <Link to="/overview" className="justify-self-start text-sm underline underline-offset-4">
          Back to the overview
        </Link>
      </div>
    </AppShell>
  )
}

function Status({ setup }: { setup: Setup }) {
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
      {setup.editable && setup.agreed_by_partner && !setup.agreed_by_me && setup.version && (
        <div className="grid justify-items-start gap-2">
          <Button size="sm" disabled={agree.isPending} onClick={() => agree.mutate(setup.version!)}>
            {agree.isPending ? "Agreeing…" : "Agree to this setup"}
          </Button>
          <FormError>{agree.isError && errorMessage(agree.error)}</FormError>
        </div>
      )}
    </div>
  )
}

function SetupForm({ setup }: { setup: Setup }) {
  const save = useSaveSetup(setup.booking_id)
  const [fields, setFields] = useState<SetupFields>({
    focus: setup.focus,
    online: setup.online,
    location: setup.location,
    preparation: setup.preparation,
  })
  const [error, setError] = useState<string>()
  const update = (changes: Partial<SetupFields>) => setFields({ ...fields, ...changes })
  const changed = (["focus", "online", "location", "preparation"] as const).some((k) => fields[k] !== setup[k])
  const partner = firstName(setup.partner.name)

  function submit(event: FormEvent) {
    event.preventDefault()
    const location = fields.location.trim()
    if (fields.online && location && !/^https:\/\/\S+$/.test(location)) {
      setError("Paste the meeting link, starting with https://.")
      return
    }
    setError(undefined)
    save.mutate({ ...fields, location })
  }

  return (
    <form className="grid gap-6" onSubmit={submit} noValidate>
      <h2 className="text-xl font-medium tracking-[-0.02em]">Setup</h2>
      <Choices
        legend="Where"
        multiple={false}
        options={[
          { value: "online", label: "Online" },
          { value: "in_person", label: "In person" },
        ]}
        value={[fields.online ? "online" : "in_person"]}
        onChange={([where]) => update({ online: where === "online", location: "" })}
      />
      {fields.online ? (
        <Field
          label="Meeting link"
          hint="Create a meeting in Zoom, Microsoft Teams or Google Meet and paste the link."
          placeholder="https://…"
          inputMode="url"
          value={fields.location}
          error={error}
          onChange={(e) => update({ location: e.target.value })}
        />
      ) : (
        <Field
          label="Place"
          hint="Where on campus or elsewhere, as exact as needed to find each other."
          placeholder="e.g. Library, group room 3"
          maxLength={500}
          value={fields.location}
          onChange={(e) => update({ location: e.target.value })}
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

/** After the start: the agreed setup, read only. */
function Summary({ setup }: { setup: Setup }) {
  const rows: [string, string][] = [
    [setup.online ? "Meeting link" : "Place", setup.location || "Not set"],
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

function MeetingLink({ href }: { href: string }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className="break-all underline underline-offset-4">
      {href}
    </a>
  )
}
