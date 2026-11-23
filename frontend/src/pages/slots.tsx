import { type FormEvent, useId, useState } from "react"
import { Link, useSearchParams } from "react-router"

import { Choices, FormError } from "@/components/form"
import { AppShell, EmptyState, PersonLine } from "@/components/app-shell"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { errorMessage, useMe } from "@/lib/auth"
import { DURATIONS, useDeleteSlot, useMySlots, usePublishSlot } from "@/lib/slots"
import { byDay, formatTimeRange, zurichDate, zurichToUtcIso } from "@/lib/time"

// Quarter hours from 07:00 to 21:45 (the API accepts any quarter hour; this keeps the list short).
const TIMES = Array.from({ length: 60 }, (_, i) => {
  const minutes = 7 * 60 + i * 15
  return `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`
})

/** FR-4 (and FR-25 right after sign-up): publish slots, see who booked them, delete free ones. */
export function SlotsPage() {
  const [params] = useSearchParams()
  const me = useMe()
  const firstName = me.data?.profile?.name.split(" ")[0]
  const welcome = params.get("welcome") !== null

  return (
    <AppShell
      title={welcome ? `Welcome, ${firstName ?? "and thanks"}. Now publish your first slots.` : "My slots"}
      intro="Others can only book you when you have open slots. Pick times in the coming weeks when you can do a mock interview."
    >
      <div className="grid gap-12 lg:grid-cols-[minmax(0,24rem)_1fr] lg:gap-16">
        <PublishForm />
        <MySlotList />
      </div>
    </AppShell>
  )
}

function PublishForm() {
  const id = useId()
  const publish = usePublishSlot()
  const [date, setDate] = useState(zurichDate(1))
  const [time, setTime] = useState("14:00")
  const [minutes, setMinutes] = useState("60")
  const [mode, setMode] = useState<"online" | "on-site">("online")
  const [published, setPublished] = useState(false)

  function submit(event: FormEvent) {
    event.preventDefault()
    setPublished(false)
    publish.mutate(
      { start: zurichToUtcIso(date, time), duration_minutes: Number(minutes), online: mode === "online" },
      { onSuccess: () => setPublished(true) },
    )
  }

  return (
    <form onSubmit={submit} className="grid content-start gap-5 rounded-[1.5rem] bg-card p-6" aria-labelledby={`${id}-title`}>
      <h2 id={`${id}-title`} className="text-xl font-medium tracking-[-0.02em]">
        Publish a slot
      </h2>
      <div className="grid grid-cols-[1fr_auto] gap-3">
        <div className="grid gap-2">
          <Label htmlFor={`${id}-date`}>Day</Label>
          <Input
            id={`${id}-date`}
            type="date"
            min={zurichDate(0)}
            max={zurichDate(90)}
            value={date}
            onChange={(e) => setDate(e.target.value)}
            required
          />
        </div>
        <div className="grid gap-2">
          <Label htmlFor={`${id}-time`}>Start</Label>
          <select
            id={`${id}-time`}
            value={time}
            onChange={(e) => setTime(e.target.value)}
            className="h-11 rounded-xl border border-input bg-background px-3 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm"
          >
            {TIMES.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
        </div>
      </div>
      <Choices
        legend="Length"
        multiple={false}
        options={DURATIONS.map((d) => ({ value: String(d), label: `${d} min` }))}
        value={[minutes]}
        onChange={([m]) => setMinutes(m)}
      />
      <Choices
        legend="Where"
        multiple={false}
        options={[
          { value: "online", label: "Online" },
          { value: "on-site", label: "On campus" },
        ]}
        value={[mode]}
        onChange={([m]) => setMode(m as "online" | "on-site")}
      />
      <p className="text-sm text-muted-foreground">Times are St. Gallen time. Where exactly you meet, you agree on after the booking.</p>
      <FormError>{publish.isError && errorMessage(publish.error)}</FormError>
      {published && (
        <p role="status" className="text-sm text-success">
          Published. It now appears for others under “Book a slot”.
        </p>
      )}
      <Button type="submit" size="lg" disabled={publish.isPending}>
        {publish.isPending ? "Publishing…" : "Publish slot"}
      </Button>
    </form>
  )
}

function MySlotList() {
  const slots = useMySlots()
  const remove = useDeleteSlot()

  if (slots.isPending) return <p className="text-muted-foreground">Loading your slots…</p>
  if (slots.isError) return <p className="text-destructive">{errorMessage(slots.error)}</p>
  if (!slots.data.length) {
    return (
      <EmptyState title="No slots yet">
        Publish your first slot with the form. Three or four slots spread over the next two weeks make it easy for
        others to find a time.
      </EmptyState>
    )
  }

  return (
    <section aria-label="Your upcoming slots" className="grid content-start gap-8">
      {byDay(slots.data).map((group) => (
        <div key={group.day} className="grid gap-2">
          <h3 className="text-sm font-medium text-muted-foreground">{group.day}</h3>
          <ul className="divide-y border-y">
            {group.items.map((slot) => (
              <li key={slot.id} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 py-4">
                <div className="min-w-0">
                  <p className="text-lg tabular-nums">
                    {formatTimeRange(slot.start, slot.duration_minutes)}
                    <span className="ml-3 text-sm text-muted-foreground">{slot.online ? "Online" : "On campus"}</span>
                  </p>
                  {slot.booked_by && <PersonLine prefix="Booked by" person={slot.booked_by} />}
                </div>
                {slot.booked ? (
                  <span className="rounded-full bg-success/12 px-3 py-1 text-sm font-medium text-success">Booked</span>
                ) : (
                  <div className="flex items-center gap-3">
                    <span className="rounded-full bg-muted px-3 py-1 text-sm text-muted-foreground">Open</span>
                    <Button
                      variant="ghost"
                      size="sm"
                      disabled={remove.isPending}
                      onClick={() => remove.mutate(slot.id)}
                      aria-label={`Delete slot ${group.day} ${formatTimeRange(slot.start, slot.duration_minutes)}`}
                    >
                      Delete
                    </Button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </div>
      ))}
      <FormError>{remove.isError && errorMessage(remove.error)}</FormError>
      <p className="text-sm text-muted-foreground">
        Booked sessions are listed in your <Link to="/overview" className="text-foreground underline underline-offset-4">overview</Link>.
      </p>
    </section>
  )
}
