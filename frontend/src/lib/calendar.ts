import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { api } from "@/lib/api"
import type { Format } from "@/lib/auth"

/** FR-33: a weekly window in St. Gallen time; times as "HH:MM" or "HH:MM:SS" from the API. */
export interface Window {
  weekday: number // 0 = Monday
  earliest: string
  latest: string
}

export interface CalendarState {
  feed: boolean // an own feed link exists
  invitations: boolean // FR-36: invitations by e-mail
  feed_url: string | null // only right after creating it
  connected: boolean // FR-31
  synced_at: string | null // FR-32: last time the calendar was read successfully
  error: string | null
  failing: boolean // not read for 24 h or more: the overview shows a note
  windows: Window[]
  minutes: number | null
  format: Format | null
}

export interface Proposal {
  start: string
  duration_minutes: number
  format: Format
}

const key = ["calendar"]

export const useCalendar = () => useQuery({ queryKey: key, queryFn: () => api<CalendarState>("/calendar") })

function useChange<T>(request: (body: T) => Promise<CalendarState | void>) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: request,
    onSuccess: (state) => {
      // The API sends the feed link only once, right after creating it: keep showing it after the
      // next change on the page, e.g. the checkbox for invitations (review of PR #14 by CS 2).
      if (state)
        client.setQueryData<CalendarState>(key, (old) => ({
          ...state,
          feed_url: state.feed_url ?? (state.feed ? (old?.feed_url ?? null) : null),
        }))
      client.invalidateQueries({ queryKey: ["proposals"] })
      client.invalidateQueries({ queryKey: ["slots"] })
    },
    onSettled: (state) => {
      if (!state) client.invalidateQueries({ queryKey: key })
    },
  })
}

const json = (method: string, body?: unknown): RequestInit => ({
  method,
  body: body === undefined ? undefined : JSON.stringify(body),
})

export const useCreateFeed = () => useChange(() => api<CalendarState>("/calendar/feed", json("POST")))
export const useStopFeed = () => useChange(() => api<void>("/calendar/feed", json("DELETE")))
export const useSetInvitations = () =>
  useChange((invitations: boolean) => api<CalendarState>("/calendar/invitations", json("PUT", { invitations })))
export const useConnect = () =>
  useChange((url: string) => api<CalendarState>("/calendar/source", json("PUT", { url, consent: true })))
export const useDisconnect = () => useChange(() => api<void>("/calendar/source", json("DELETE")))
export const useSetAvailability = () =>
  useChange((body: { windows: Window[]; minutes: number; format: Format }) =>
    api<CalendarState>("/calendar/availability", json("PUT", body)),
  )

export const useProposals = (enabled: boolean) =>
  useQuery({ queryKey: ["proposals"], queryFn: () => api<Proposal[]>("/calendar/proposals"), enabled })

export const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
