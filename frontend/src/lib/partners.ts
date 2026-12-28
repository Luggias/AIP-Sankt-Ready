import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { api } from "@/lib/api"
import type { Format, Track } from "@/lib/auth"
import type { Person } from "@/lib/slots"

/* #91: the people one had a session with, and messages between the two (app/services/partners.py). */

export const MAX_MESSAGE = 1000

/** Length of a message as the server stores and counts it (`clean` in app/services/partners.py), short of invisible
 * characters: composed, one space in a row, one empty line in a row, an emoji such as 👍 as one. */
export function messageLength(text: string): number {
  const stored = text
    .normalize("NFC")
    .replace(/\r\n?/g, "\n")
    .replace(/[^\S\n]+/g, " ")
    .replace(/ ?\n ?/g, "\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim()
  return [...stored].length
}

export interface Message {
  id: number
  mine: boolean
  text: string
  sent_at: string
}

export interface Partner {
  person: Person
  sessions: number
  last_session: string
  last_message: Message | null
  unread: number
}

export interface PastSession {
  id: number
  start: string
  duration_minutes: number
  format: Format
  track: Track | null
  files: number
}

export interface Thread {
  person: Person
  cannot_write: string | null
  sessions: PastSession[] // all of them, oldest first
  messages: Message[] // one page, oldest first
  earlier: boolean
  unread: number
}

const keys = {
  all: ["partners"],
  list: ["partners", "list"],
  unread: ["partners", "unread"],
  thread: (id: number) => ["partners", "thread", id],
}

export const usePartners = () =>
  useQuery({ queryKey: keys.list, queryFn: () => api<Partner[]>("/partners"), refetchOnWindowFocus: true })

/**
 * The number in the header. Asked for on every page and on returning to the tab, but not on a timer: a tab left
 * open would keep the server running all day (it stops when nobody uses it).
 */
export const useUnread = () =>
  useQuery({
    queryKey: keys.unread,
    queryFn: () => api<{ unread: number }>("/partners/unread"),
    staleTime: 10_000,
    refetchOnWindowFocus: true,
  })

/** The newest messages, again every 30 seconds while the tab is in front; older ones page by page. */
export const useThread = (id: number) =>
  useInfiniteQuery({
    queryKey: keys.thread(id),
    queryFn: ({ pageParam }) => api<Thread>(`/partners/${id}${pageParam ? `?before=${pageParam}` : ""}`),
    initialPageParam: 0,
    getNextPageParam: (page) => (page.earlier ? page.messages[0]?.id : undefined),
    refetchOnWindowFocus: true,
    refetchInterval: 30_000,
  })

export function useSendMessage(id: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (text: string) =>
      api<Message>(`/partners/${id}/messages`, { method: "POST", body: JSON.stringify({ text }) }),
    // also after an error: the account may be gone, or oneself suspended, then the field goes
    onSettled: () => client.invalidateQueries({ queryKey: keys.all }),
  })
}

export function useMarkRead(id: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (upTo: number) =>
      api(`/partners/${id}/read`, { method: "POST", body: JSON.stringify({ up_to: upTo }) }),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.all }),
  })
}

export type Entry = { at: string; session: PastSession } | { at: string; message: Message }

/** Sessions and messages in one line of time. Sessions from before the oldest message loaded wait for its page. */
export function timeline(pages: Thread[]): Entry[] {
  const messages = pages.flatMap((page) => page.messages).sort((a, b) => a.id - b.id)
  const from = pages.at(-1)?.earlier ? (messages[0]?.sent_at ?? "") : ""
  const entries: Entry[] = [
    ...(pages[0]?.sessions ?? []).map((session) => ({ at: session.start, session })),
    ...messages.map((message) => ({ at: message.sent_at, message })),
  ]
  return entries
    .filter((entry) => !from || Date.parse(entry.at) >= Date.parse(from))
    .sort((a, b) => Date.parse(a.at) - Date.parse(b.at))
}
