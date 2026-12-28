import { type KeyboardEvent, type ReactNode, useId, useMemo, useRef, useState } from "react"

import { Label } from "@/components/ui/label"
import { fold } from "@/lib/search"
import { cn } from "@/lib/utils"

/*
 * Two search fields with a suggestion list, following the ARIA combobox pattern
 * (arrow keys move through the list, Enter picks, Escape closes):
 * - SearchSelect: one value, picked from the list or, with allowFree, typed (programme, #120).
 * - TagInput: several values as pills inside the field (firms, languages). Values are
 *   separated by comma or Enter; text that is still typed is kept when the field loses focus.
 */

export interface Option {
  value: string
  label: string
  keywords?: string[] // abbreviations and aliases, also searched
  hint?: string // shown on the right in the list, e.g. "Tier 1"
}


function search(options: Option[], query: string, exclude: string[] = [], limit = 8) {
  const q = fold(query)
  if (!q) return []
  const hits = options.filter(
    (o) => !exclude.includes(o.value) && [o.label, ...(o.keywords ?? [])].some((t) => fold(t).includes(q)),
  )
  // Options whose label or abbreviation starts with the query come first.
  const starts = (o: Option) => [o.label, ...(o.keywords ?? [])].some((t) => fold(t).startsWith(q))
  return hits.sort((a, b) => Number(starts(b)) - Number(starts(a))).slice(0, limit)
}

/** Option that the typed text names exactly (label, value or alias). */
function exact(options: Option[], text: string, key: (t: string) => string = fold) {
  const k = key(text)
  return options.find((o) => [o.value, o.label, ...(o.keywords ?? [])].some((t) => key(t) === k))
}

function FieldShell({
  id,
  label,
  hint,
  error,
  footer,
  children,
}: {
  id: string
  label: ReactNode
  hint?: ReactNode
  error?: string
  footer?: ReactNode
  children: ReactNode
}) {
  return (
    <div className="grid gap-2">
      <Label htmlFor={id}>{label}</Label>
      {hint && (
        <p id={`${id}-hint`} className="-mt-0.5 text-sm text-muted-foreground">
          {hint}
        </p>
      )}
      <div className="relative">{children}</div>
      {error && (
        <p id={`${id}-error`} className="text-sm text-destructive">
          {error}
        </p>
      )}
      {footer}
    </div>
  )
}

function Listbox({
  id,
  options,
  active,
  onPick,
}: {
  id: string
  options: Option[]
  active: number
  onPick: (option: Option) => void
}) {
  if (!options.length) return null
  return (
    <ul
      id={id}
      role="listbox"
      className="absolute inset-x-0 top-full z-20 mt-2 max-h-72 overflow-auto rounded-2xl border bg-popover p-1.5 shadow-[0_12px_32px_-12px_rgb(29_26_32/0.25)]"
    >
      {options.map((option, i) => (
        <li
          key={option.value}
          id={`${id}-${i}`}
          role="option"
          aria-selected={i === active}
          // mousedown, not click: picking must happen before the input loses focus
          onMouseDown={(e) => {
            e.preventDefault()
            onPick(option)
          }}
          className={cn(
            "flex items-baseline justify-between gap-4 rounded-xl px-3 py-2 text-sm",
            i === active ? "bg-accent text-accent-foreground" : "hover:bg-muted",
          )}
        >
          <span>{option.label}</span>
          {option.hint && <span className="shrink-0 text-xs text-muted-foreground">{option.hint}</span>}
        </li>
      ))}
    </ul>
  )
}

/** `first`: the option marked before any arrow key, -1 for none; then Enter picks nothing. */
function useListKeys(count: number, onPick: (index: number) => void, onClose: () => void, first = 0) {
  const [active, setActive] = useState(first)
  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (!count) return false
    if (event.key === "ArrowDown") setActive((a) => (a + 1) % count)
    else if (event.key === "ArrowUp") setActive((a) => (a <= 0 ? count - 1 : a - 1))
    else if (event.key === "Enter" && active >= 0) onPick(Math.min(active, count - 1))
    else if (event.key === "Escape") onClose()
    else return false
    event.preventDefault()
    return true
  }
  return { active: Math.min(active, Math.max(count - 1, 0)), setActive, onKeyDown }
}

export function SearchSelect({
  label,
  hint,
  error,
  options,
  value,
  onChange,
  allowFree = false,
  placeholder,
}: {
  label: ReactNode
  hint?: ReactNode
  error?: string
  options: Option[]
  value: string
  onChange: (value: string) => void
  allowFree?: boolean
  placeholder?: string
}) {
  const id = useId()
  const [query, setQuery] = useState<string | null>(null) // null: not typing, show the value
  const selected = options.find((o) => o.value === value)
  const results = useMemo(() => search(options, query ?? ""), [options, query])
  const open = query !== null && results.length > 0

  function pick(option: Option) {
    onChange(option.value)
    setQuery(null)
  }
  /** Typed without picking: take the option it names, or with allowFree the text itself. Then only
   *  a full label counts: "Medicine" or "BWL" name one suggestion, but may mean the programme of
   *  another university (review of #120). */
  function commit(text: string) {
    if (allowFree) {
      const typed = text.trim().replace(/\s+/g, " ")
      onChange(options.find((o) => fold(o.label) === fold(typed))?.value ?? typed)
    } else {
      const match = text && (exact(options, text) ?? (results.length === 1 ? results[0] : undefined))
      if (match) onChange(match.value)
    }
    setQuery(null)
  }
  // With allowFree nothing is marked at first, so Enter keeps what was typed.
  const first = allowFree ? -1 : 0
  const keys = useListKeys(results.length, (i) => pick(results[i]), () => setQuery(null), first)

  return (
    <FieldShell id={id} label={label} hint={hint} error={error}>
      <input
        id={id}
        role="combobox"
        aria-expanded={open}
        aria-controls={`${id}-list`}
        aria-autocomplete="list"
        aria-activedescendant={open && keys.active >= 0 ? `${id}-list-${keys.active}` : undefined}
        aria-invalid={error ? true : undefined}
        aria-describedby={[hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(" ") || undefined}
        autoComplete="off"
        placeholder={placeholder}
        value={query ?? selected?.label ?? value}
        onChange={(e) => {
          setQuery(e.target.value)
          keys.setActive(first)
        }}
        onKeyDown={(e) => {
          if (keys.onKeyDown(e)) return
          // Escape drops what was typed, also without a list, so the blur of a second Escape
          // (escape-leaves-field.ts) does not take it (code review of the branch)
          if (e.key === "Escape" && query !== null) {
            e.preventDefault()
            setQuery(null)
          } else if (e.key === "Enter" && allowFree && query !== null) {
            if (open) e.preventDefault() // closes the list; without one, the form is sent next
            commit(query)
          }
        }}
        onBlur={() => query !== null && commit(query)}
        className="h-11 w-full rounded-xl border border-input bg-background px-4 text-base outline-none transition-colors placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 aria-invalid:border-destructive aria-invalid:ring-3 aria-invalid:ring-destructive/20 md:text-sm"
      />
      {open && <Listbox id={`${id}-list`} options={results} active={keys.active} onPick={pick} />}
    </FieldShell>
  )
}

export function TagInput({
  label,
  hint,
  options,
  value,
  onChange,
  allowFree = true,
  max = 10,
  placeholder,
  matchKey,
  footer,
}: {
  label: ReactNode
  hint?: ReactNode
  options: Option[]
  value: string[]
  onChange: (value: string[]) => void
  allowFree?: boolean
  max?: number
  placeholder?: string
  matchKey?: (text: string) => string // how typed text is compared with options and pills
  footer?: ReactNode
}) {
  const id = useId()
  const input = useRef<HTMLInputElement>(null)
  const [query, setQuery] = useState("")
  const [notice, setNotice] = useState<string>()
  const key = matchKey ?? fold
  const full = value.length >= max
  const results = useMemo(() => search(options, query, value), [options, query, value])
  const labelOf = (v: string) => options.find((o) => o.value === v)?.label ?? v

  /** Turn typed text (possibly "a, b, c") into pills. Known names get their canonical form. */
  function commit(text: string) {
    const next = [...value]
    const unknown: string[] = []
    for (const part of text.split(",").map((p) => p.trim().replace(/\s+/g, " ")).filter(Boolean)) {
      const known = exact(options, part, key)
      const item = known?.value ?? (allowFree ? part : undefined)
      if (!item) unknown.push(part)
      else if (next.length < max && !next.some((v) => key(v) === key(item))) next.push(item)
    }
    if (next.length !== value.length) onChange(next)
    setNotice(unknown.length ? `Not in the list: ${unknown.join(", ")}` : undefined)
    setQuery("")
  }
  const keys = useListKeys(
    results.length,
    (i) => commit(results[i].value),
    () => setQuery(""),
  )

  return (
    <FieldShell
      id={id}
      label={label}
      hint={hint}
      error={notice}
      footer={footer}
    >
      <div
        data-tag-box // the profile page styles it while locked
        className="flex min-h-11 w-full cursor-text flex-wrap items-center gap-1.5 rounded-xl border border-input bg-background px-2 py-1.5 transition-colors focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/50"
        onMouseDown={(e) => {
          if (e.target === e.currentTarget) {
            e.preventDefault()
            input.current?.focus()
          }
        }}
      >
        {value.map((item) => (
          <span key={item} className="flex items-center gap-0.5 rounded-full bg-accent py-0.5 pr-0.5 pl-3 text-sm text-accent-foreground">
            {labelOf(item)}
            <button
              type="button"
              className="grid size-6 place-items-center rounded-full hover:bg-background/70 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
              aria-label={`Remove ${labelOf(item)}`}
              onClick={() => onChange(value.filter((v) => v !== item))}
            >
              ×
            </button>
          </span>
        ))}
        <input
          ref={input}
          id={id}
          role="combobox"
          aria-expanded={results.length > 0}
          aria-controls={`${id}-list`}
          aria-autocomplete="list"
          aria-activedescendant={results.length ? `${id}-list-${keys.active}` : undefined}
          aria-describedby={hint ? `${id}-hint` : undefined}
          autoComplete="off"
          disabled={full}
          placeholder={full ? `${max} added` : value.length ? "" : placeholder}
          value={query}
          className="h-8 min-w-32 flex-1 bg-transparent px-2 text-base outline-none placeholder:text-muted-foreground md:text-sm"
          onChange={(e) => {
            const text = e.target.value
            if (text.includes(",")) commit(text) // typed or pasted a comma-separated list
            else {
              setQuery(text)
              keys.setActive(0)
            }
          }}
          onKeyDown={(e) => {
            if (keys.onKeyDown(e)) return
            if (e.key === "Enter" && query.trim()) {
              e.preventDefault()
              commit(query)
            } else if (e.key === "Escape" && query) {
              // drops what was typed, so the blur of a second Escape does not add it as a tag
              e.preventDefault()
              setQuery("")
            } else if (e.key === "Backspace" && !query && value.length) {
              onChange(value.slice(0, -1))
            }
          }}
          onBlur={() => query.trim() && commit(query)}
        />
      </div>
      <Listbox id={`${id}-list`} options={results} active={keys.active} onPick={(o) => commit(o.value)} />
    </FieldShell>
  )
}
