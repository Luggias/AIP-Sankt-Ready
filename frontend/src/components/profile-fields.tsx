import { type KeyboardEvent, useMemo, useState } from "react"

import { SearchSelect, TagInput } from "@/components/combobox"
import { Choices, Field } from "@/components/form"
import type { Gpa, Level, ProfileDraft } from "@/lib/auth"
import { countTiers, firmKey, firmOptions, formatTiers, programmeOptions, useFirms, useProgrammes } from "@/lib/firms"
import { COMMON_LANGUAGE_OPTIONS, COMMON_LANGUAGES, OTHER_LANGUAGE_OPTIONS } from "@/lib/languages"
import { linkedinCompletion } from "@/lib/linkedin"
import { GPAS, LEVELS } from "@/lib/profile"
import { TRACKS } from "@/lib/slots"

/*
 * The fields of FR-3, FR-3a and FR-3b, shared by the onboarding (one group per step) and the
 * profile page (all groups at once), so both look and check the same.
 */

const TIER_HINTS = [
  "Tier 1: top strategy consultancies, bulge-bracket and elite-boutique banks, leading PE funds and law firms.",
  "Tier 2: other established firms, e.g. Big Four, mid-market banks and funds.",
  "Tier 3: every other internship, e.g. corporates and start-ups, and firms we do not know.",
]

interface FieldsProps {
  profile: ProfileDraft
  update: (patch: Partial<ProfileDraft>) => void
  err: (key: string) => string | undefined
}

/** Name, programme, level, semester and languages. */
export function AboutFields({ profile, update, err }: FieldsProps) {
  const programmes = useProgrammes()
  const options = useMemo(() => programmeOptions(programmes.data), [programmes.data])
  const levelOf = (label: string) => programmes.data?.find((p) => p.label === label)?.level
  return (
    <>
      <Field
        label="Full name"
        autoComplete="name"
        placeholder="First and last name"
        value={profile.name}
        error={err("name")}
        onChange={(e) => update({ name: e.target.value })}
      />
      <SearchSelect
        label="Programme"
        hint="Search by name or abbreviation, e.g. MBF or Computer Science, and pick it. Not in the list? Type it in English."
        placeholder="Start typing your programme"
        options={options}
        allowFree
        value={profile.programme}
        error={err("programme")}
        // The level of a suggestion goes with it; one the student chose stays while they retype.
        onChange={(programme) =>
          update({ programme, level: levelOf(programme) ?? (levelOf(profile.programme) ? null : profile.level) })
        }
      />
      {/* #120: a programme of the list has its level, so the question is only for a typed one; and
          while the level is missing, e.g. typed before the list was loaded */}
      {profile.programme && !(levelOf(profile.programme) && profile.level) && (
        <Choices
          legend="Level"
          multiple={false}
          options={LEVELS}
          value={profile.level ? [profile.level] : []}
          error={err("level")}
          onChange={([level]) => update({ level: level as Level })}
        />
      )}
      <Field
        label="Current semester"
        hint="Goes up by one each February and August. Change it after a break or when you start a new programme."
        type="number"
        inputMode="numeric"
        min={1}
        max={20}
        className="max-w-40"
        value={profile.semester ?? ""}
        error={err("semester")}
        onChange={(e) => update({ semester: e.target.value === "" ? null : Number(e.target.value) })}
      />
      <div className="grid gap-4">
        <Choices
          legend="Languages you can interview in"
          options={COMMON_LANGUAGE_OPTIONS}
          value={profile.languages.filter((l) => COMMON_LANGUAGES.includes(l))}
          error={err("languages")}
          onChange={(common) =>
            update({ languages: [...common, ...profile.languages.filter((l) => !COMMON_LANGUAGES.includes(l))] })
          }
        />
        <TagInput
          label={<span className="font-normal text-muted-foreground">Other languages</span>}
          placeholder="Search, e.g. Portuguese"
          options={OTHER_LANGUAGE_OPTIONS}
          allowFree={false}
          value={profile.languages.filter((l) => !COMMON_LANGUAGES.includes(l))}
          onChange={(other) =>
            update({ languages: [...profile.languages.filter((l) => COMMON_LANGUAGES.includes(l)), ...other] })
          }
        />
      </div>
    </>
  )
}

/** Tracks and the firms one prepares for. */
export function GoalFields({ profile, update, err }: FieldsProps) {
  const firms = useFirms()
  return (
    <>
      <Choices
        legend="Tracks"
        hint="Which kind of job are you interviewing for?"
        options={TRACKS}
        value={profile.tracks}
        error={err("tracks")}
        onChange={(tracks) => update({ tracks })}
      />
      {/* #51: shown to others as "Other (Marketing)"; dropping "Other" drops the text on the server */}
      {profile.tracks.includes("other") && (
        <Field
          label="Which other track?"
          placeholder="e.g. Marketing"
          className="max-w-sm"
          value={profile.other_track ?? ""}
          error={err("other_track")}
          onChange={(e) => update({ other_track: e.target.value || null })}
        />
      )}
      <TagInput
        label={
          <>
            Firms you are preparing for <span className="font-normal text-muted-foreground">(optional)</span>
          </>
        }
        hint="Search known firms or type any other name. Separate firms with a comma or Enter."
        placeholder="e.g. McKinsey, UBS"
        options={firmOptions(firms.data)}
        matchKey={firmKey}
        value={profile.target_firms}
        onChange={(target_firms) => update({ target_firms })}
      />
    </>
  )
}

// #51: GPA, internships and LinkedIn appear on the card others see in "Book a slot", and since the UI
// review of CS 2 also your partners, from your name in their sessions.
const ON_THE_CARD = "Others see this on your card when they look for a partner, and your partners before your sessions."

/** GPA, internships and LinkedIn; the tiers are shown as the server will count them (FR-3b). */
/** ``locked``: the profile page before "Edit" (UI review of CS 2): LinkedIn is a link, not a field. */
export function BackgroundFields({ profile, update, err, locked = false }: FieldsProps & { locked?: boolean }) {
  const firms = useFirms()
  const tiers = countTiers(profile.internship_firms, firms.data)
  return (
    <>
      <Choices
        legend="GPA on the Swiss scale"
        hint={ON_THE_CARD}
        multiple={false}
        options={GPAS}
        value={[profile.gpa ?? "none"]}
        onChange={([gpa]) => update({ gpa: gpa === "none" ? null : (gpa as Gpa) })}
      />
      <TagInput
        label="Where did you do internships?"
        hint="One entry per firm. We work out the tiers from this list. Others see how many per tier, not the firms."
        placeholder="e.g. BCG, Migros"
        options={firmOptions(firms.data, true)}
        matchKey={firmKey}
        max={20}
        value={profile.internship_firms}
        onChange={(internship_firms) => update({ internship_firms })}
        footer={
          <div className="mt-1 rounded-2xl bg-card px-5 py-4 text-sm">
            <p className="font-medium">{formatTiers(tiers) ? `Counted as ${formatTiers(tiers)}` : "No internships yet"}</p>
            <ul className="mt-2 grid gap-1 text-muted-foreground">
              {TIER_HINTS.map((hint) => (
                <li key={hint}>{hint}</li>
              ))}
            </ul>
          </div>
        }
      />
      {locked ? (
        <div className="grid gap-1.5">
          <p className="text-sm font-medium">LinkedIn</p>
          {/* as on the card: only a link the server checked (app/services/linkedin.py) becomes a link */}
          {profile.linkedin_url?.startsWith("https://www.linkedin.com/in/") ? (
            <a
              href={profile.linkedin_url}
              target="_blank"
              rel="noopener noreferrer"
              className="justify-self-start text-sm break-all underline underline-offset-4"
            >
              {profile.linkedin_url}
            </a>
          ) : (
            <p className="text-sm text-muted-foreground">{profile.linkedin_url || "No link yet."}</p>
          )}
        </div>
      ) : (
      <LinkedInField
        value={profile.linkedin_url ?? ""}
        error={err("linkedin_url")}
        onChange={(value) => update({ linkedin_url: value || null })}
      />
      )}
    </>
  )
}

/**
 * The LinkedIn link; Tab completes it like a shell (decision of Lukas, 10.12.2026): "lin" becomes
 * "linkedin.com/in/", a bare name "lukas-kapferer" gets "https://www.linkedin.com/in/" in front. The
 * rest of a beginning shows in grey while the field has the focus. Only with the cursor at the end
 * and nothing selected; when there is nothing to complete (also an empty field), Tab moves on as
 * usual, so tabbing through the form never stops here. type="text", not "url": a url input has no
 * cursor position (selectionStart is null), and the form checks nothing itself (noValidate).
 */
function LinkedInField({
  value,
  error,
  onChange,
}: {
  value: string
  error?: string
  onChange: (value: string) => void
}) {
  const [focused, setFocused] = useState(false)
  // the grey rest only where Tab adds it: with the cursor at the end and nothing selected
  const [atEnd, setAtEnd] = useState(true)
  const completion = linkedinCompletion(value)

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key !== "Tab" || event.shiftKey || event.altKey || event.ctrlKey || event.metaKey) return
    if (!completion || !caretAtEnd(event.currentTarget) || event.nativeEvent.isComposing) return
    event.preventDefault()
    onChange(completion.before + value + completion.after)
  }

  return (
    <Field
      label="LinkedIn (optional)"
      type="text"
      inputMode="url"
      autoComplete="url"
      autoCapitalize="none"
      autoCorrect="off"
      spellCheck={false}
      placeholder="https://www.linkedin.com/in/your-name"
      hint={
        <>
          {ON_THE_CARD}
          {/* the grey rest is hidden from screen readers, so say there what Tab does (review of PR #90 by CS 1) */}
          <span className="sr-only"> Tab completes the start of a LinkedIn link, or puts it in front of a name.</span>
        </>
      }
      value={value}
      error={error}
      ghost={focused && atEnd ? completion?.after || undefined : undefined}
      onSelect={(e) => setAtEnd(caretAtEnd(e.currentTarget))}
      onFocus={() => setFocused(true)}
      onBlur={() => setFocused(false)}
      onKeyDown={onKeyDown}
      onChange={(e) => onChange(e.target.value)}
    />
  )
}

function caretAtEnd(input: HTMLInputElement): boolean {
  return input.selectionStart === input.value.length && input.selectionEnd === input.value.length
}
