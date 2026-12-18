/**
 * FR-25 (D-3): right after the account is created, the app asks the student to publish slots.
 * The onboarding itself never asks for slots (tests/api/test_onboarding_confirm.py).
 */
import { screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { expect, test } from "vitest"

import { ConfirmPage } from "@/pages/confirm"
import { fakeApi } from "@/test/server"
import { renderPage } from "@/test/render"

const ME = { id: 1, email: "anna.muster@student.unisg.ch", profile: { name: "Anna Muster" } }

test("FR-25: after confirming, the app goes on to publish the first slots", async () => {
  const calls = fakeApi({ "POST /auth/confirm": { status: 201, body: ME } })
  renderPage("/confirm", "/confirm?token=abcdefghijklmnop", <ConfirmPage />)

  await userEvent.type(screen.getByLabelText("Password"), "correct horse battery")
  await userEvent.click(screen.getByRole("button", { name: "Confirm my account" }))

  expect(await screen.findByTestId("where")).toHaveTextContent("/slots?welcome=1")
  expect(calls.filter((c) => c.method === "POST")).toEqual([
    { path: "/auth/confirm", method: "POST", body: { token: "abcdefghijklmnop", password: "correct horse battery" } },
  ])
})

test("FR-25: a wrong password keeps the student on the form, no slots page yet", async () => {
  fakeApi({ "POST /auth/confirm": { status: 400, body: { detail: "This is not the password you chose when you signed up." } } })
  renderPage("/confirm", "/confirm?token=abcdefghijklmnop", <ConfirmPage />)

  await userEvent.type(screen.getByLabelText("Password"), "not the password")
  await userEvent.click(screen.getByRole("button", { name: "Confirm my account" }))

  expect(await screen.findByText("This is not the password you chose when you signed up.")).toBeInTheDocument()
  expect(screen.queryByTestId("where")).not.toBeInTheDocument()
})
