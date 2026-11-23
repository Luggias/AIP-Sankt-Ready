import { useState } from "react"
import { useNavigate } from "react-router"

import { AppShell, EmptyState, PersonLine, PersonTags } from "@/components/app-shell"
import { FormError } from "@/components/form"
import { Button } from "@/components/ui/button"
import { errorMessage } from "@/lib/auth"
import { type OpenSlot, useBook, useOpenSlots } from "@/lib/slots"
import { byDay, formatTimeRange } from "@/lib/time"

/**
 * FR-7: book a free slot of another student. For now a plain list of all open slots; package E
 * puts the search with filters (FR-5, FR-6, BWL 1's find_partners) in front of it.
 */
export function FindPage() {
  const slots = useOpenSlots()

  return (
    <AppShell
      title="Book a slot"
      intro="Open slots of other students, earliest first. Booking takes one click; you agree on the details afterwards."
    >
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
                  <OpenSlotRow key={slot.id} slot={slot} />
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}
    </AppShell>
  )
}

function OpenSlotRow({ slot }: { slot: OpenSlot }) {
  const book = useBook()
  const navigate = useNavigate()
  const [confirming, setConfirming] = useState(false)

  return (
    <li className="grid gap-3 py-5 sm:grid-cols-[1fr_auto] sm:items-start">
      <div className="min-w-0">
        <p className="text-lg tabular-nums">
          {formatTimeRange(slot.start, slot.duration_minutes)}
          <span className="ml-3 text-sm text-muted-foreground">{slot.online ? "Online" : "On campus"}</span>
        </p>
        <PersonLine person={slot.owner} />
        <PersonTags person={slot.owner} />
        <FormError>{book.isError && errorMessage(book.error)}</FormError>
      </div>
      {confirming ? (
        <div className="flex gap-2 sm:justify-end">
          <Button variant="ghost" onClick={() => setConfirming(false)} disabled={book.isPending}>
            Back
          </Button>
          <Button
            disabled={book.isPending}
            onClick={() => book.mutate(slot.id, { onSuccess: () => navigate("/overview?booked=1") })}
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
