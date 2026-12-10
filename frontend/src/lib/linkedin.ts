/*
 * Tab completes the LinkedIn link in the profile, like a shell completes a path (design decision of
 * Lukas, 10.12.2026). The server keeps any of these forms and stores the one form
 * https://www.linkedin.com/in/<name> (app/services/linkedin.py), so the completion only saves typing.
 */

export const LINKEDIN_PREFIX = "https://www.linkedin.com/in/"

// The beginnings of a link that Tab completes, the usual one first: "h" and "http" become it.
const FORMS = [
  LINKEDIN_PREFIX,
  "https://linkedin.com/in/",
  "http://www.linkedin.com/in/",
  "http://linkedin.com/in/",
  "www.linkedin.com/in/",
  "linkedin.com/in/",
]

// A LinkedIn name as the server accepts it: 3 to 100 letters, digits, "-" and "_"; letters beyond
// ASCII ("jürg-müller") too, the server stores them percent-encoded.
const NAME = /^[\p{L}\p{N}_-]{3,100}$/u

/**
 * What Tab adds to ``typed``: the rest of a link that ``typed`` begins ("lin" → "kedin.com/in/"),
 * or the prefix in front of a bare name ("lukas-kapferer"). ``null``: nothing to complete, so Tab
 * moves on as usual (an empty field, a complete beginning, a link with more after "/in/").
 */
export function linkedinCompletion(typed: string): { before: string; after: string } | null {
  if (!typed) return null
  const lower = typed.toLowerCase()
  const form = FORMS.find((f) => f.length > lower.length && f.startsWith(lower))
  if (form) return { before: "", after: form.slice(typed.length) }
  if (NAME.test(typed)) return { before: LINKEDIN_PREFIX, after: "" }
  return null
}
