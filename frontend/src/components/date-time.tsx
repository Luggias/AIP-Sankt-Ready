import { CalendarIcon } from "lucide-react"
import { type KeyboardEvent, useId, useLayoutEffect, useMemo, useRef, useState } from "react"

import { Calendar } from "@/components/ui/calendar"
import { Label } from "@/components/ui/label"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { toQuarterHour } from "@/lib/time"
import { cn } from "@/lib/utils"

const toIsoDate = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`
const fromIsoDate = (s: string) => {
  const [y, m, d] = s.split("-").map(Number)
  return new Date(y, m - 1, d)
}
const dayLabel = new Intl.DateTimeFormat("en-GB", { weekday: "short", day: "numeric", month: "short" })

/** Day picker in the app's style (the browser's own date popup cannot be styled). */
export function DatePicker({
  label,
  value,
  onChange,
  min,
  max,
}: {
  label: string
  value: string // "YYYY-MM-DD"
  onChange: (value: string) => void
  min: string
  max: string
}) {
  const id = useId()
  const [open, setOpen] = useState(false)
  const selected = fromIsoDate(value)
  return (
    <div className="grid gap-2">
      <Label htmlFor={id}>{label}</Label>
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <button
            id={id}
            type="button"
            className="flex h-11 w-full items-center justify-between gap-2 rounded-xl border border-input bg-background px-4 text-left text-base outline-none transition-colors hover:bg-muted/50 focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm"
          >
            <span>{dayLabel.format(selected)}</span>
            <CalendarIcon className="size-4 text-muted-foreground" aria-hidden="true" />
          </button>
        </PopoverTrigger>
        <PopoverContent className="w-auto rounded-2xl p-2" align="start">
          <Calendar
            mode="single"
            required
            selected={selected}
            defaultMonth={selected}
            weekStartsOn={1}
            disabled={[{ before: fromIsoDate(min) }, { after: fromIsoDate(max) }]}
            onSelect={(day) => {
              if (day) {
                onChange(toIsoDate(day))
                setOpen(false)
              }
            }}
            className="[--cell-size:--spacing(10)]"
          />
        </PopoverContent>
      </Popover>
    </div>
  )
}

// All quarter hours of a day: "00:00" … "23:45".
const QUARTERS = Array.from({ length: 96 }, (_, i) => {
  const minutes = i * 15
  return `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`
})
// The quarter hour a time stands at, or the next one ("14:07" is at 14:15).
const quarterOf = (time: string) => Math.max(0, QUARTERS.findIndex((t) => t >= time))

/** Time field: type freely ("14", "1415", "9.30") or pick from the quarter hours. */
export function TimeInput({
  label,
  value,
  onChange,
}: {
  label: string
  value: string // "HH:MM"
  onChange: (value: string) => void
}) {
  const id = useId()
  const [text, setText] = useState<string | null>(null) // null: not typing
  const [active, setActive] = useState(0)
  // Arrow keys moved the highlight: Enter takes it, also when the text is a complete time.
  const [moved, setMoved] = useState(false)
  const [invalid, setInvalid] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const list = useRef<HTMLUListElement>(null)

  // Typing again after a choice must replace the time, not append to it ("16:15" + "9" was
  // "16:159", which is no time, so the old value stayed). Selecting the text does that.
  const selectAll = () =>
    requestAnimationFrame(() => {
      if (document.activeElement === input.current) input.current?.select()
    })

  // #49 (weekly of 2.12.2026): every quarter hour of the day, not only the next eight. The list
  // opens at the current time; typing still narrows it down.
  const suggestions = useMemo(() => {
    if (text === null) return []
    const digits = text.replace(/\D/g, "")
    if (text === value || !digits) return QUARTERS
    // "9" finds 09:00 and 09:15 …, "14" finds 14:00 …, "143" finds 14:30 and 14:45.
    return QUARTERS.filter((t) => {
      const hhmm = t.replace(":", "")
      return hhmm.startsWith(digits) || hhmm.startsWith(`0${digits}`)
    })
  }, [text, value])
  const open = text !== null && suggestions.length > 0

  // Opening shows the current time at the top of the list; the arrow keys keep the highlighted
  // time in view. Scrolled by hand, so the page itself does not move.
  const opened = useRef(false)
  useLayoutEffect(() => {
    const option = open ? document.getElementById(`${id}-${active}`) : null
    if (!list.current || !option) {
      opened.current = false
      return
    }
    const box = list.current
    const top = option.offsetTop - 6 // the list's padding
    if (!opened.current) box.scrollTop = top
    else if (top < box.scrollTop) box.scrollTop = top
    else if (option.offsetTop + option.offsetHeight + 6 > box.scrollTop + box.clientHeight)
      box.scrollTop = option.offsetTop + option.offsetHeight + 6 - box.clientHeight
    opened.current = true
  }, [open, active, suggestions, id])

  function start() {
    setText(value)
    setActive(quarterOf(value))
    setMoved(false)
    selectAll()
  }

  function commit(choice?: string) {
    // Nothing typed, or the field emptied: keep the time, no error (review of PR #5).
    const untouched = text === null || text === value || text.trim() === ""
    const result = choice ?? (untouched ? value : toQuarterHour(text))
    if (result) {
      onChange(result)
      setInvalid(false)
    } else {
      setInvalid(true)
    }
    setText(null)
    selectAll()
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowDown" && open) {
      setActive((a) => (a + 1) % suggestions.length)
      setMoved(true)
    } else if (event.key === "ArrowUp" && open) {
      setActive((a) => (a - 1 + suggestions.length) % suggestions.length)
      setMoved(true)
    } else if (event.key === "Enter") {
      // A complete time ("14:07", "1407", "930") is taken as typed and rounded up;
      // a fragment ("14") or a time chosen with the arrow keys takes the highlighted one.
      const complete = !moved && text !== null && /[:.hH]|^\s*\d{3,4}\s*$/.test(text)
      commit(complete || !open ? undefined : suggestions[active])
    } else if (event.key === "Escape" && text !== null) {
      setText(null) // the first Escape drops what was typed; the next one leaves the field
    } else {
      return
    }
    event.preventDefault()
  }

  return (
    <div className="grid gap-2">
      <Label htmlFor={id}>{label}</Label>
      <div className="relative">
        <input
          id={id}
          ref={input}
          role="combobox"
          aria-expanded={open}
          aria-controls={`${id}-list`}
          aria-autocomplete="list"
          aria-activedescendant={open ? `${id}-${active}` : undefined}
          aria-invalid={invalid || undefined}
          aria-describedby={invalid ? `${id}-error` : undefined}
          inputMode="numeric"
          autoComplete="off"
          value={text ?? value}
          // The time stays visible and is only selected, so typing replaces it (CS 1: the
          // field used to empty itself as soon as you clicked into it).
          onFocus={start}
          onMouseUp={() => {
            if (text === null) start()
          }}
          onChange={(e) => {
            setText(e.target.value)
            // Emptied: the whole day, still at the current time; typed: the first time that fits.
            setActive(e.target.value.replace(/\D/g, "") ? 0 : quarterOf(value))
            setMoved(false)
            setInvalid(false)
          }}
          onKeyDown={onKeyDown}
          onBlur={() => commit()}
          className="h-11 w-full rounded-xl border border-input bg-background px-4 text-base tabular-nums outline-none transition-colors focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 aria-invalid:border-destructive md:text-sm"
        />
        {open && (
          <ul
            ref={list}
            id={`${id}-list`}
            role="listbox"
            className="absolute inset-x-0 top-full z-20 mt-2 max-h-64 overflow-auto rounded-2xl border bg-popover p-1.5 shadow-[0_12px_32px_-12px_rgb(29_26_32/0.25)]"
          >
            {suggestions.map((t, i) => (
              <li
                key={t}
                id={`${id}-${i}`}
                role="option"
                aria-selected={i === active}
                onMouseDown={(e) => {
                  e.preventDefault()
                  commit(t)
                }}
                className={cn(
                  "rounded-xl px-3 py-2 text-sm tabular-nums",
                  i === active ? "bg-accent text-accent-foreground" : "hover:bg-muted",
                )}
              >
                {t}
              </li>
            ))}
          </ul>
        )}
      </div>
      {/* Under the field, but outside the layout: the form does not jump (CS 1). */}
      <div className="relative h-0">
        {invalid && (
          <p id={`${id}-error`} className="absolute top-0.5 right-0 text-right text-xs whitespace-nowrap text-destructive">
            Not a time. Type e.g. 14:00 or 1415.
          </p>
        )}
      </div>
    </div>
  )
}
