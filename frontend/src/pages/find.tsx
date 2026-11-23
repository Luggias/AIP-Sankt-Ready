import { useState } from "react"
import { useNavigate } from "react-router"

import { AppShell, EmptyState, PersonSummary, SessionTime } from "@/components/app-shell"
import { Button } from "@/components/ui/button"
import { errorMessage } from "@/lib/auth"
import { type OpenSlot, useBook, useOpenSlots } from "@/lib/slots"
import { byDay } from "@/lib/time"

/**
 * FR-7: book a free slot of another student. For now a plain list of all open slots; package E
 * puts the search with filters (FR-5, FR-6, BWL 1's find_partners) in front of it.
 */
export function FindPage() {
  const slots = useOpenSlots()
  // Kept here, not in the row: after a failed booking the list reloads and the slot's row
  // disappears, and with it any message inside it (CS 1 and review of PR #5).
  const [notice, setNotice] = useState<string>()

  return (
    <AppShell
      title="Book a slot"
      intro="Open slots of other students, earliest first. Booking takes one click; you agree on the details afterwards."
    >
      {notice && (
        <div role="alert" className="mb-8 flex max-w-3xl items-start justify-between gap-4 rounded-2xl bg-destructive/8 px-5 py-4 text-sm text-destructive">
          <p>{notice}</p>
          <button type="button" className="shrink-0 underline underline-offset-4" onClick={() => setNotice(undefined)}>
            Dismiss
          </button>
        </div>
      )}
      {slots.isPending && <p className="text-muted-foreground">Loading open slots…</p>}
      {slots.isError && <p className="text-destructive">{errorMessage(slots.error)}</p>}
      {slots.data && !slots.data.length && (
        <EmptyState title="No open slots right now">
          As soon as someone publishes a slot, it shows up here. Publish your own slots too, so others can book you.
        </EmptyState>
      )}
      {slots.data && slots.data.length > 0 && (
        <div className="grid max-w-3xl gap-10">
          {byDay(slots.data).map((group) => (
            <section key={group.day} className="grid gap-2" aria-label={group.day}>
              <h2 className="text-sm font-medium text-muted-foreground">{group.day}</h2>
              <ul className="divide-y border-y">
                {group.items.map((slot) => (
                  <OpenSlotRow key={slot.id} slot={slot} onFailed={setNotice} />
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}
    </AppShell>
  )
}

function OpenSlotRow({ slot, onFailed }: { slot: OpenSlot; onFailed: (message: string) => void }) {
  const book = useBook()
  const navigate = useNavigate()
  const [confirming, setConfirming] = useState(false)

  return (
    <li className="grid gap-3 py-5 sm:grid-cols-[1fr_auto] sm:items-start">
      <div className="min-w-0">
        <SessionTime start={slot.start} minutes={slot.duration_minutes} online={slot.online} />
        <PersonSummary person={slot.owner} />
      </div>
      {confirming ? (
        <div className="flex gap-2 sm:justify-end">
          <Button variant="ghost" onClick={() => setConfirming(false)} disabled={book.isPending}>
            Back
          </Button>
          <Button
            disabled={book.isPending}
            onClick={() =>
              book.mutate(slot.id, {
                onSuccess: () => navigate("/overview?booked=1"),
                onError: (error) => {
                  onFailed(errorMessage(error))
                  setConfirming(false)
                  window.scrollTo({ top: 0, behavior: "smooth" })
                },
              })
            }
          >
            {book.isPending ? "Booking…" : "Confirm booking"}
          </Button>
        </div>
      ) : (
        <Button variant="outline" className="sm:justify-self-end" onClick={() => setConfirming(true)}>
          Book
        </Button>
      )}
    </li>
  )
}
