import type { Option } from "@/components/combobox"

/** Shown as pills; every other language is found through the search field. */
export const COMMON_LANGUAGES = ["de", "en", "fr", "it", "es"]

// ISO 639-1 codes; the names come from the browser (Intl.DisplayNames), always in English.
const OTHER_CODES = [
  "af", "ar", "bg", "bn", "bs", "ca", "cs", "cy", "da", "el", "et", "eu", "fa", "fi", "ga", "gl",
  "he", "hi", "hr", "hu", "hy", "id", "is", "ja", "ka", "kk", "ko", "ku", "lb", "lt", "lv", "mk",
  "mn", "ms", "mt", "nl", "no", "pa", "pl", "pt", "rm", "ro", "ru", "sk", "sl", "sq", "sr", "sv",
  "sw", "ta", "th", "tl", "tr", "uk", "ur", "uz", "vi", "zh",
]

const names = new Intl.DisplayNames(["en"], { type: "language" })
export const languageName = (code: string) => names.of(code) ?? code

export const COMMON_LANGUAGE_OPTIONS = COMMON_LANGUAGES.map((code) => ({ value: code, label: languageName(code) }))

export const OTHER_LANGUAGE_OPTIONS: Option[] = OTHER_CODES.map((code) => ({
  value: code,
  label: languageName(code),
  keywords: [code],
})).sort((a, b) => a.label.localeCompare(b.label))
