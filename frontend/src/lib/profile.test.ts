/** #120: the same rule for a typed programme as the server (tests/api/test_universities.py). */
import { expect, test } from "vitest"

import { isAProgramme, programmeLabel } from "@/lib/profile"

test.each(["Data Science", "Économie & Management", "MSc Finance, Minor in Law", "MA (Hons)", "Quantitative Economics and Finance (MiQE/F)"])(
  "%s is a programme",
  (text) => expect(isAProgramme(text)).toBe(true),
)

test.each(["", "()", "12", "visit evil.ch", "https://evil.ch", "evil(.)ch", "Finance \u202egnp", "Finance\u200b", "call 079 123 45 67", "Finance!", "a@b"])(
  "%j is no programme",
  (text) => expect(isAProgramme(text)).toBe(false),
)

test("the level is added only where the programme does not say it", () => {
  expect(programmeLabel({ programme: "Data Science", level: "master" })).toBe("Data Science (Master)")
  expect(programmeLabel({ programme: "Master in Data Science", level: "master" })).toBe("Master in Data Science")
  expect(programmeLabel({ programme: "Assessment Year", level: "bachelor" })).toBe("Assessment Year")
  expect(programmeLabel({ programme: "Data Science", level: "other" })).toBe("Data Science")
  expect(programmeLabel({ programme: "", level: null })).toBe("")
})
