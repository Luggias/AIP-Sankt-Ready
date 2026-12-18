/**
 * FR-25 (D-3): right after sign-up the app asks the student to publish the first slots
 * (confirm.test.tsx: confirming goes to /slots?welcome=1). Review of #118 by CS 1.
 */
import { screen } from "@testing-library/react"
import { expect, test } from "vitest"

import { SlotsPage } from "@/pages/slots"
import { fakeApi } from "@/test/server"
import { renderPage } from "@/test/render"

const ME = { id: 1, email: "anna.muster@student.unisg.ch", profile: { name: "Anna Muster", tracks: ["consulting"] } }

test("FR-25: after sign-up, the slots page asks for the first slots", async () => {
  fakeApi({ "/me": { body: ME }, "/slots/mine": { body: [] } })
  renderPage("/slots", "/slots?welcome=1", <SlotsPage />)

  expect(await screen.findByRole("heading", { name: "Welcome, Anna. Now publish your first slots." })).toBeInTheDocument()
})

test("FR-25: without ?welcome, the same page is just «Publish slots»", async () => {
  fakeApi({ "/me": { body: ME }, "/slots/mine": { body: [] } })
  renderPage("/slots", "/slots", <SlotsPage />)

  expect(await screen.findByRole("heading", { name: "Publish slots" })).toBeInTheDocument()
  expect(screen.queryByText(/first slots/)).not.toBeInTheDocument()
})
