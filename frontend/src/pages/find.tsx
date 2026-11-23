import { useMemo, useState } from "react"
import { Link, useNavigate, useSearchParams } from "react-router"

import { AppShell, EmptyState, PersonSummary, SessionTime } from "@/components/app-shell"
import { SearchSelect } from "@/components/combobox"
import { Choices } from "@/components/form"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { errorMessage, type Format, type Gpa, type Track, useMe } from "@/lib/auth"
import { firmOptions, useFirms, useProgrammes } from "@/lib/firms"
import { COMMON_LANGUAGES, languageName } from "@/lib/languages"
import { type Criteria, FORMATS, type FreeSlot, type Match, TRACKS, useBook, useSearch } from "@/lib/slots"
import { formatDay } from "@/lib/time"

const GPAS: { value: Gpa | ""; label: string }[] = [
  { value: "", label: "Any" },
  { value: "5.5+", label: "5.5 and above" },
  { value: "5.0-5.49", label: "5.0 and above" },
]
const TIERS = [
  { value: "", label: "Any" },
  { value: "1", label: "Tier 1" },
  { value: "2", label: "Tier 2" },
  { value: "3", label: "Tier 3" },
]
const OPTIONAL = ["programme", "semester", "gpa", "tier", "firm"] as const
const SHOWN_SLOTS = 3

/**
 * FR-5, FR-6, FR-7: search for partners, then book one of their free slots. The filters live in
 * the URL, so the back button and a shared link keep them. Track, format and language start with
 * the student's own (first) choice from the profile.
 */
export function FindPage() {
  const me = useMe()
  const profile = me.data?.profile
  const [params, setParams] = useSearchParams()
  // Kept here, not in the row: after a failed booking the list reloads and the slot's row
  // disappears, and with it any message inside it (CS 1 and review of PR #5).
  const [notice, setNotice] = useState<string>()

  const criteria = useMemo((): Criteria | undefined => {
    if (!profile) return undefined
    const pick = <T extends string>(key: string, allowed: readonly T[], fallback: T) => {
      const value = params.get(key) as T | null
      return value && allowed.includes(value) ? value : fallback
    }
    const number = (key: string) => (params.get(key) ? Number(params.get(key)) : undefined)
    return {
      track: pick<Track>("track", TRACKS.map((t) => t.value), profile.tracks[0]),
      format: pick<Format>("format", FORMATS.map((f) => f.value), profile.formats[0]),
      language: params.get("language") || profile.languages[0],
      programme: params.get("programme") || undefined,
      semester: number("semester"),
      gpa: (params.get("gpa") as Gpa | null) || undefined,
      tier: number("tier") as Criteria["tier"],
      firm: params.get("firm") || undefined,
    }
  }, [params, profile])

  function update(changes: Partial<Record<keyof Criteria, string | undefined>>) {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value)
      else next.delete(key)
    }
    setParams(next, { replace: true })
  }

  const search = useSearch(criteria)

  return (
    <AppShell
      title="Book a slot"
      intro="Find students who practise what you practise, then book one of their free slots. Booking takes one click; you agree on the details afterwards."
    >
      {notice && (
        <div role="alert" className="mb-8 flex max-w-3xl items-start justify-between gap-4 rounded-2xl bg-destructive/8 px-5 py-4 text-sm text-destructive">
          <p>{notice}</p>
          <button type="button" className="shrink-0 underline underline-offset-4" onClick={() => setNotice(undefined)}>
            Dismiss
          </button>
        </div>
      )}
      {me.isPending && <p className="text-muted-foreground">Loading…</p>}
      {criteria && profile && (
        <div className="grid gap-12 lg:grid-cols-[minmax(0,22rem)_minmax(0,1fr)] lg:gap-16">
          <div className="grid content-start gap-6">
            <Filters criteria={criteria} ownLanguages={profile.languages} update={update} />
            {search.data && search.data.length > 0 && (
              // On phones the results come after all filters; this jumps there.
              <Button asChild variant="outline" className="justify-self-start lg:hidden">
                <a href="#search-results">
                  {search.data.length === 1 ? "Show 1 student" : `Show ${search.data.length} students`}
                </a>
              </Button>
            )}
          </div>
          <section id="search-results" aria-labelledby="results" className="grid scroll-mt-6 content-start gap-4">
            <h2 id="results" className="sr-only">
              Results
            </h2>
            {search.isPending && <p className="text-muted-foreground">Searching…</p>}
            {search.isError && <p className="text-destructive">{errorMessage(search.error)}</p>}
            {search.data && (
              <>
                <p aria-live="polite" className="text-sm text-muted-foreground">
                  {search.data.length === 1 ? "1 student" : `${search.data.length} students`} with free slots
                  {search.isPlaceholderData && " · updating…"}
                </p>
                {search.data.length === 0 ? (
                  <EmptyState title="Nobody fits right now">
                    {OPTIONAL.some((key) => criteria[key] !== undefined)
                      ? "Try fewer filters, or another track, format or language. "
                      : "Try another track, format or language. "}
                    New slots show up here as soon as someone publishes them.
                    <span className="mt-4 block">
                      <Button asChild size="sm" variant="outline">
                        <Link to="/slots">Publish your own slots</Link>
                      </Button>
                    </span>
                  </EmptyState>
                ) : (
                  <ul className={`divide-y border-y transition-opacity ${search.isPlaceholderData ? "opacity-60" : ""}`}>
                    {search.data.map((match) => (
                      <MatchItem key={match.person.id} match={match} onFailed={setNotice} />
                    ))}
                  </ul>
                )}
              </>
            )}
          </section>
        </div>
      )}
    </AppShell>
  )
}

function Filters({
  criteria,
  ownLanguages,
  update,
}: {
  criteria: Criteria
  ownLanguages: string[]
  update: (changes: Partial<Record<keyof Criteria, string | undefined>>) => void
}) {
  const programmes = useProgrammes()
  const firms = useFirms()
  const activeOptional = OPTIONAL.filter((key) => criteria[key] !== undefined).length
  // Open when a filter is set, but not on phones, where it would push the results far down.
  const [more, setMore] = useState(() => activeOptional > 0 && window.matchMedia("(min-width: 64rem)").matches)

  const languages = [...new Set([...ownLanguages, ...COMMON_LANGUAGES, criteria.language])].map((code) => ({
    value: code,
    label: languageName(code),
  }))
  const programmeOptions = (programmes.data ?? []).map((p) => ({
    value: p.label,
    label: p.label,
    keywords: [p.abbreviation, ...p.aliases],
  }))

  return (
    <section aria-label="Filters" className="grid content-start gap-7">
      <Choices
        legend="Track"
        multiple={false}
        options={TRACKS}
        value={[criteria.track]}
        onChange={([track]) => update({ track })}
      />
      <Choices
        legend="Format"
        multiple={false}
        options={FORMATS}
        value={[criteria.format]}
        onChange={([format]) => update({ format })}
      />
      <Choices
        legend="Language"
        multiple={false}
        options={languages}
        value={[criteria.language]}
        onChange={([language]) => update({ language })}
      />

      <div className="grid gap-6 border-t pt-6">
        <button
          type="button"
          aria-expanded={more}
          aria-controls="more-filters"
          onClick={() => setMore(!more)}
          className="flex items-center justify-between text-left text-sm font-medium"
        >
          <span>
            More filters
            {activeOptional > 0 && <span className="ml-2 font-normal text-muted-foreground">({activeOptional} active)</span>}
          </span>
          <span aria-hidden className="text-muted-foreground">
            {more ? "−" : "+"}
          </span>
        </button>
        {more && (
          <div id="more-filters" className="grid gap-6">
            <SearchSelect
              label="Programme"
              placeholder="Any programme"
              options={programmeOptions}
              value={criteria.programme ?? ""}
              onChange={(programme) => update({ programme })}
            />
            <SemesterSelect value={criteria.semester} onChange={(semester) => update({ semester })} />
            <Choices
              legend="GPA"
              hint="Students who did not give their GPA are left out."
              multiple={false}
              options={GPAS}
              value={[criteria.gpa ?? ""]}
              onChange={([gpa]) => update({ gpa })}
            />
            <Choices
              legend="At least one internship in"
              multiple={false}
              options={TIERS}
              value={[criteria.tier ? String(criteria.tier) : ""]}
              onChange={([tier]) => update({ tier })}
            />
            <SearchSelect
              label="Preparing for"
              placeholder="Any firm, e.g. McKinsey"
              options={firmOptions(firms.data)}
              value={criteria.firm ?? ""}
              onChange={(firm) => update({ firm })}
            />
            {activeOptional > 0 && (
              <Button
                variant="outline"
                size="sm"
                className="justify-self-start"
                onClick={() => update(Object.fromEntries(OPTIONAL.map((key) => [key, undefined])))}
              >
                Clear these filters
              </Button>
            )}
          </div>
        )}
      </div>
    </section>
  )
}

function SemesterSelect({ value, onChange }: { value?: number; onChange: (value: string | undefined) => void }) {
  return (
    <div className="grid gap-2">
      <Label htmlFor="semester">From semester</Label>
      <select
        id="semester"
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value || undefined)}
        className="h-11 w-40 rounded-xl border border-input bg-background px-4 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm"
      >
        <option value="">Any</option>
        {Array.from({ length: 12 }, (_, i) => i + 1).map((n) => (
          <option key={n} value={n}>
            {n} or higher
          </option>
        ))}
      </select>
    </div>
  )
}

function MatchItem({ match, onFailed }: { match: Match; onFailed: (message: string) => void }) {
  const [all, setAll] = useState(false)
  const shown = all ? match.slots : match.slots.slice(0, SHOWN_SLOTS)
  const hidden = match.slots.length - shown.length

  return (
    <li className="grid gap-4 py-6">
      <PersonSummary person={match.person} />
      <ul className="grid gap-2" aria-label={`Free slots of ${match.person.name}`}>
        {shown.map((slot) => (
          <SlotRow key={slot.id} slot={slot} onFailed={onFailed} />
        ))}
      </ul>
      {hidden > 0 && (
        <button
          type="button"
          className="justify-self-start text-sm underline underline-offset-4"
          onClick={() => setAll(true)}
        >
          {hidden === 1 ? "Show 1 more time" : `Show ${hidden} more times`}
        </button>
      )}
    </li>
  )
}

function SlotRow({ slot, onFailed }: { slot: FreeSlot; onFailed: (message: string) => void }) {
  const book = useBook()
  const navigate = useNavigate()
  const [confirming, setConfirming] = useState(false)

  return (
    <li className="grid gap-3 rounded-2xl border px-4 py-3 sm:grid-cols-[1fr_auto] sm:items-center">
      <div className="min-w-0">
        <p className="text-sm text-muted-foreground">{formatDay(slot.start)}</p>
        <SessionTime start={slot.start} minutes={slot.duration_minutes} online={slot.online} />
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
