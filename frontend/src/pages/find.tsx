import { ArrowDown, CircleAlert } from "lucide-react"
import { useEffect, useId, useMemo, useRef, useState } from "react"
import { Link, useNavigate, useSearchParams } from "react-router"

import { AppShell, EmptyState, PersonSummary, SessionTime } from "@/components/app-shell"
import { Avatar } from "@/components/avatar"
import { TagInput } from "@/components/combobox"
import { Loading } from "@/components/loading"
import { Choices, Field } from "@/components/form"
import { PartnerName } from "@/components/person-card"
import { toast } from "@/components/toast"
import { Button } from "@/components/ui/button"
import { errorMessage, type Format, type Gpa, type Track, useMe } from "@/lib/auth"
import { firmKey, firmOptions, useFirms, useProgrammes } from "@/lib/firms"
import { COMMON_LANGUAGES, languageName } from "@/lib/languages"
import {
  type Criteria,
  FORMATS,
  type FreeSlot,
  type Match,
  type PersonCard,
  TRACKS,
  useBook,
  useSearch,
} from "@/lib/slots"
import { byDay, formatDay, formatMoment, formatShortDate, formatTimeRange } from "@/lib/time"
import { PracticeHint } from "@/components/work-on"

const GPAS: { value: Gpa | ""; label: string }[] = [
  { value: "", label: "No filter" },
  { value: "5.5+", label: "5.5 and above" },
  { value: "5.0-5.49", label: "5.0 and above" },
]
const TIERS = [
  { value: "", label: "No filter" },
  { value: "1", label: "Tier 1" },
  { value: "2", label: "Tier 2" },
  { value: "3", label: "Tier 3" },
]
const OPTIONAL = ["programmes", "semester", "gpa", "tier", "firm"] as const
const SHOWN_SLOTS = 3
const SHOWN_TIMES = 20

// #101: the same results by person or as one list by time
type View = "person" | "time"
const VIEWS: { value: View; label: string }[] = [
  { value: "person", label: "By person" },
  { value: "time", label: "By time" },
]
type Time = { start: string; slot: FreeSlot; person: PersonCard }

const count = (n: number, one: string, many: string) => (n === 1 ? `1 ${one}` : `${n} ${many}`)
const LANGUAGE_CODE = /^[a-z]{2}$/

type Changes = Partial<Record<keyof Criteria, string | string[] | undefined>>

const isActive = (criteria: Criteria, key: (typeof OPTIONAL)[number]) =>
  key === "programmes" ? criteria.programmes.length > 0 : criteria[key] !== undefined

/** A whole number in [min, max] from the URL, otherwise undefined (no filter). */
function whole(text: string | null, min: number, max: number) {
  const n = Number(text)
  return text && Number.isInteger(n) && n >= min && n <= max ? n : undefined
}

/**
 * FR-5, FR-6, FR-7: search for partners, then book one of their free slots. The filters live in
 * the URL, so the back button and a shared link keep them; values that are not valid (an old or
 * edited link) are ignored instead of breaking the search (review of PR #8). Track and languages
 * start with the student's own choices from the profile. The format belongs to the slots
 * (Session 2) and stays a required filter; it starts with case study.
 */
export function FindPage() {
  const me = useMe()
  const profile = me.data?.profile
  const programmes = useProgrammes()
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
    const languages = [...new Set(params.getAll("languages").filter((l) => LANGUAGE_CODE.test(l)))]
    const known = programmes.data?.map((p) => p.label)
    const gpa = params.get("gpa") as Gpa | null
    const firm = params.get("firm")?.trim().slice(0, 80)
    return {
      track: pick<Track>("track", TRACKS.map((t) => t.value), profile.tracks[0]),
      format: pick<Format>("format", FORMATS.map((f) => f.value), "case_study"),
      languages: languages.length ? languages : profile.languages,
      // Until the list is loaded, keep them; the server refuses unknown ones anyway.
      programmes: [...new Set(params.getAll("programmes"))].filter((p) => !known || known.includes(p)),
      semester: whole(params.get("semester"), 1, 20),
      gpa: gpa && GPAS.some((g) => g.value === gpa) ? gpa : undefined,
      tier: whole(params.get("tier"), 1, 3) as Criteria["tier"],
      firm: firm || undefined,
    }
  }, [params, profile, programmes.data])

  function update(changes: Changes) {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(changes)) {
      next.delete(key)
      for (const item of [value ?? []].flat()) if (item) next.append(key, item)
    }
    setParams(next, { replace: true })
  }

  // #101: by person or by time. In the URL, so a reload and the back button keep it; by person stays the
  // default, as before (decision CS 1, 11.12.2026).
  const view: View = params.get("view") === "time" ? "time" : "person"
  function setView(next: View) {
    const nextParams = new URLSearchParams(params)
    if (next === "time") nextParams.set("view", "time")
    else nextParams.delete("view")
    setParams(nextParams, { replace: true })
  }

  const search = useSearch(criteria)
  const found = search.data?.matches
  // every free slot of the students found, the earliest first; the server sorts the students by their first
  const times = useMemo(
    (): Time[] | undefined =>
      found
        ?.flatMap((match) => match.slots.map((slot) => ({ start: slot.start, slot, person: match.person })))
        .sort((a, b) => Date.parse(a.start) - Date.parse(b.start) || a.slot.id - b.slot.id),
    [found],
  )
  // A cut search still has every slot before the first one of the last student shown: the server ranks the
  // students by their earliest slot and sends each one's slots earliest first (domain/matching.py). Later,
  // slots of students further down may be missing (review of #103 by CS 2).
  const completeBefore = search.data?.truncated ? found?.at(-1)?.slots[0]?.start : undefined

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
      {me.isPending && <Loading label="Loading…" />}
      {criteria && <PracticeHint format={criteria.format} track={criteria.track} onChange={(kind) => update(kind)} />}
      {criteria && profile && (
        <div className="grid gap-12 lg:grid-cols-[minmax(0,22rem)_minmax(0,1fr)] lg:gap-16">
          <div className="grid content-start gap-6">
            <Filters criteria={criteria} ownLanguages={profile.languages} update={update} />
            {found && found.length > 0 && (
              // On phones the results come after all filters; this jumps there.
              <Button asChild variant="outline" className="justify-self-start lg:hidden">
                <a href="#search-results">
                  <ArrowDown aria-hidden />
                  {/* it only scrolls to the results below (UI review of CS 2) */}
                  {view === "time" && times ? `See ${count(times.length, "slot", "slots")}` : `See ${count(found.length, "result", "results")}`}
                </a>
              </Button>
            )}
          </div>
          <section id="search-results" aria-labelledby="results" className="grid scroll-mt-6 content-start gap-4">
            <h2 id="results" className="sr-only">
              Results
            </h2>
            {search.isPending && <p className="text-muted-foreground">Searching…</p>}
            {search.isError && (
              <div className="grid justify-items-start gap-3">
                <p className="text-destructive">{errorMessage(search.error)}</p>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setParams(new URLSearchParams(view === "time" ? { view } : {}), { replace: true })}
                >
                  Reset all filters
                </Button>
              </div>
            )}
            {found && times && (
              <>
                <Choices
                  legend="Show"
                  options={VIEWS}
                  value={[view]}
                  multiple={false}
                  onChange={([next]) => setView(next)}
                />
                <p aria-live="polite" className="text-sm text-muted-foreground">
                  {view === "time" && completeBefore
                    ? `All free slots before ${formatMoment(completeBefore)}. Some later ones may be missing; narrow the filters to see them all.`
                    : search.data?.truncated
                      ? `Showing the first ${found.length} students. Narrow the filters to see others.`
                      : view === "time" && found.length > 0
                      ? `${count(times.length, "free slot", "free slots")} from ${count(found.length, "student", "students")}`
                      : `${count(found.length, "student", "students")} with free slots`}
                  {search.isPlaceholderData && ", updating…"}
                </p>
                {found.length === 0 ? (
                  <EmptyState title="Nobody fits right now">
                    {OPTIONAL.some((key) => isActive(criteria, key))
                      ? "Try fewer filters, or another track, format or language. "
                      : "Try another track, format or language. "}
                    New slots show up here as soon as someone publishes them.
                    <span className="mt-4 block">
                      <Button asChild size="sm" variant="outline">
                        <Link to="/slots">Publish your own slots</Link>
                      </Button>
                    </span>
                  </EmptyState>
                ) : view === "time" ? (
                  // a new search starts again with the first 20 (review of #101)
                  <TimeList
                    key={JSON.stringify(criteria)}
                    times={times}
                    faded={search.isPlaceholderData}
                    onFailed={setNotice}
                  />
                ) : (
                  <ul className={`divide-y border-y transition-opacity ${search.isPlaceholderData ? "opacity-60" : ""}`}>
                    {found.map((match) => (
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
  update: (changes: Changes) => void
}) {
  const programmes = useProgrammes()
  const firms = useFirms()
  const activeOptional = OPTIONAL.filter((key) => isActive(criteria, key)).length
  // Open when a filter is set, but not on phones, where it would push the results far down.
  const [more, setMore] = useState(() => activeOptional > 0 && window.matchMedia("(min-width: 64rem)").matches)
  const [cleared, setCleared] = useState(0) // new key for the semester field: drops half-typed text

  const languages = [...new Set([...ownLanguages, ...COMMON_LANGUAGES, ...criteria.languages])].map((code) => ({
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
        hint="Each slot is for one format; you see only slots of this one."
        multiple={false}
        options={FORMATS}
        value={[criteria.format]}
        onChange={([format]) => update({ format })}
      />
      <Choices
        legend="Languages"
        hint="Shows students who speak at least one of them."
        options={languages}
        value={criteria.languages}
        // At least one language stays selected: a session needs a common language.
        onChange={(chosen) => chosen.length > 0 && update({ languages: chosen })}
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
            <TagInput
              label="Programmes"
              hint="Shows students in any of them. Separate with a comma or Enter."
              placeholder="Any programme, e.g. MBF"
              options={programmeOptions}
              allowFree={false}
              value={criteria.programmes}
              onChange={(chosen) => update({ programmes: chosen })}
            />
            <SemesterField key={cleared} value={criteria.semester} onChange={(semester) => update({ semester })} />
            <Choices
              legend="GPA"
              hint={
                criteria.gpa
                  ? "Students who did not give their GPA are not shown."
                  : "With no filter, everyone is shown, also students without a GPA."
              }
              multiple={false}
              options={GPAS}
              value={[criteria.gpa ?? ""]}
              onChange={([gpa]) => update({ gpa })}
            />
            <Choices
              legend="Internship in"
              hint={
                criteria.tier
                  ? "Shows students with at least one internship in this tier."
                  : "With no filter, everyone is shown, also students without an internship."
              }
              multiple={false}
              options={TIERS}
              value={[criteria.tier ? String(criteria.tier) : ""]}
              onChange={([tier]) => update({ tier })}
            />
            <TagInput
              label="Preparing for"
              hint="One firm, from the list or any other name."
              placeholder="Any firm, e.g. McKinsey"
              options={firmOptions(firms.data)}
              matchKey={firmKey}
              max={1}
              value={criteria.firm ? [criteria.firm] : []}
              onChange={([firm]) => update({ firm })}
            />
            {activeOptional > 0 && (
              <Button
                variant="outline"
                size="sm"
                className="justify-self-start"
                onClick={() => {
                  update(Object.fromEntries(OPTIONAL.map((key) => [key, undefined])))
                  setCleared(cleared + 1)
                }}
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

/** A number field; only whole numbers from 1 to 20 become a filter, empty means no filter. */
function SemesterField({ value, onChange }: { value?: number; onChange: (value: string | undefined) => void }) {
  const [text, setText] = useState(value ? String(value) : "")
  // Follow changes from outside ("Clear these filters", back button), keep half-typed text.
  const [shown, setShown] = useState(value)
  if (shown !== value) {
    setShown(value)
    if (whole(text, 1, 20) !== value) setText(value ? String(value) : "")
  }
  const valid = whole(text, 1, 20)
  return (
    <Field
      label="From semester"
      hint="Shows students in this semester or higher."
      type="number"
      inputMode="numeric"
      min={1}
      max={20}
      placeholder="Any"
      className="[&_input]:max-w-40"
      value={text}
      error={text && !valid ? "Enter a semester from 1 to 20." : undefined}
      onChange={(e) => {
        setText(e.target.value)
        const n = whole(e.target.value, 1, 20)
        if (!e.target.value || n) onChange(n ? String(n) : undefined)
      }}
    />
  )
}

/**
 * After "Show more" the focus goes to the first row that came in: the button goes away with the last ones,
 * and the focus would fall back to the top of the page (keyboard; by person since PR #8, found with #101).
 * The effect runs after every render, so the click is used up by the next one even if no row came in; the
 * row is focusable only until the focus leaves it (review of #101).
 */
function useFocusFirstNew<T extends HTMLElement>() {
  const list = useRef<T>(null)
  const firstNew = useRef<number | null>(null)
  useEffect(() => {
    const index = firstNew.current
    if (index === null) return
    firstNew.current = null
    const row = list.current?.querySelectorAll<HTMLElement>("[data-slot-row]")[index]
    if (!row) return
    row.tabIndex = -1
    row.addEventListener("blur", () => row.removeAttribute("tabindex"), { once: true })
    row.focus()
  })
  return { list, showFrom: (index: number) => (firstNew.current = index) }
}

function MatchItem({ match, onFailed }: { match: Match; onFailed: (message: string) => void }) {
  const [all, setAll] = useState(false)
  const shown = all ? match.slots : match.slots.slice(0, SHOWN_SLOTS)
  const hidden = match.slots.length - shown.length
  const { list, showFrom } = useFocusFirstNew<HTMLUListElement>()

  return (
    <li className="grid gap-4 py-6">
      {/* the avatar in the tone this person has everywhere (design review of CS 2) */}
      <div className="flex items-start gap-3">
        <Avatar name={match.person.name} size="lg" />
        <div className="min-w-0 flex-1">
          <PersonSummary person={match.person} />
        </div>
      </div>
      <ul ref={list} className="grid gap-2" aria-label={`Free slots of ${match.person.name}`}>
        {shown.map((slot) => (
          <SlotRow key={slot.id} slot={slot} onFailed={onFailed} />
        ))}
      </ul>
      {hidden > 0 && (
        <button
          type="button"
          className="justify-self-start text-sm underline underline-offset-4"
          onClick={() => {
            showFrom(shown.length)
            setAll(true)
          }}
        >
          {hidden === 1 ? "Show 1 more time" : `Show ${hidden} more times`}
        </button>
      )}
    </li>
  )
}

/**
 * #101, by time: every free slot by day, the earliest first, each with the person whose slot it is (the name
 * opens their card, as by person). The first 20, then 20 more at a time.
 */
function TimeList({ times, faded, onFailed }: { times: Time[]; faded: boolean; onFailed: (message: string) => void }) {
  const [shown, setShown] = useState(SHOWN_TIMES)
  const hidden = times.length - Math.min(shown, times.length)
  const { list, showFrom } = useFocusFirstNew<HTMLDivElement>()
  return (
    <div ref={list} className={`grid gap-8 transition-opacity ${faded ? "opacity-60" : ""}`}>
      {byDay(times.slice(0, shown)).map((day) => (
        // a heading per day, not a landmark per day (review of #101)
        <div key={day.day} className="grid gap-3">
          <h3 className="font-medium">{day.day}</h3>
          <ul className="grid gap-2">
            {day.items.map(({ slot, person }) => (
              <SlotRow key={slot.id} slot={slot} person={person} onFailed={onFailed} />
            ))}
          </ul>
        </div>
      ))}
      {hidden > 0 && (
        <button
          type="button"
          className="justify-self-start text-sm underline underline-offset-4"
          onClick={() => {
            showFrom(shown)
            setShown(shown + SHOWN_TIMES)
          }}
        >
          Show {count(Math.min(hidden, SHOWN_TIMES), "more time", "more times")}
        </button>
      )}
    </div>
  )
}

function SlotRow({
  slot,
  person,
  onFailed,
}: {
  slot: FreeSlot
  person?: PersonCard // by time (#101): whose slot it is, the day stands above
  onFailed: (message: string) => void
}) {
  const book = useBook()
  const navigate = useNavigate()
  // "confirm": the usual second click. With my own open slot in the way (wish CS 2, 10.12.2026) two
  // more: "replace" says what happens, "delete" asks once more, since it deletes my slot.
  const [step, setStep] = useState<"idle" | "confirm" | "replace" | "delete">("idle")
  // The last button takes the place of "Replace my slot": a double click must not answer both, so it
  // is disabled for a moment, visibly (review of #83 by CS 1).
  const [arming, setArming] = useState(false)
  useEffect(() => {
    if (!arming) return
    const timer = setTimeout(() => setArming(false), 600)
    return () => clearTimeout(timer)
  }, [arming])
  const paused = step === "delete" && arming
  const explained = useId() // the buttons point to what they would do (screen readers; review of #83)
  const clash = slot.own_clash
  const replaceId = clash?.replace_slot_id ?? undefined
  const clashTime = clash && formatTimeRange(clash.start, (Date.parse(clash.end) - Date.parse(clash.start)) / 60_000)
  // My slot reaches beyond this one: all of it is deleted, not only the overlap (review of #83 by CS 1)
  const slotEnd = Date.parse(slot.start) + slot.duration_minutes * 60_000
  const longer = clash !== null && (Date.parse(clash.start) < Date.parse(slot.start) || Date.parse(clash.end) > slotEnd)

  const submit = () =>
    book.mutate(
      { slotId: slot.id, replaceSlotId: step === "delete" ? replaceId : undefined },
      {
        onSuccess: (session) => {
          toast(`Booked with ${session.partner.name.split(" ")[0]}, ${formatShortDate(session.start)}`)
          navigate("/overview")
        },
        onError: (error) => {
          onFailed(errorMessage(error))
          setStep("idle")
          window.scrollTo({ top: 0, behavior: "smooth" })
        },
      },
    )

  return (
    <li data-slot-row className="grid gap-3 rounded-2xl border px-4 py-3 sm:grid-cols-[1fr_auto] sm:items-center">
      <div className="min-w-0">
        {!person && <p className="text-sm text-muted-foreground">{formatDay(slot.start)}</p>}
        <SessionTime
          start={slot.start}
          minutes={slot.duration_minutes}
          format={slot.format}
          online={slot.online}
          track={slot.track}
          languages={slot.languages}
        />
        {person && (
          <div className="mt-2 flex min-w-0 items-center gap-2 text-sm text-muted-foreground">
            <Avatar name={person.name} />
            {/* wraps instead of truncating: overflow would cut off the name's focus ring (review of #101) */}
            <p className="min-w-0">
              <PartnerName person={person} />, {person.programme}
            </p>
          </div>
        )}
        {/* Idea of CS 2 (review of PR #14), quiet like the note on "Publish slots" (FR-34). */}
        {slot.calendar_busy && (
          <p className="mt-1 flex items-center gap-1.5 text-sm text-muted-foreground">
            <CircleAlert aria-hidden className="size-3.5 shrink-0" />
            Note: your calendar shows you busy then.
          </p>
        )}
        {clash && (
          <p className="mt-1 flex items-start gap-1.5 text-sm text-muted-foreground">
            <CircleAlert aria-hidden className="mt-0.5 size-3.5 shrink-0" />
            <span>
              {clash.booking_id !== null ? (
                <>
                  You have a session then, {clashTime}.{" "}
                  <Link to={`/sessions/${clash.booking_id}`} className="text-foreground underline underline-offset-4">
                    Open it
                  </Link>
                </>
              ) : replaceId !== undefined ? (
                <>
                  You have an open slot then, {clashTime}.{" "}
                  <Link to="/slots" className="text-foreground underline underline-offset-4">
                    Your slots
                  </Link>
                </>
              ) : (
                <>
                  Your own slots take this time.{" "}
                  <Link to="/slots" className="text-foreground underline underline-offset-4">
                    Your slots
                  </Link>
                </>
              )}
            </span>
          </p>
        )}
        {/* read out when it appears: the focus stays on the button, whose label changes */}
        <div id={explained} aria-live="polite">
          {step === "replace" && (
            <p className="mt-2 text-sm">
              To book this time, your open slot {clashTime} is deleted. Nobody has booked it yet.
              {longer && " All of it is deleted, including the part outside this time; you can publish that again under Your slots."}
            </p>
          )}
          {step === "delete" && (
            <p className="mt-2 text-sm font-medium">
              Delete your slot {clashTime} on {formatDay(clash!.start)} and book this one?
            </p>
          )}
        </div>
      </div>
      {step === "idle" ? (
        <Button
          variant="outline"
          className="sm:justify-self-end"
          disabled={clash !== null && replaceId === undefined}
          onClick={() => setStep(replaceId !== undefined ? "replace" : "confirm")}
        >
          Book
        </Button>
      ) : (
        <div className="flex gap-2 sm:justify-end">
          <Button variant="ghost" onClick={() => setStep("idle")} disabled={book.isPending}>
            Back
          </Button>
          {step === "replace" ? (
            <Button
              aria-describedby={explained}
              onClick={() => {
                setArming(true)
                setStep("delete")
              }}
            >
              Replace my slot
            </Button>
          ) : (
            <Button
              variant={step === "delete" ? "destructive" : "default"}
              // aria-disabled, not disabled: a focused button that becomes disabled loses the focus to
              // the page, and Enter on "Replace my slot" lands here (re-review of #83 by CS 1)
              aria-disabled={paused}
              className="aria-disabled:cursor-not-allowed aria-disabled:opacity-50"
              disabled={book.isPending}
              aria-describedby={step === "delete" ? explained : undefined}
              onClick={() => {
                if (!paused) submit()
              }}
            >
              {book.isPending ? "Booking…" : step === "delete" ? "Delete my slot and book" : "Confirm booking"}
            </Button>
          )}
        </div>
      )}
    </li>
  )
}
