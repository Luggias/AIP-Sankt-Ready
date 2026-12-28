import { useMutation, useQueryClient } from "@tanstack/react-query"

import { api } from "@/lib/api"
import { type Gpa, type Level, ME, type Me, type ProfileDraft } from "@/lib/auth"

/* Rules and choices of the profile (FR-3), shared by the onboarding and the profile page. */

export const GPAS: { value: Gpa | "none"; label: string }[] = [
  { value: "5.5+", label: "5.5 and above" },
  { value: "5.0-5.49", label: "5.0 to 5.49" },
  { value: "<5.0", label: "Below 5.0" },
  { value: "none", label: "Prefer not to say" },
]

// #120
export const LEVELS: { value: Level; label: string }[] = [
  { value: "bachelor", label: "Bachelor" },
  { value: "master", label: "Master" },
  { value: "phd", label: "PhD" },
  { value: "other", label: "Other" },
]

/** #120: "Data Science (Master)" for a typed programme; those of the list name their level. */
export function programmeLabel(p: { programme: string; level?: Level | null }): string {
  const level = LEVELS.find((l) => l.value === p.level && l.value !== "other")?.label
  if (!level || p.programme === "Assessment Year" || p.programme.toLowerCase().includes(level.toLowerCase())) {
    return p.programme
  }
  return `${p.programme} (${level})`
}

export type ProfileErrors = Record<string, string>

// The rule of app/services/names.py (#32, review of PR #35 by CS 2): letters of any script with
// their accents, spaces and ' ’ - ‐; "." only at the end of a word, "·" only in "l·l", the
// non-joiner of Persian only between letters; nothing NFKC changes, nothing invisible, no letter
// that looks like a punctuation mark, at most two accents in a row.
const NAME_SIGNS = new Set([" ", "'", "’", "-", "\u2010"])
const LOOKALIKES = /[\u01C0-\u01C3\u02D0\u02D1\u0640\u07FA\u141E-\u1429\u2E2F\u3031-\u3035\uA4F8-\uA4FD\uA60C]/u
const NOT_A_NAME = "Use only letters, spaces and ' - in your name; a dot only at the end of a word (J. Doe)."

export function isAName(typed: string): boolean {
  const name = typed.trim().split(/\s+/).join(" ").normalize("NFC")
  // three accents in a row, counted on the letters taken apart (NFD), as they show
  if (name.normalize("NFKC") !== name || LOOKALIKES.test(name) || /\p{M}{3}/u.test(name.normalize("NFD"))) return false
  const chars = [...name]
  for (let i = 0; i < chars.length; i++) {
    const [c, before, after] = [chars[i], chars[i - 1] ?? "", chars[i + 1] ?? ""]
    if (c !== "\u200c" && /\p{Default_Ignorable_Code_Point}/u.test(c)) return false
    if (/[\p{L}\p{M}]/u.test(c) || NAME_SIGNS.has(c)) continue
    if (c === "." && ["", " ", "-", "\u2010"].includes(after)) continue
    if (c === "\u00b7" && before.toLowerCase() === "l" && after.toLowerCase() === "l") continue
    if (c === "\u200c" && /\p{L}/u.test(before) && /\p{L}/u.test(after)) continue
    return false
  }
  return true
}

/** The same rules as the server (app/schemas.py ProfileIn), so mistakes show before saving. */
export function validateAbout(p: ProfileDraft): ProfileErrors {
  const e: ProfileErrors = {}
  if (p.name.trim().split(/\s+/).length < 2) e.name = "Enter your full name: first and last name."
  else if (!isAName(p.name)) e.name = NOT_A_NAME
  // as the server counts: spaces collapsed, NFC, code points
  const programme = p.programme.trim().split(/\s+/).join(" ").normalize("NFC")
  if (!programme) e.programme = "Choose your programme or type it."
  else if ([...programme].length > PROGRAMME_MAX) e.programme = `At most ${PROGRAMME_MAX} characters.`
  else if (!isAProgramme(programme)) e.programme = NOT_A_PROGRAMME
  if (!p.level) e.level = "Choose your level."
  if (p.semester === null || !Number.isInteger(p.semester) || p.semester < 1 || p.semester > 20) {
    e.semester = "Enter a semester from 1 to 20."
  }
  if (!p.languages.length) e.languages = "Choose at least one language."
  return e
}

// #51, the rule of app/services/names.py is_a_track_name: a name, with digits, "&" and "/".
export const OTHER_TRACK_MAX = 40
const NOT_A_TRACK_NAME =
  "Use letters, spaces and ' - & / for the track, at most 4 digits; a dot only at the end of a word."

export function isATrackName(typed: string): boolean {
  const text = typed.trim().split(/\s+/).join(" ").normalize("NFC")
  // no phone number or code on the card: at most 4 digits in the whole text, at least one letter
  if ((text.match(/[0-9]/g)?.length ?? 0) > 4 || !/\p{L}/u.test(text)) return false
  return text.normalize("NFKC") === text && isAName(text.replace(/[0-9&/]/g, "a"))
}

// #120, the rule of app/services/names.py is_a_programme: a track name, with "," and brackets.
const PROGRAMME_MAX = 120
const NOT_A_PROGRAMME =
  "Use letters, spaces and ' - & / , ( ) for the programme, at most 4 digits, and no dots within a word (BSc, not B.Sc.)."

export function isAProgramme(typed: string): boolean {
  const text = typed.normalize("NFC")
  return text.normalize("NFKC") === text && isATrackName(text.replace(/[(),]/g, ""))
}

export function validateGoals(p: ProfileDraft): ProfileErrors {
  const e: ProfileErrors = {}
  if (!p.tracks.length) e.tracks = "Choose at least one track."
  if (p.tracks.includes("other")) {
    // as the server counts: spaces collapsed, NFC, code points (not UTF-16 units)
    const text = (p.other_track ?? "").trim().split(/\s+/).join(" ").normalize("NFC")
    if (!text) e.other_track = "Say which other track, e.g. Marketing."
    else if ([...text].length > OTHER_TRACK_MAX) e.other_track = `At most ${OTHER_TRACK_MAX} characters.`
    else if (!isATrackName(text)) e.other_track = NOT_A_TRACK_NAME
  }
  return e
}

// #51: a link to a LinkedIn profile, as app/services/linkedin.py accepts it; the server stores it
// as https://www.linkedin.com/in/<name> and has the last word.
const LINKEDIN = /^(?:https?:\/\/)?(?:[a-z]{2,3}\.)?linkedin\.com\/in\/(?:[A-Za-z0-9_-]|%[0-9A-Fa-f]{2}){3,100}\/?(?:[?#]\S*)?$/i

const LINKEDIN_MAX = 400 // MAX_LENGTH of app/services/linkedin.py, of what is typed

export function validateBackground(p: ProfileDraft): ProfileErrors {
  const typed = (p.linkedin_url ?? "").trim()
  // letters beyond ASCII ("jürg-müller") as the server stores them: UTF-8, %XX
  // refused like the server does: any space (also beyond ASCII) and a lone half of a UTF-16 pair,
  // which has no UTF-8 (encodeURIComponent would throw)
  const unusable = /[\s\uD800-\uDFFF]/u.test(typed)
  const link = unusable ? "" : typed.replace(/\P{ASCII}/gu, (c) => encodeURIComponent(c))
  return typed && (unusable || [...typed].length > LINKEDIN_MAX || !LINKEDIN.test(link))
    ? { linkedin_url: "Paste the link to your LinkedIn profile, e.g. https://www.linkedin.com/in/your-name." }
    : {}
}


/** Package P (CS 2): save the whole profile; the answer is the new `Me`, so every page sees it. */
export function useSaveProfile() {
  const client = useQueryClient()
  return useMutation({
    // Without semester: the student left it as it was, and the server keeps counting it (review of #88 by CS 2)
    mutationFn: (profile: ProfileDraft | Omit<ProfileDraft, "semester">) =>
      api<Me>("/me/profile", { method: "PUT", body: JSON.stringify(profile) }),
    onSuccess: (me) => client.setQueryData(ME, me),
  })
}

/** The fields a CV suggestion would change, compared with what is in the profile now. */
export function changedFields(current: ProfileDraft, suggestion: Partial<ProfileDraft>): (keyof ProfileDraft)[] {
  return (Object.keys(suggestion) as (keyof ProfileDraft)[]).filter(
    (key) => JSON.stringify(suggestion[key]) !== JSON.stringify(current[key]),
  )
}
