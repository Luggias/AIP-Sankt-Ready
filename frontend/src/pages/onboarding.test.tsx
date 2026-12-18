/**
 * FR-21 (D-3): the student confirms or changes every suggested value, and the profile is sent to
 * the server only after that, with the values the student confirmed. The server keeps it until the
 * link is clicked (tests/api/test_onboarding_confirm.py).
 * FR-25 (D-3): no step of the onboarding asks for time slots (confirm.test.tsx: the slots come
 * right after the account).
 */
import { screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { expect, test } from "vitest"

import { OnboardingPage } from "@/pages/onboarding"
import { fakeApi } from "@/test/server"
import { renderPage } from "@/test/render"

// What the CV step suggested (FR-20), as the onboarding keeps it in its draft.
const SUGGESTED = {
  name: "Anna Muster",
  programme: "Master in Strategy and International Management (SIM)",
  semester: 3,
  tracks: ["consulting"],
  languages: ["de", "en"],
  gpa: "5.0-5.49",
  internship_firms: ["Migros"],
  target_firms: ["BCG"],
  other_track: null,
  linkedin_url: null,
}

/** Open the onboarding at the step "Check your profile", with the suggestions filled in. */
function atCheckStep() {
  sessionStorage.setItem("sankt-ready:onboarding", JSON.stringify({ step: 4, profile: SUGGESTED }))
  const calls = fakeApi({ "/firms": { body: [] }, "/programmes": { body: [] }, "POST /auth/register": { status: 202, body: {} } })
  renderPage("/onboarding", "/onboarding", <OnboardingPage />)
  return calls
}

async function createAccount() {
  await userEvent.type(screen.getByLabelText("HSG e-mail"), "anna.muster@student.unisg.ch")
  await userEvent.type(screen.getByLabelText("Password"), "correct horse battery")
  await userEvent.type(screen.getByLabelText("Repeat password"), "correct horse battery")
  await userEvent.click(screen.getByRole("button", { name: "Create account" }))
  await screen.findByText("Check your inbox")
}

const registrations = (calls: ReturnType<typeof fakeApi>) => calls.filter((c) => c.path === "/auth/register")
/** Everything that could store something: any call but GET, whatever the path (review of #118 by CS 1). Only fetch is replaced; the app sends nothing another way. */
const writes = (calls: ReturnType<typeof fakeApi>) => calls.filter((c) => c.method !== "GET").map((c) => c.path)

/** FR-25: no field for a date or a time, and no word about slots, on the current step. */
function asksNoSlots() {
  expect(document.querySelector('input[type="date"], input[type="time"], input[type="datetime-local"]')).toBeNull()
  expect(document.body.textContent ?? "").not.toMatch(/slot/i)
}

test("FR-21, FR-25: from the CV step on, suggestions are only filled in, and no step asks for slots", async () => {
  const calls = fakeApi({
    "/firms": { body: [] },
    "/programmes": { body: [] },
    "POST /cv/suggestions": { body: { status: "ok", suggestions: SUGGESTED } },
    "POST /auth/register": { status: 202, body: {} },
  })
  const { container } = renderPage("/onboarding", "/onboarding", <OnboardingPage />)

  asksNoSlots()
  const pdf = new File(["%PDF-1.7"], "cv.pdf", { type: "application/pdf" })
  await userEvent.upload(container.querySelector('input[type="file"]') as HTMLInputElement, pdf)

  // step "About you": the suggestion is in the field, for the student to confirm or change
  expect(await screen.findByLabelText("Full name")).toHaveValue("Anna Muster")
  for (let i = 0; i < 3; i++) {
    asksNoSlots()
    await userEvent.click(screen.getByRole("button", { name: "Continue" }))
  }
  asksNoSlots() // "Check your profile"
  await userEvent.click(await screen.findByRole("button", { name: "Confirm profile" }))
  asksNoSlots() // "Account"
  expect(writes(calls)).toEqual(["/cv/suggestions"]) // the CV is only read: the steps after it saved nothing

  await createAccount()
  expect(registrations(calls)[0].body).toMatchObject({ profile: SUGGESTED })
})

test("FR-21: nothing is sent before the student confirms, then exactly the confirmed profile", async () => {
  const calls = atCheckStep()

  expect(await screen.findByText("Anna Muster")).toBeInTheDocument()
  await userEvent.click(screen.getByRole("button", { name: "Confirm profile" }))
  expect(writes(calls)).toEqual([]) // confirming the values creates nothing yet, under no path

  await createAccount()
  expect(registrations(calls)).toEqual([
    {
      path: "/auth/register",
      method: "POST",
      body: { email: "anna.muster@student.unisg.ch", password: "correct horse battery", profile: SUGGESTED },
    },
  ])
})

test("FR-21: a suggestion the student changes is sent as changed", async () => {
  const calls = atCheckStep()

  await userEvent.click(await screen.findByRole("button", { name: "Change full name" }))
  const name = screen.getByLabelText("Full name")
  await userEvent.clear(name)
  await userEvent.type(name, "Anna Beispiel")
  for (let i = 0; i < 3; i++) await userEvent.click(screen.getByRole("button", { name: "Continue" }))

  // back at "Check your profile", with the changed name to confirm
  const confirmButton = await screen.findByRole("button", { name: "Confirm profile" })
  expect(screen.getByText("Anna Beispiel")).toBeInTheDocument()
  expect(screen.queryByText("Anna Muster")).not.toBeInTheDocument()
  await userEvent.click(confirmButton)
  await createAccount()

  expect(registrations(calls)).toHaveLength(1)
  expect(registrations(calls)[0].body).toMatchObject({ profile: { ...SUGGESTED, name: "Anna Beispiel" } })
})
