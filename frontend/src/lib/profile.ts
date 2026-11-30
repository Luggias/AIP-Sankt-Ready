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

// Letters of any script with their accents, spaces and ' ’ . - (#32, as app/schemas.py _is_a_name)
const NAME = /^[\p{L}\p{M}\s'’.-]+$/u

/** The same rules as the server (app/schemas.py ProfileIn), so mistakes show before saving. */
export function validateAbout(p: ProfileDraft): ProfileErrors {
  const e: ProfileErrors = {}
  if (p.name.trim().split(/\s+/).length < 2) e.name = "Enter your full name: first and last name."
  else if (!NAME.test(p.name.trim()) || /\p{M}{3}/u.test(p.name)) e.name = "Use only letters, spaces and ' . - in your name."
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
