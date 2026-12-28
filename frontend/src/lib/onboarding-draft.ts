import type { ProfileDraft as Profile } from "@/lib/auth"

const DRAFT_KEY = "sankt-ready:onboarding"

// The draft survives a reload (sessionStorage, this tab only). The password is never stored.
export function loadDraft(empty: Profile, steps: number): { step: number; profile: Profile } {
  try {
    const raw = sessionStorage.getItem(DRAFT_KEY)
    if (raw) {
      const draft = JSON.parse(raw)
      // A draft of another version of the form, with a field missing or removed since, is
      // dropped: half filled, it stood still on a step without saying why (review of #120).
      const fields = (profile: object) => Object.keys(profile).sort().join()
      if (fields(draft.profile) === fields(empty))
        return { step: Math.min(Number(draft.step) || 0, steps - 1), profile: draft.profile }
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
