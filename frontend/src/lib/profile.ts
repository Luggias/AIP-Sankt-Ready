import { useMutation, useQueryClient } from "@tanstack/react-query"

import { api } from "@/lib/api"
import { type Gpa, ME, type Me, type ProfileDraft } from "@/lib/auth"

/* Rules and choices of the profile (FR-3), shared by the onboarding and the profile page. */

export const GPAS: { value: Gpa | "none"; label: string }[] = [
  { value: "5.5+", label: "5.5 and above" },
  { value: "5.0-5.49", label: "5.0 to 5.49" },
  { value: "<5.0", label: "Below 5.0" },
  { value: "none", label: "Prefer not to say" },
]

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
  if (!p.programme) e.programme = "Choose your programme from the list."
  if (p.semester === null || !Number.isInteger(p.semester) || p.semester < 1 || p.semester > 20) {
    e.semester = "Enter a semester from 1 to 20."
  }
  if (!p.languages.length) e.languages = "Choose at least one language."
  return e
}

export function validateGoals(p: ProfileDraft): ProfileErrors {
  return p.tracks.length ? {} : { tracks: "Choose at least one track." }
}


/** Package P (CS 2): save the whole profile; the answer is the new `Me`, so every page sees it. */
export function useSaveProfile() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (profile: ProfileDraft) => api<Me>("/me/profile", { method: "PUT", body: JSON.stringify(profile) }),
    onSuccess: (me) => client.setQueryData(ME, me),
  })
}

/** The fields a CV suggestion would change, compared with what is in the profile now. */
export function changedFields(current: ProfileDraft, suggestion: Partial<ProfileDraft>): (keyof ProfileDraft)[] {
  return (Object.keys(suggestion) as (keyof ProfileDraft)[]).filter(
    (key) => JSON.stringify(suggestion[key]) !== JSON.stringify(current[key]),
  )
}
