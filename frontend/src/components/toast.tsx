import { CircleCheck } from "lucide-react"
import { useSyncExternalStore } from "react"

/**
 * A short confirmation at the bottom after an action, with the same verb as its button: "Book" gives
 * "Booked …" (design review of CS 2, decision Lukas 8.12.2026). One at a time, gone after 3 seconds.
 * A plain store instead of a context, so `toast()` works from any mutation callback.
 */
type Toast = { id: number; text: string }

let current: Toast | null = null
let timer: ReturnType<typeof setTimeout> | undefined
const listeners = new Set<() => void>()
const emit = () => listeners.forEach((listener) => listener())

export function toast(text: string) {
  current = { id: (current?.id ?? 0) + 1, text }
  clearTimeout(timer)
  timer = setTimeout(() => {
    current = null
    emit()
  }, 3000)
  emit()
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

/** Mounted once next to the router. The live region stays in the page, so screen readers hear each toast. */
export function Toaster() {
  const shown = useSyncExternalStore(subscribe, () => current)
  return (
    <div
      role="status"
      aria-live="polite"
      // on phones above the links at the bottom (--tab-bar-space, index.css)
      className="pointer-events-none fixed inset-x-0 bottom-[max(1.5rem,calc(var(--tab-bar-space,0rem)+0.5rem))] z-50 flex justify-center px-4"
    >
      {shown && (
        <p
          key={shown.id}
          className="toast-in flex items-center gap-2 rounded-full bg-foreground py-2.5 pr-5 pl-4 text-sm text-background shadow-[0_12px_32px_-12px_rgb(29_26_32/0.45)]"
        >
          <CircleCheck aria-hidden className="size-4 shrink-0" strokeWidth={2.25} />
          {shown.text}
        </p>
      )}
    </div>
  )
}
