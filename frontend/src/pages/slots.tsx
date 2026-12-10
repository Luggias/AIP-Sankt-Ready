import { type FormEvent, useId, useState } from "react"
import { CircleAlert, Trash2 } from "lucide-react"
import { Link, useSearchParams } from "react-router"

import { AppShell, EmptyState, PersonSummary, SessionTime } from "@/components/app-shell"
import { DatePicker, TimeInput } from "@/components/date-time"
import { Choices, FormError } from "@/components/form"
import { Loading } from "@/components/loading"
import { CalendarProposals } from "@/components/slot-proposals"
import { SlotTopicFields } from "@/components/slot-topic"
import { StatusChip } from "@/components/status-chip"
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { toast } from "@/components/toast"
import { Button } from "@/components/ui/button"
import { errorMessage, type Format, useMe } from "@/lib/auth"
import { DURATIONS, FORMATS, useDeleteSlot, useMySlots, usePublishSlot, useSlotTopic } from "@/lib/slots"
import { byDay, formatTimeRange, isAbroad, localDate, toUtcIso, zoneLabel } from "@/lib/time"

/**
 * FR-4 (and FR-25 right after sign-up): publish slots, see who booked them, delete free ones. Since
 * #49 (weekly of 2.12.2026) "Publish slots", with the proposals from the calendar (FR-33).
 */
export function SlotsPage() {
  const [params] = useSearchParams()
  const me = useMe()
  const firstName = me.data?.profile?.name.split(" ")[0]
  const welcome = params.get("welcome") !== null
  // #49: a slot is for one track, and one's own slots cannot overlap (review CS 2 of #59)
  const severalTracks = (me.data?.profile?.tracks.length ?? 0) > 1

  return (
    <AppShell
      title={welcome ? `Welcome, ${firstName ?? "and thanks"}. Now publish your first slots.` : "Publish slots"}
      intro={
        "Others can only book you when you have open slots. Pick times in the coming weeks when you can do a mock interview." +
        (severalTracks ? " Each slot is for one of your tracks, and your slots cannot overlap: a time goes to one track." : "")
      }
    >
      <div className="grid gap-16">
        <div className="grid gap-12 lg:grid-cols-[minmax(0,24rem)_1fr] lg:gap-16">
          <PublishForm />
          <MySlotList />
        </div>
        <CalendarProposals />
      </div>
    </AppShell>
  )
}

function PublishForm() {
  const id = useId()
  const publish = usePublishSlot()
  const [chosenDate, setDate] = useState(localDate(1))
  // A page left open overnight: a day that is now in the past becomes today (review of PR #5).
  const today = localDate(0)
  const date = chosenDate < today ? today : chosenDate
  const [time, setTime] = useState("14:00")
  // Session 2: one format per slot, and the format decides the possible lengths.
  const [format, setFormat] = useState<Format>("case_study")
  const [minutes, setMinutes] = useState("90")
  const lengths = DURATIONS[format]

  function chooseFormat(next: Format) {
    setFormat(next)
    if (!DURATIONS[next].includes(Number(minutes))) setMinutes(String(DURATIONS[next][0]))
  }
  const [mode, setMode] = useState<"online" | "in-person">("online")
  const topic = useSlotTopic()
  const [missing, setMissing] = useState(false)

  function submit(event: FormEvent) {
    event.preventDefault()
    setMissing(!topic.track)
    if (!topic.track) return
    publish.mutate(
      {
        start: toUtcIso(date, time),
        format,
        duration_minutes: Number(minutes),
        online: mode === "online",
        track: topic.track,
        languages: topic.languages,
      },
      { onSuccess: () => toast("Published. Others can book it now.") },
    )
  }

  return (
    <form onSubmit={submit} className="grid content-start gap-5 rounded-[1.5rem] bg-card p-6" aria-labelledby={`${id}-title`}>
      <h2 id={`${id}-title`} className="text-xl font-medium tracking-[-0.02em]">
        Publish a slot
      </h2>
      <div className="grid grid-cols-[1fr_8rem] gap-3">
        <DatePicker label="Day" value={date} onChange={setDate} min={today} max={localDate(90)} />
        <TimeInput label="Start" value={time} onChange={setTime} />
      </div>
      <SlotTopicFields topic={topic} missing={missing} />
      <Choices
        legend="Format"
        hint="What you practise in this session. Case study takes 90 or 120 minutes, technical 60, 90 or 120."
        multiple={false}
        options={FORMATS}
        value={[format]}
        onChange={([f]) => chooseFormat(f as Format)}
      />
      <Choices
        legend="Length"
        hint="For both of you together: you take turns, so 60 minutes are about 30 minutes each."
        multiple={false}
        options={lengths.map((d) => ({ value: String(d), label: `${d} min` }))}
        value={[minutes]}
        onChange={([m]) => setMinutes(m)}
      />
      <Choices
        legend="Where"
        multiple={false}
        options={[
          { value: "online", label: "Online" },
          { value: "in-person", label: "In person" },
        ]}
        value={[mode]}
        onChange={([m]) => setMode(m as "online" | "in-person")}
      />
      <p className="text-sm text-muted-foreground">
        {isAbroad
          ? `Times are in your time zone (${zoneLabel()}); the St. Gallen time is shown next to each slot.`
          : "Times are St. Gallen time."}{" "}
        Where you meet, or which video call you use, you agree on after the booking.
      </p>
      <FormError>{publish.isError && errorMessage(publish.error)}</FormError>
      <Button type="submit" size="lg" disabled={publish.isPending}>
        {publish.isPending ? "Publishing…" : "Publish slot"}
      </Button>
    </form>
  )
}

function MySlotList() {
  const slots = useMySlots()
  const remove = useDeleteSlot()
  // decision Lukas (8.12.2026): deleting a slot asks first, in the app's own dialog
  // `from`: the button that opened the dialog; it gets the focus back (review of #75 by CS 1, the dialog has no Trigger)
  const [asking, setAsking] = useState<{ id: number; when: string; from: HTMLElement; deleted?: boolean } | null>(null)
  const [open, setOpen] = useState(false) // apart from `asking`, so the title keeps the time while it fades out
  const ask = (slot: { id: number; when: string; from: HTMLElement }) => {
    setAsking(slot)
    setOpen(true)
  }

  if (slots.isPending) return <Loading label="Loading your slots…" />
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
                  <SessionTime
                    start={slot.start}
                    minutes={slot.duration_minutes}
                    format={slot.format}
                    online={slot.online}
                    track={slot.track}
                    languages={slot.languages}
                  />
                  {slot.booked_by && <PersonSummary prefix="Booked by" person={slot.booked_by} />}
                  {/* FR-34: a quiet note, no mail (CS 1, 25.11.2026) */}
                  {slot.calendar_clash && (
                    <p className="mt-1 flex items-center gap-1.5 text-sm text-muted-foreground">
                      <CircleAlert aria-hidden className="size-3.5 shrink-0" />
                      Note: your calendar shows you busy then.
                    </p>
                  )}
                </div>
                {slot.booked ? (
                  <StatusChip tone="done">Booked</StatusChip>
                ) : (
                  <div className="flex items-center gap-3">
                    <StatusChip tone="waiting">Open</StatusChip>
                    <Button
                      variant="destructive"
                      size="sm"
                      disabled={remove.isPending}
                      onClick={(event) => {
                        remove.reset()
                        ask({
                          from: event.currentTarget,
                          id: slot.id,
                          when: `${group.day}, ${formatTimeRange(slot.start, slot.duration_minutes)}`,
                        })
                      }}
                      aria-label={`Delete slot ${group.day} ${formatTimeRange(slot.start, slot.duration_minutes)}`}
                    >
                      <Trash2 aria-hidden />
                      Delete
                    </Button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </div>
      ))}
      <AlertDialog open={open} onOpenChange={(next) => !next && !remove.isPending && setOpen(false)}>
        <AlertDialogContent
          onCloseAutoFocus={(event) => {
            // after «Keep the slot» back to its button; a deleted slot's button goes with the refetch (code review)
            if (asking && !asking.deleted && asking.from.isConnected) {
              event.preventDefault()
              asking.from.focus()
            }
          }}
        >
          <AlertDialogTitle>Delete the slot on {asking?.when}?</AlertDialogTitle>
          <AlertDialogDescription>Nobody can book it anymore. You can publish a new one any time.</AlertDialogDescription>
          <FormError>{remove.isError && errorMessage(remove.error)}</FormError>
          <div className="flex flex-wrap justify-end gap-2">
            <AlertDialogCancel asChild>
              <Button variant="ghost" disabled={remove.isPending}>
                Keep the slot
              </Button>
            </AlertDialogCancel>
            <Button
              variant="destructive"
              disabled={remove.isPending}
              onClick={() =>
                asking &&
                remove.mutate(asking.id, {
                  onSuccess: () => {
                    setAsking({ ...asking, deleted: true })
                    setOpen(false)
                    toast("Slot deleted")
                  },
                })
              }
            >
              <Trash2 aria-hidden />
              {remove.isPending ? "Deleting…" : "Delete slot"}
            </Button>
          </div>
        </AlertDialogContent>
      </AlertDialog>
      <p className="text-sm text-muted-foreground">
        Booked sessions are listed in your <Link to="/overview" className="text-foreground underline underline-offset-4">overview</Link>.
      </p>
    </section>
  )
}
