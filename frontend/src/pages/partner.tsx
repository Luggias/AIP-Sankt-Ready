import { ArrowDown, ArrowLeft, Paperclip } from "lucide-react"
import { type FormEvent, useEffect, useId, useLayoutEffect, useRef, useState } from "react"
import { Link, useParams } from "react-router"

import { AppShell, PersonSummary } from "@/components/app-shell"
import { FormError } from "@/components/form"
import { FORMAT_ICON } from "@/components/icons"
import { Loading } from "@/components/loading"
import { Button } from "@/components/ui/button"
import { ApiError } from "@/lib/api"
import { errorMessage } from "@/lib/auth"
import {
  MAX_MESSAGE,
  type Message,
  messageLength,
  type PastSession,
  timeline,
  useMarkRead,
  useSendMessage,
  useThread,
} from "@/lib/partners"
import { firstName, label } from "@/lib/slots"
import { formatDate, formatMoment } from "@/lib/time"
import { cn } from "@/lib/utils"

/** #91: one partner, with the sessions of the two and their messages in one line of time. */
export function PartnerPage() {
  const id = Number(useParams().id)
  const thread = useThread(id)
  const pages = thread.data?.pages
  const gone = thread.error instanceof ApiError && [404, 422].includes(thread.error.status)
  return (
    <AppShell title={pages && !gone ? pages[0].person.name : "Partner"}>
      <Link
        to="/partners"
        className="mb-6 inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft aria-hidden className="size-4" />
        All partners
      </Link>
      {thread.isPending && <Loading label="Loading your messages…" />}
      {gone ? (
        <p>You have no past session with this person.</p>
      ) : (
        thread.isError && !pages && <p className="text-destructive">{errorMessage(thread.error)}</p>
      )}
      {pages && !gone && <Conversation key={id} id={id} thread={thread} />}
    </AppShell>
  )
}

function Conversation({ id, thread }: { id: number; thread: ReturnType<typeof useThread> }) {
  const pages = thread.data!.pages
  const { person, cannot_write, unread } = pages[0]
  const name = firstName(person.name)
  const entries = timeline(pages)
  const newest = pages[0].messages.at(-1)?.id ?? 0
  const oldest = pages.at(-1)!.messages[0]?.id ?? 0

  // At the end the list follows new messages. Further up, the first line in view stays where it is, whatever comes in
  // above (earlier messages) or below, or falls out above (the page of the newest 50 moves on).
  const list = useRef<HTMLDivElement>(null)
  const anchor = useRef<{ line: string; top: number } | null>(null) // null: at the end
  const [atEnd, setAtEnd] = useState(true)
  const linesOf = (box: HTMLElement) => [...box.querySelectorAll<HTMLElement>("[data-line]")]

  function onScroll(box: HTMLElement) {
    const end = box.scrollHeight - box.clientHeight - box.scrollTop < 80
    const first = linesOf(box).find((line) => line.offsetTop + line.offsetHeight > box.scrollTop)
    anchor.current = end || !first ? null : { line: first.dataset.line!, top: first.offsetTop - box.scrollTop }
    setAtEnd(!anchor.current)
  }
  function toEnd() {
    anchor.current = null
    setAtEnd(true)
    if (list.current) list.current.scrollTop = list.current.scrollHeight - list.current.clientHeight
  }
  useLayoutEffect(() => {
    const box = list.current
    if (!box) return
    const kept = anchor.current
    const line = kept && linesOf(box).find((l) => l.dataset.line === kept.line)
    if (!kept) box.scrollTop = box.scrollHeight - box.clientHeight
    else if (line) box.scrollTop = line.offsetTop - kept.top
  }, [newest, oldest])

  // Read once it is on the screen: not while one reads further up, and not in a tab in the background, whose first
  // load counts as unread until one returns to it (the query then loads again, hence dataUpdatedAt).
  const { mutate: markRead } = useMarkRead(id)
  useEffect(() => {
    if (unread > 0 && newest && atEnd && document.visibilityState === "visible") markRead(newest)
  }, [unread, newest, atEnd, thread.dataUpdatedAt, markRead])

  return (
    <div className="grid max-w-2xl gap-6">
      <PersonSummary person={person} />
      <div
        ref={list}
        role="log"
        aria-label={`Sessions and messages with ${name}`}
        tabIndex={0}
        onScroll={(e) => onScroll(e.currentTarget)}
        className="relative max-h-[45svh] overflow-y-auto sm:max-h-[55svh] rounded-[1.5rem] border p-4 outline-none focus-visible:ring-3 focus-visible:ring-ring/50 sm:p-5"
      >
        {thread.hasNextPage && (
          <div className="mb-4 text-center">
            <Button
              variant="ghost"
              size="sm"
              disabled={thread.isFetchingNextPage}
              onClick={() => thread.fetchNextPage()}
            >
              {thread.isFetchingNextPage ? "Loading…" : "Show earlier messages"}
            </Button>
          </div>
        )}
        <ol className="grid gap-3">
          {entries.map((entry) =>
            "session" in entry ? (
              <SessionLine key={`s${entry.session.id}`} session={entry.session} />
            ) : (
              <Bubble key={entry.message.id} message={entry.message} name={name} />
            ),
          )}
        </ol>
      </div>
      {unread > 0 && !atEnd && (
        <Button variant="secondary" size="sm" className="-mt-3 justify-self-center" onClick={toEnd}>
          <ArrowDown aria-hidden />
          New messages
        </Button>
      )}
      {thread.isError && <p className="text-sm text-destructive">{errorMessage(thread.error)}</p>}
      {cannot_write ? (
        <p className="rounded-2xl bg-muted px-5 py-4 text-sm">{cannot_write}</p>
      ) : (
        <Write id={id} name={name} onSent={toEnd} />
      )}
    </div>
  )
}

function SessionLine({ session }: { session: PastSession }) {
  const Icon = FORMAT_ICON[session.format]
  return (
    <li
      data-line={`s${session.id}`}
      className="flex flex-wrap items-center justify-center gap-x-3 gap-y-1 py-1 text-center text-sm text-muted-foreground"
    >
      <Link to={`/sessions/${session.id}`} className="inline-flex items-center gap-1.5 hover:text-foreground">
        <Icon aria-hidden className="size-3.5 shrink-0" />
        <span>
          {label(session.format)}
          {session.track && `, ${label(session.track)}`}, {formatDate(session.start)}
        </span>
      </Link>
      {session.files > 0 && (
        <Link to={`/sessions/${session.id}#files`} className="inline-flex items-center gap-1 hover:text-foreground">
          <Paperclip aria-hidden className="size-3.5" />
          {session.files === 1 ? "1 file" : `${session.files} files`}
        </Link>
      )}
    </li>
  )
}

/** Plain text: a link in it is not made clickable (phishing, docs/threat-model.md). */
function Bubble({ message, name }: { message: Message; name: string }) {
  return (
    <li
      data-line={`m${message.id}`}
      className={cn("grid max-w-[85%] gap-1", message.mine ? "justify-self-end" : "justify-self-start")}
    >
      <p
        className={cn(
          "rounded-2xl px-4 py-2.5 text-sm leading-relaxed [overflow-wrap:anywhere] whitespace-pre-wrap",
          message.mine ? "bg-accent text-accent-foreground" : "bg-muted",
        )}
      >
        <span className="sr-only">{message.mine ? "You: " : `${name}: `}</span>
        {message.text}
      </p>
      <p className={cn("px-1 text-xs text-muted-foreground", message.mine && "text-right")}>
        {formatMoment(message.sent_at)}
      </p>
    </li>
  )
}

function Write({ id, name, onSent }: { id: number; name: string; onSent: () => void }) {
  const field = useId()
  const [text, setText] = useState("")
  const send = useSendMessage(id)
  const left = MAX_MESSAGE - messageLength(text)

  function submit(event?: FormEvent) {
    event?.preventDefault()
    if (!text.trim() || left < 0 || send.isPending) return
    send.mutate(text, {
      onSuccess: () => {
        onSent()
        setText("")
      },
    })
  }

  return (
    <form onSubmit={submit} className="grid gap-3">
      <label htmlFor={field} className="text-sm font-medium">
        Message to {name}
      </label>
      <textarea
        id={field}
        rows={3}
        value={text}
        readOnly={send.isPending}
        aria-invalid={left < 0 || undefined}
        aria-describedby={`${field}-hint`}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) submit()
        }}
        className="w-full resize-y rounded-xl border border-input bg-background px-4 py-3 text-base outline-none transition-colors focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 aria-invalid:border-destructive md:text-sm"
      />
      <FormError>{send.isError && errorMessage(send.error)}</FormError>
      <div className="flex items-center justify-between gap-4">
        <p id={`${field}-hint`} className={cn("text-sm text-muted-foreground", left < 0 && "text-destructive")}>
          {left < 0
            ? `${-left} characters too many`
            : left <= 200
              ? `${left} characters left`
              : `${name} gets no e-mail about it.`}
        </p>
        <Button type="submit" disabled={!text.trim() || left < 0 || send.isPending}>
          {send.isPending ? "Sending…" : "Send"}
        </Button>
      </div>
    </form>
  )
}
