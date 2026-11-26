import type { ProfileDraft as Profile } from "@/lib/auth"

const DRAFT_KEY = "sankt-ready:onboarding"

// The draft survives a reload (sessionStorage, this tab only). The password is never stored.
export function loadDraft(empty: Profile, steps: number): { step: number; profile: Profile } {
  try {
    const raw = sessionStorage.getItem(DRAFT_KEY)
    if (raw) {
      const draft = JSON.parse(raw)
      // Keep only fields the form knows: a draft from an older version must not send
      // removed fields (the server rejects unknown ones).
      const saved = Object.fromEntries(
        Object.entries(draft.profile ?? {}).filter(([key]) => key in empty),
      ) as Partial<Profile>
      return { step: Math.min(Number(draft.step) || 0, steps - 1), profile: { ...empty, ...saved } }
    }
  } catch {
    // storage blocked or broken draft: start fresh
  }
  return { step: 0, profile: empty }
}

export function clearOnboardingDraft() {
  try {
    sessionStorage.removeItem(DRAFT_KEY)
  } catch {
    // ignore
  }
}

export function saveDraft(step: number, profile: Profile) {
  try {
    sessionStorage.setItem(DRAFT_KEY, JSON.stringify({ step, profile }))
  } catch {
    // storage blocked: the draft just does not survive a reload
  }
}
