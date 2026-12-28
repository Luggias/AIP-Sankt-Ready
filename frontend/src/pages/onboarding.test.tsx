/**
 * FR-21 (D-3): the student confirms or changes every suggested value, and the profile is sent to
 * the server only after that, with the values the student confirmed. The server keeps it until the
 * link is clicked (tests/api/test_onboarding_confirm.py).
 * FR-25 (D-3): no step of the onboarding asks for time slots (confirm.test.tsx: the slots come
 * right after the account).
 */
import { screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { expect, test, vi } from "vitest"

import { OnboardingPage } from "@/pages/onboarding"
import { fakeApi } from "@/test/server"
import { renderPage } from "@/test/render"

// What the CV step suggested (FR-20), as the onboarding keeps it in its draft.
const SUGGESTED = {
  name: "Anna Muster",
  programme: "Master in Strategy and International Management (SIM)",
  level: "master",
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
  await userEvent.type(screen.getByLabelText("University e-mail"), "anna.muster@student.unisg.ch")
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

/* #120: students of other universities */

const PROGRAMMES = [
  { label: "Master in Data Science", abbreviation: "", aliases: [], level: "master", universities: ["ETH", "UZH"] },
  { label: "Bachelor in Computer Science", abbreviation: "", aliases: ["Informatik"], level: "bachelor", universities: ["ETH"] },
  { label: "Joint Medical Master (JMM)", abbreviation: "JMM", aliases: ["Medicine"], level: "master", universities: ["HSG"] },
  { label: "Master in Computer Science", abbreviation: "", aliases: ["Informatik"], level: "master", universities: ["ETH"] },
]
const UNIVERSITIES = [
  { domains: ["unisg.ch", "student.unisg.ch"], name: "University of St. Gallen (HSG)" },
  { domains: ["ethz.ch", "student.ethz.ch"], name: "ETH Zurich" },
]

/** Open the onboarding at `step`, with no programme and no level yet. */
function at(step: number, profile: object = { ...SUGGESTED, programme: "", level: null }) {
  sessionStorage.setItem("sankt-ready:onboarding", JSON.stringify({ step, profile }))
  const calls = fakeApi({
    "/firms": { body: [] },
    "/programmes": { body: PROGRAMMES },
    "/universities": { body: UNIVERSITIES },
    "POST /auth/register": { status: 202, body: {} },
  })
  renderPage("/onboarding", "/onboarding", <OnboardingPage />)
  return calls
}
const draft = () => JSON.parse(sessionStorage.getItem("sankt-ready:onboarding") ?? "{}").profile
const next = () => userEvent.click(screen.getByRole("button", { name: "Continue" }))

test("#120: a programme of the list shows who offers it and brings its level", async () => {
  at(1)
  await userEvent.type(await screen.findByLabelText("Programme"), "data sc")
  const option = await screen.findByRole("option")
  expect(within(option).getByText("ETH, UZH")).toBeInTheDocument()
  await userEvent.click(option)
  expect(screen.queryByRole("group", { name: "Level" })).not.toBeInTheDocument()
  expect(draft()).toMatchObject({ programme: "Master in Data Science", level: "master" })
})

test("#120: any other programme can be typed, and then the level is asked for", async () => {
  at(1)
  await userEvent.type(await screen.findByLabelText("Programme"), "  Politics,  Philosophy{Enter}")
  expect(screen.getByLabelText("Full name")).toBeInTheDocument() // the level is missing: still on this step
  expect(screen.getByText("Choose your level.")).toBeInTheDocument()
  await userEvent.click(screen.getByLabelText("PhD"))
  expect(draft()).toMatchObject({ programme: "Politics, Philosophy", level: "phd" })
  await next()
  expect(screen.getByRole("heading", { name: "What you practise for" })).toBeInTheDocument()
})

test.each(["Medicine", "Informatik", "JMM", "Data Science"])("#120: %s stays as typed, with Tab and with Enter", async (typed) => {
  at(1)
  const field = await screen.findByLabelText("Programme")
  await userEvent.type(field, typed)
  await screen.findByRole("listbox") // there are suggestions, none of them picked
  await userEvent.tab()
  expect(draft()).toMatchObject({ programme: typed, level: null })
  await userEvent.clear(field)
  await userEvent.type(field, `${typed}{Enter}`)
  expect(draft()).toMatchObject({ programme: typed, level: null })
})

test("#120: the arrow keys pick a suggestion, and a full label counts as picked", async () => {
  at(1)
  const field = await screen.findByLabelText("Programme")
  await userEvent.type(field, "computer{ArrowDown}{ArrowDown}{Enter}")
  expect(draft()).toMatchObject({ programme: "Master in Computer Science", level: "master" })
  await userEvent.clear(field)
  await userEvent.type(field, "computer{ArrowUp}{Enter}")
  expect(draft()).toMatchObject({ programme: "Master in Computer Science" })
  await userEvent.clear(field)
  await userEvent.type(field, "bachelor in computer science")
  await userEvent.tab()
  expect(draft()).toMatchObject({ programme: "Bachelor in Computer Science", level: "bachelor" })
})

test("#120: the level of a suggestion does not stay for a typed programme, one's own choice does", async () => {
  at(1, { ...SUGGESTED, programme: "Master in Data Science" })
  const field = await screen.findByLabelText("Programme")
  await vi.waitFor(() => expect(screen.queryByRole("group", { name: "Level" })).not.toBeInTheDocument())
  await userEvent.clear(field)
  await userEvent.type(field, "Sociology")
  await userEvent.tab()
  expect(draft()).toMatchObject({ programme: "Sociology", level: null })
  await userEvent.click(screen.getByLabelText("PhD"))
  await userEvent.type(field, " and Law")
  await userEvent.tab()
  expect(draft()).toMatchObject({ programme: "Sociology and Law", level: "phd" })
})

test("#120: a draft from before the level is dropped, not kept half filled", async () => {
  const { level: _, ...old } = SUGGESTED
  at(4, old)
  expect(await screen.findByRole("heading", { name: "Start with your CV" })).toBeInTheDocument()
  expect(draft()).toMatchObject({ name: "", programme: "" })
})

test("#120: an umlaut before the @ gets its own message", async () => {
  at(5, SUGGESTED)
  await screen.findByText("Which universities can join?")
  await userEvent.type(screen.getByLabelText("University e-mail"), "jürg@ethz.ch")
  await userEvent.click(screen.getByRole("button", { name: "Create account" }))
  expect(screen.getByText(/before the @/)).toBeInTheDocument()
})

test("#120: a link is no programme", async () => {
  at(1, { ...SUGGESTED, programme: "See evil.ch" })
  await screen.findByLabelText("Programme")
  await next()
  expect(screen.getByText(/no dots within a word/)).toBeInTheDocument()
})

test("#120: an address of another domain shows who can join, and sends nothing", async () => {
  const calls = at(5, SUGGESTED)
  await screen.findByText("Which universities can join?")
  const email = screen.getByLabelText("University e-mail")
  for (const wrong of ["anna@gmail.com", "anna@myethz.ch", "anna@ethz.ch.evil.com", "anna@alumni.ethz.ch", "anna@vseth.ethz.ch"]) {
    await userEvent.clear(email)
    await userEvent.type(email, wrong)
    await userEvent.click(screen.getByRole("button", { name: "Create account" }))
    expect(screen.getByText("This address is not from a university on our list.")).toBeInTheDocument()
  }
  expect(screen.getByText("ETH Zurich").closest("details")).toHaveAttribute("open")
  expect(registrations(calls)).toHaveLength(0)

  await userEvent.clear(email)
  await userEvent.type(email, "amuster@student.ethz.ch")
  expect(screen.getByText("Others see your university: ETH Zurich.")).toBeInTheDocument()
  await userEvent.type(screen.getByLabelText("Password"), "correct horse battery")
  await userEvent.type(screen.getByLabelText("Repeat password"), "correct horse battery")
  await userEvent.click(screen.getByRole("button", { name: "Create account" }))
  await screen.findByText("Check your inbox")
  expect(registrations(calls)[0].body).toMatchObject({ email: "amuster@student.ethz.ch" })
})
