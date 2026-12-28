/** #91: the list of partners, the page of one partner, and the number of unread messages in the header. */
import { act, fireEvent, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, expect, test, vi } from "vitest"

import { type Message, messageLength, type Thread, timeline } from "@/lib/partners"
import { PartnerPage } from "@/pages/partner"
import { PartnersPage } from "@/pages/partners"
import { renderPage } from "@/test/render"
import { fakeApi } from "@/test/server"

const ME = { id: 1, email: "anna.muster@student.unisg.ch", profile: { name: "Anna Muster", tracks: ["consulting"] } }
const BEN = {
  id: 2, name: "Ben Beispiel", programme: "Master in Law (MLaw)", tracks: ["law"], languages: ["en"], target_firms: [],
}
const session = (id: number, start: string) => ({
  id, start, duration_minutes: 60, format: "technical" as const, track: "law" as const, files: 0,
})
const message = (id: number, text: string, mine = false, sent_at = `2026-12-20T10:0${id}:00Z`): Message => ({
  id, mine, text, sent_at,
})
const THREAD = {
  person: BEN,
  cannot_write: null,
  sessions: [session(7, "2026-12-19T09:00:00Z")],
  messages: [message(1, "Hi Anna"), message(2, "Hello", true)],
  earlier: false,
  unread: 0,
} as unknown as Thread

function open(thread: object, more: Parameters<typeof fakeApi>[0] = {}) {
  const calls = fakeApi({
    "/me": { body: ME },
    "/partners/unread": { body: { unread: 0 } },
    "/partners/2": { body: thread },
    "POST /partners/2/read": { body: null },
    ...more,
  })
  renderPage("/partners/:id", "/partners/2", <PartnerPage />)
  return calls
}
afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})
const posts = (calls: ReturnType<typeof fakeApi>) => calls.filter((c) => c.method === "POST")

test("the list leads to each partner, with what is new; the header counts it", async () => {
  fakeApi({
    "/me": { body: ME },
    "/partners/unread": { body: { unread: 3 } },
    "/partners": {
      body: [
        { person: BEN, sessions: 1, last_session: "2026-12-19T09:00:00Z", last_message: message(1, "Hi"), unread: 3 },
        {
          person: { ...BEN, id: 3, name: "Carla Muster" },
          sessions: 2, last_session: "2026-12-10T09:00:00Z", last_message: null, unread: 0,
        },
      ],
    },
  })
  renderPage("/partners", "/partners", <PartnersPage />)
  const ben = await screen.findByRole("link", { name: /Ben Beispiel/ })
  expect(ben).toHaveAttribute("href", "/partners/2")
  expect(within(ben).getByText("3 new")).toBeInTheDocument()
  const carla = screen.getByRole("link", { name: /Carla Muster/ })
  expect(within(carla).getByText(/2 sessions, last on/)).toBeInTheDocument()
  expect(within(carla).queryByText(/new/)).not.toBeInTheDocument()
  expect((await screen.findAllByRole("link", { name: /^Partners\s*\(3 unread\)$/ })).length).toBe(2)
})

test("without a session the list says how to get a partner", async () => {
  fakeApi({ "/me": { body: ME }, "/partners": { body: [] } })
  renderPage("/partners", "/partners", <PartnersPage />)
  expect(await screen.findByText("No partners yet")).toBeInTheDocument()
})

test("sessions and messages in one line of time, links stay text", async () => {
  open({ ...THREAD, messages: [message(1, "https://evil.example")] })
  const log = await screen.findByRole("log")
  const [first, second] = within(log).getAllByRole("listitem")
  expect(within(first).getByRole("link", { name: /Technical/ })).toHaveAttribute("href", "/sessions/7")
  expect(second).toHaveTextContent("https://evil.example")
  expect(within(second).queryByRole("link")).not.toBeInTheDocument()
})

test("sending empties the field; a refusal keeps the text", async () => {
  const answers = { "POST /partners/2/messages": { status: 429, body: { detail: "Try again tomorrow." } as object } }
  const calls = open(THREAD, answers)
  const field = await screen.findByLabelText("Message to Ben")
  expect(screen.getByRole("button", { name: "Send" })).toBeDisabled()
  await userEvent.type(field, "Again?")
  await userEvent.click(screen.getByRole("button", { name: "Send" }))
  expect(await screen.findByRole("alert")).toHaveTextContent("Try again tomorrow.")
  expect(field).toHaveValue("Again?")
  Object.assign(answers["POST /partners/2/messages"], { status: 201, body: message(3, "Again?", true) })
  await userEvent.type(field, " Please.")
  await userEvent.keyboard("{Control>}{Enter}{/Control}")
  await vi.waitFor(() => expect(field).toHaveValue(""))
  expect(posts(calls).map((c) => [c.path, c.body])).toEqual([
    ["/partners/2/messages", { text: "Again?" }],
    ["/partners/2/messages", { text: "Again? Please." }],
  ])
})

test("counts characters like the server: an emoji is one", async () => {
  open(THREAD)
  const field = await screen.findByLabelText("Message to Ben")
  await userEvent.click(field)
  await userEvent.paste("👍".repeat(1000))
  expect(screen.getByText("0 characters left")).toBeInTheDocument()
  expect(screen.getByRole("button", { name: "Send" })).toBeEnabled()
  await userEvent.paste("x")
  expect(screen.getByText("1 characters too many")).toBeInTheDocument()
  expect(screen.getByRole("button", { name: "Send" })).toBeDisabled()
})

test("marks as read up to the newest message on the screen, only when something is unread", async () => {
  const calls = open({ ...THREAD, unread: 1 })
  await vi.waitFor(() => expect(posts(calls)[0]).toMatchObject({ path: "/partners/2/read", body: { up_to: 2 } }))
})

test("nothing unread, or a tab in the background: nothing is marked", async () => {
  const quiet = open(THREAD)
  await screen.findByRole("log")
  expect(posts(quiet)).toEqual([])
  vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden")
  const hidden = open({ ...THREAD, unread: 1 })
  await vi.waitFor(() => expect(screen.getAllByRole("log")).toHaveLength(2))
  expect(posts(hidden)).toEqual([])
})

test("suspended or deleted: the reason instead of the field", async () => {
  open({ ...THREAD, cannot_write: "This account was deleted." })
  expect(await screen.findByText("This account was deleted.")).toBeInTheDocument()
  expect(screen.queryByRole("textbox")).not.toBeInTheDocument()
})

test("not a partner: says so instead of an error", async () => {
  open({}, { "/partners/2": { status: 404, body: { detail: "Partner not found." } } })
  expect(await screen.findByText("You have no past session with this person.")).toBeInTheDocument()
})

test("earlier messages come page by page, and an older session waits for them", async () => {
  open(
    { ...THREAD, messages: [message(5, "new")], earlier: true },
    { "/partners/2?before=5": { body: { ...THREAD, messages: [message(4, "old")] } } },
  )
  expect(await screen.findByText("new")).toBeInTheDocument()
  expect(screen.queryByRole("link", { name: /Technical/ })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole("button", { name: "Show earlier messages" }))
  expect(await screen.findByText("old")).toBeInTheDocument()
  expect(screen.getByRole("link", { name: /Technical/ })).toBeInTheDocument()
  expect(screen.queryByRole("button", { name: "Show earlier messages" })).not.toBeInTheDocument()
})

test("timeline: a session between two messages stands between them", () => {
  const pages = [
    {
      ...THREAD,
      sessions: [session(7, "2026-12-19T09:00:00Z"), session(8, "2026-12-20T10:01:30Z")],
    },
  ] as Thread[]
  expect(timeline(pages).map((e) => ("session" in e ? `s${e.session.id}` : e.message.id))).toEqual(["s7", 1, "s8", 2])
})

test.each([
  ["u\u0308ber", 4], // composed, as the server stores it
  ["  a  b \r\n\r\n\r\n\r\n c ", 6], // "a b", an empty line, "c"
  ["👍", 1],
])("%j has the length the server counts: %i", (text, length) => {
  expect(messageLength(text)).toBe(length)
})

test("asks for new messages every 30 seconds while the page is open", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  const thread = { ...THREAD, messages: [message(1, "Hi Anna")] }
  open(thread)
  await screen.findByText("Hi Anna")
  thread.messages = [...thread.messages, message(2, "Still there?")]
  await act(() => vi.advanceTimersByTimeAsync(29_000))
  expect(screen.queryByText("Still there?")).not.toBeInTheDocument()
  await act(() => vi.advanceTimersByTimeAsync(2_000))
  expect(await screen.findByText("Still there?")).toBeInTheDocument()
})

/** A layout for jsdom, which has none: every line is 100 px high, 200 px are visible. */
function layout() {
  const lines = (box: HTMLElement) => box.querySelectorAll("li").length
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(200)
  vi.spyOn(HTMLElement.prototype, "scrollHeight", "get").mockImplementation(function (this: HTMLElement) {
    return 100 * lines(this)
  })
  vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(100)
  vi.spyOn(HTMLElement.prototype, "offsetTop", "get").mockImplementation(function (this: HTMLElement) {
    return 100 * [...(this.parentElement?.children ?? [])].indexOf(this)
  })
}
/** The query loads again when the window comes back to the front. */
const refetch = () => act(async () => void window.dispatchEvent(new Event("visibilitychange")))
function scrollTo(box: HTMLElement, top: number) {
  box.scrollTop = top
  fireEvent.scroll(box)
}
const five = [1, 2, 3, 4, 5].map((n) => message(n, `text ${n}`))

test("at the end the list follows a new message and marks it as read", async () => {
  layout()
  const thread = { ...THREAD, sessions: [], messages: five }
  const calls = open(thread)
  const box = await screen.findByRole("log")
  expect(box.scrollTop).toBe(300)
  Object.assign(thread, { messages: [...five, message(6, "text 6")], unread: 1 })
  await refetch()
  await screen.findByText("text 6")
  expect(box.scrollTop).toBe(400)
  await vi.waitFor(() => expect(posts(calls)[0]).toMatchObject({ path: "/partners/2/read", body: { up_to: 6 } }))
})

test("while one reads older messages, a new one moves nothing and stays unread until one goes there", async () => {
  layout()
  const thread = { ...THREAD, sessions: [], messages: five }
  const calls = open(thread)
  const box = await screen.findByRole("log")
  scrollTo(box, 110) // the second message is the first in view, 10 px cut off
  // the page of the newest messages moves on: the oldest one falls out, the new one comes in
  Object.assign(thread, { messages: [...five.slice(1), message(6, "text 6")], unread: 1 })
  await refetch()
  await screen.findByText("text 6")
  expect(box.scrollTop).toBe(10) // still the second message, 10 px cut off
  expect(posts(calls)).toEqual([])
  await userEvent.click(screen.getByRole("button", { name: "New messages" }))
  expect(box.scrollTop).toBe(300)
  await vi.waitFor(() => expect(posts(calls)[0]).toMatchObject({ body: { up_to: 6 } }))
  expect(screen.queryByRole("button", { name: "New messages" })).not.toBeInTheDocument()
})

test("after sending, the list goes to the end", async () => {
  layout()
  const thread = { ...THREAD, sessions: [], messages: five }
  open(thread, { "POST /partners/2/messages": { status: 201, body: message(6, "Again?", true) } })
  const box = await screen.findByRole("log")
  scrollTo(box, 0)
  await userEvent.type(screen.getByLabelText("Message to Ben"), "Again?")
  thread.messages = [...five, message(6, "Again?", true)]
  await userEvent.click(screen.getByRole("button", { name: "Send" }))
  await vi.waitFor(() => expect(within(box).getByText("Again?")).toBeInTheDocument())
  expect(box.scrollTop).toBe(400)
})

test("earlier messages come in above, and the view stays where it was", async () => {
  layout()
  open(
    { ...THREAD, sessions: [], messages: five.slice(2), earlier: true },
    { "/partners/2?before=3": { body: { ...THREAD, sessions: [], messages: five.slice(0, 2) } } },
  )
  const box = await screen.findByRole("log")
  scrollTo(box, 0)
  await userEvent.click(screen.getByRole("button", { name: "Show earlier messages" }))
  await screen.findByText("text 1")
  expect(box.scrollTop).toBe(200)
})
