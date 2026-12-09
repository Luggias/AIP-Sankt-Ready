import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { api } from "@/lib/api"
import type { Format } from "@/lib/auth"

/** FR-33: a weekly window in St. Gallen time; times as "HH:MM" or "HH:MM:SS" from the API. */
export interface Window {
  weekday: number // 0 = Monday
  earliest: string
  latest: string
}

/** FR-31, FR-32: a connected calendar; its link is never sent back (it is secret). */
export interface CalendarSource {
  id: number
  name: string | null // chosen by the student; without one the page shows the host (#50)
  host: string
  synced_at: string | null // last time it was read successfully
  error: string | null // of the last read
  failing: boolean // not read for 24 h or more: the overview shows a note
}

export interface CalendarState {
  feed: boolean // an own feed link exists
  invitations: boolean // FR-36: invitations by e-mail
  feed_url: string | null // only right after creating it
  sources: CalendarSource[] // #50: up to max_sources
  max_sources: number
  connected: boolean // FR-31: at least one calendar
  failing: boolean // one of them is failing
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

/** What Sankt Ready read: the seven days from today, times only (feedback of Lukas, 8.12.2026). */
export interface Week {
  start: string // today, midnight in St. Gallen
  end: string
  busy: { start: string; end: string }[] // over all calendars, merged; own sessions left out (FR-38)
  sessions: { start: string; end: string }[]
}

export const useWeek = () => useQuery({ queryKey: ["calendar-week"], queryFn: () => api<Week>("/calendar/week") })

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
      client.invalidateQueries({ queryKey: ["calendar-week"] }) // a calendar added or removed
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
  useChange((body: { url: string; name: string }) =>
    api<CalendarState>("/calendar/sources", json("POST", { ...body, consent: true })),
  )
export const useDisconnect = () =>
  useChange((id: number) => api<void>(`/calendar/sources/${id}`, json("DELETE")))
/** A new name for a connected calendar, or none (review of #60 by CS 2). */
export const useRename = () =>
  useChange(({ id, name }: { id: number; name: string }) =>
    api<CalendarState>(`/calendar/sources/${id}`, json("PATCH", { name })),
  )

/** The name the student chose, or else the host of the link (#50). */
export const sourceName = (source: CalendarSource) => source.name ?? source.host
export const useSetAvailability = () =>
  useChange((body: { windows: Window[]; minutes: number; format: Format }) =>
    api<CalendarState>("/calendar/availability", json("PUT", body)),
  )

export const useProposals = (enabled: boolean) =>
  useQuery({ queryKey: ["proposals"], queryFn: () => api<Proposal[]>("/calendar/proposals"), enabled })

export const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
