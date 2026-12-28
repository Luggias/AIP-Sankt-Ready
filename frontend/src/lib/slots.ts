import { keepPreviousData, type QueryClient, useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { useNavigate } from "react-router"

import { ApiError, api } from "@/lib/api"
import { errorMessage, type Format, type Gpa, type Level, type Track, useMe } from "@/lib/auth"
import type { ReceivedRating, Scores } from "@/lib/ratings"

/** #52: the name the server gives a deleted account; in a sentence it is «your partner». */
export const DELETED_NAME = "Deleted account"
export const firstName = (name: string) => (name === DELETED_NAME ? "your partner" : name.split(" ")[0])
/** At the start of a sentence: «Your partner» for a deleted account, a name as it is (review of #73 by CS 1). */
export const atStart = (partner: string) => partner.charAt(0).toUpperCase() + partner.slice(1)

export interface Person {
  id: number
  name: string
  programme: string
  level?: Level | null // #120
  university?: string // #120: its name; "" for a deleted account
  tracks: string[]
  languages: string[]
  target_firms: string[]
  other_track?: string | null // #51: shown as "Other (Marketing)"
  scores?: Scores | null // FR-15: averages, null below 3 ratings
  ratings_count?: number | null // how many ratings the scores come from
  deleted?: boolean // #52: shown as «Deleted account», without programme, tracks and languages
}

/** #51: the card in the search shows more than a person elsewhere (app/schemas.py PersonCardOut). */
export interface PersonCard extends Person {
  semester: number
  gpa: Gpa | null
  internships_tier1: number
  internships_tier2: number
  internships_tier3: number
  linkedin_url: string | null
}

/** A track as shown to people: "Other (Marketing)" with the text the student gave (#51). */
export function trackLabel(track: string, otherTrack?: string | null): string {
  const name = TRACKS.find((t) => t.value === track)?.label ?? track
  return track === "other" && otherTrack ? `${name} (${otherTrack})` : name
}

export interface MySlot {
  id: number
  start: string
  format: Format
  track: Track | null // #49: what the slot is for; null only for slots published before
  languages: string[] // #49: the languages it can be held in; empty only for slots published before
  duration_minutes: number
  online: boolean
  booked: boolean
  booked_by: Person | PersonCard | null // the card until the session ended (review of #75 by CS 1)
  calendar_clash: boolean // FR-34: free, but the connected calendar is busy then
}

/** A free slot in the search result (FR-6). */
export interface FreeSlot {
  id: number
  start: string
  format: Format
  track: Track | null // #49: what the slot is for; null only for slots published before
  languages: string[] // #49: the languages it can be held in; empty only for slots published before
  duration_minutes: number
  online: boolean
  calendar_busy: boolean // my connected calendar is busy then (next four weeks only)
  own_clash: OwnClash | null // my own slot or session then: booking it is refused (wish CS 2)
}

/** The first of my times a free slot overlaps (FreeSlotOut.own_clash). */
export interface OwnClash {
  start: string
  end: string
  replace_slot_id: number | null // my only clash, an open slot: booking can delete it in the same step
  booking_id: number | null // a session: its page
}

/** FR-6: a student who fits the search, with their free slots, earliest first. */
export interface Match {
  person: PersonCard
  slots: FreeSlot[]
}

export interface SearchResult {
  matches: Match[]
  truncated: boolean // more students fit than are shown
}

/** FR-5: track, format (of the slots) and at least one language are required, the rest is optional. */
export interface Criteria {
  track: Track
  format: Format
  languages: string[] // at least one in common
  programmes: string[] // empty: any programme
  semester?: number
  gpa?: Gpa
  tier?: 1 | 2 | 3
  firm?: string
}

export interface Session {
  id: number
  start: string
  format: Format
  track: Track | null // #49: what the slot is for; null only for slots published before
  languages: string[] // #49: the languages it can be held in; empty only for slots published before
  duration_minutes: number
  online: boolean
  role: "booker" | "owner"
  partner: Person | PersonCard // the card until the session ended, then the name only (review of #75 by CS 1)
  setup: SetupState
  agree_by: string | null // FR-12: agree by then, or the session is cancelled; null: no deadline
  // FR-13: "open" from the start until 7 days after the end, "done" once I rated, null otherwise
  rating: "open" | "done" | null
  rate_until: string | null // FR-13: until when "open" lasts
  video_call: boolean // ADR-0006: the setup is the video call in Sankt Ready
  call_available: boolean // and this student can join it (Zoom keys, not suspended)
  call_opens_at: string | null // 15 minutes before the start (#76)
  call_closes_at: string | null // 30 minutes after the planned end, or when the session was ended early (#54)
  no_show_from: string | null // FR-26: from then on a no-show can be reported; null: never (see no_show_refusal)
  no_show_refusal: string | null // A12: why not (no agreed setup, no video call, the partner joined it, ended early)
  proposal: Proposal | null // #54: the open proposal to move or cancel, as on the session page
  received: ReceivedRating | null // FR-17: the partner's rating of me, once revealed
  partner_files: number // #55: the PDFs the partner added to the session
}

/** FR-17 with FR-27: the overview also carries the current blacklist points. */
export interface Overview {
  upcoming: Session[]
  past: Session[]
  points: number
  suspended_until: string | null
}

/** FR-11, who has to act: nothing saved, saved without link or place, me, the partner, done. */
export type SetupState = "none" | "draft" | "you" | "partner" | "agreed"

export interface SetupFields {
  focus: string
  online: boolean
  location: string // online: meeting link; in person: place
  video_call: boolean // ADR-0006: online in the app's own call, then without a link
  preparation: string
}

/** #54: a new time (start) or a cancellation one of the two proposed; the other accepts or declines. */
export interface Proposal {
  kind: "time" | "cancel"
  start: string | null
  by_me: boolean
  created_at: string // sent back when accepting or declining, like the setup's version
  expires_at: string // the earlier of the session's start and the new start
  points: number // a cancellation: the points of the one who proposed it, fixed when proposed
}

/** A12: a change to the frozen setup, waiting for the partner; the agreed setup applies meanwhile. */
export interface SetupProposal extends SetupFields {
  by_me: boolean
  created_at: string // sent back when accepting or declining, like the setup's version
}

export interface Setup extends SetupFields {
  booking_id: number
  start: string
  format: Format
  track: Track | null // #49: what the slot is for; null only for slots published before
  languages: string[] // #49: the languages it can be held in; empty only for slots published before
  duration_minutes: number
  role: "booker" | "owner"
  partner: Person | PersonCard // the card until the session ended, then the name only (review of #75 by CS 1)
  partner_email: string | null // null: the partner deleted the account (#52); only the two students of a session see it (Teams invitation)
  teams_meeting: boolean // the saved link is a Teams meeting; decided by the server only
  proposed: boolean
  version: string | null
  agreed_by_me: boolean
  agreed_by_partner: boolean
  agree_by: string | null // as in Session
  editable: boolean
  free_cancel_until: string | null // FR-10: cancelling is free until then; null: it gives a point
  video_call_available: boolean // the server has Zoom keys, so the form offers the call
  call_available: boolean // the video call, and this student can join it (Zoom keys, not suspended)
  call_opens_at: string // 15 minutes before the start (#76)
  call_closes_at: string // 30 minutes after the planned end, or when the session was ended early (#54)
  call_notice_accepted: boolean // the notice on what Zoom receives (NFR-5), asked once per student
  proposal: Proposal | null // #54: the open proposal, if any
  agreed_cancel_points: number // #54: what a cancellation proposed now gives the one who proposes it
  ended_at: string | null // #54: one of the two ended the session early
  ended_by: "me" | "partner" | null // and who; null if that account is gone
  entry_declined: boolean // #66: this student declined the calendar invitation; offer to send it again
  setup_frozen: boolean // A12: both agreed and it starts within 24 h, so a change waits for the partner
  setup_proposal: SetupProposal | null // A12: the open change to the frozen setup, if any
}

/** Session 2: the minutes a slot of each format may take; same as domain/types.py DURATIONS. */
export const DURATIONS: Record<Format, number[]> = {
  case_study: [90, 120],
  technical: [60, 90, 120],
  personal_fit: [30, 45, 60, 90],
}

const keys = { mine: ["slots", "mine"], search: ["slots", "search"], overview: ["overview"] }

export const useMySlots = () => useQuery({ queryKey: keys.mine, queryFn: () => api<MySlot[]>("/slots/mine") })
/** The search runs again whenever a filter changes; the old result stays until the new one is in. */
export function useSearch(criteria: Criteria | undefined) {
  const query = new URLSearchParams(
    Object.entries(criteria ?? {}).flatMap(([k, v]) =>
      v === undefined || v === "" ? [] : Array.isArray(v) ? v.map((item) => [k, item]) : [[k, String(v)]],
    ),
  ).toString()
  return useQuery({
    queryKey: [...keys.search, query],
    queryFn: () => api<SearchResult>(`/search?${query}`),
    enabled: criteria !== undefined,
    placeholderData: keepPreviousData,
  })
}
export const useOverview = () =>
  useQuery({ queryKey: keys.overview, queryFn: () => api<Overview>("/overview") })

/**
 * After any change, everything that shows slots or sessions is fetched again, also the proposals
 * from the calendar (FR-33): they leave out the times of one's slots and sessions, and since #49
 * they are on the same page as the form.
 */
function useRefresh() {
  const client = useQueryClient()
  return () => {
    client.invalidateQueries({ queryKey: ["slots"] })
    client.invalidateQueries({ queryKey: keys.overview })
    client.invalidateQueries({ queryKey: ["proposals"] })
  }
}

export function usePublishSlot() {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: (body: {
      start: string
      format: Format
      duration_minutes: number
      online: boolean
      track: Track // #49: one of the profile's tracks
      languages: string[] // #49: some of the profile's languages, at least one
    }) =>
      api<MySlot>("/slots", { method: "POST", body: JSON.stringify(body) }),
    onSuccess: refresh,
  })
}

/**
 * #49 (weekly of 2.12.2026): what a slot is for, chosen from the profile. Exactly one track,
 * preselected when the profile has only one; the languages the session can be held in, all of the
 * profile's preselected and at least one. The server checks both against the profile again.
 *
 * Only the student's changes are kept, the rest follows the profile: it may still be loading, or
 * change in another tab.
 */
export function useSlotTopic() {
  const profile = useMe().data?.profile
  const tracks = profile?.tracks ?? []
  const all = profile?.languages ?? []
  const [picked, setPicked] = useState<Track>()
  const [dropped, setDropped] = useState<string[]>([])
  const track = picked && tracks.includes(picked) ? picked : tracks.length === 1 ? tracks[0] : undefined
  const kept = all.filter((l) => !dropped.includes(l))
  return {
    tracks,
    all,
    track,
    languages: kept.length ? kept : all,
    setTrack: setPicked,
    setLanguages: (next: string[]) => setDropped(all.filter((l) => !next.includes(l))),
  }
}

export type SlotTopic = ReturnType<typeof useSlotTopic>

export function useDeleteSlot() {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: (id: number) => api<void>(`/slots/${id}`, { method: "DELETE" }),
    onSuccess: refresh,
  })
}

export function useBook() {
  const refresh = useRefresh()
  return useMutation({
    // replaceSlotId: my own open slot at this time, deleted together with the booking (wish CS 2)
    mutationFn: ({ slotId, replaceSlotId }: { slotId: number; replaceSlotId?: number }) =>
      api<Session>("/bookings", {
        method: "POST",
        body: JSON.stringify({ slot_id: slotId, replace_slot_id: replaceSlotId ?? null }),
      }),
    onSettled: refresh, // also after "already booked": the list must drop that slot
  })
}

export const TRACKS: { value: Track; label: string }[] = [
  { value: "consulting", label: "Consulting" },
  { value: "law", label: "Law" },
  { value: "investment_banking", label: "Investment Banking" },
  { value: "private_equity", label: "Private Equity" },
  { value: "other", label: "Other" },
]
export const FORMATS: { value: Format; label: string }[] = [
  { value: "case_study", label: "Case study" },
  { value: "technical", label: "Technical" },
  { value: "personal_fit", label: "Personal fit" },
]

const LABELS: Record<string, string> = Object.fromEntries([...TRACKS, ...FORMATS].map((o) => [o.value, o.label]))
export const label = (value: string) => LABELS[value] ?? value

const setupKey = (bookingId: number) => ["setup", bookingId]

/**
 * While the page is open, the partner's changes come in without a reload: on returning to the tab
 * and every 30 seconds (review of PR #8). `bookingId` null means the address is not a session.
 */
export const useSetup = (bookingId: number | null) =>
  useQuery({
    queryKey: setupKey(bookingId ?? 0),
    queryFn: () => api<Setup>(`/bookings/${bookingId}/setup`),
    enabled: bookingId !== null,
    refetchOnWindowFocus: true,
    refetchInterval: 30_000,
  })

/**
 * An answer to a proposal (#54, `proposal`) or to a change to the frozen setup (A12,
 * `setup_proposal`): when it fails and the setup, loaded again, has none open any more (accepted,
 * declined, withdrawn or lapsed meanwhile), its card is gone and the error with it, so `onGone` gets
 * why (review of #62 by CS 2). Only after a 409, in which the server says why: after another error,
 * say an answer to an accepted proposal that went through and got lost, the reload shows what
 * happened, and the error would mislead (review of #69 by CS 2). TanStack v5 awaits an async onError
 * and calls the callbacks of the options also after the card is gone.
 */
type Gone = { open: "proposal" | "setup_proposal"; onGone: (message: string) => void }

async function reloadAfterError(client: QueryClient, bookingId: number, error: Error, gone?: Gone) {
  await client.invalidateQueries({ queryKey: setupKey(bookingId) }) // e.g. it changed meanwhile
  if (!gone || !(error instanceof ApiError) || error.status !== 409) return
  if (!client.getQueryData<Setup>(setupKey(bookingId))?.[gone.open]) gone.onGone(errorMessage(error))
}

/** Saving or agreeing updates the setup in place and refreshes the overview; `gone`: see Gone. */
function useSetupChange<T>(bookingId: number, request: (body: T) => Promise<Setup>, gone?: Gone) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: request,
    onSuccess: (setup) => client.setQueryData(setupKey(bookingId), setup),
    onError: (error) => reloadAfterError(client, bookingId, error, gone),
    onSettled: () => client.invalidateQueries({ queryKey: keys.overview }),
  })
}

export const useSaveSetup = (bookingId: number) =>
  useSetupChange(bookingId, (fields: SetupFields) =>
    api<Setup>(`/bookings/${bookingId}/setup`, { method: "PUT", body: JSON.stringify(fields) }),
  )

export const useAgreeSetup = (bookingId: number) =>
  useSetupChange(bookingId, (version: string) =>
    api<Setup>(`/bookings/${bookingId}/setup/agree`, { method: "POST", body: JSON.stringify({ version }) }),
  )

/** #66: the calendar entry again, after the student declined it in their calendar. */
export const useSendEntryAgain = (bookingId: number) =>
  useSetupChange(bookingId, () => api<Setup>(`/bookings/${bookingId}/calendar-entry`, { method: "POST" }))

/** #54: propose a new start or to cancel; replaces an open proposal. */
export const usePropose = (bookingId: number) =>
  useSetupChange(bookingId, (body: { kind: Proposal["kind"]; start?: string }) =>
    api<Setup>(`/bookings/${bookingId}/proposal`, { method: "POST", body: JSON.stringify(body) }),
  )

/** #54: decline the partner's proposal or withdraw one's own, in the version seen. */
export const useDropProposal = (bookingId: number, onGone: (message: string) => void) =>
  useSetupChange(
    bookingId,
    (createdAt: string) =>
      api<Setup>(`/bookings/${bookingId}/proposal?created_at=${encodeURIComponent(createdAt)}`, { method: "DELETE" }),
    { open: "proposal", onGone },
  )

/**
 * #54: accept the partner's proposal. A new time updates the page; an agreed cancellation goes to the
 * overview with its notice, like useCancelSession (no point).
 */
export function useAcceptProposal(bookingId: number, onGone: (message: string) => void, teams = false) {
  const refresh = useRefresh()
  const client = useQueryClient()
  const navigate = useNavigate()
  return useMutation({
    mutationFn: (createdAt: string) =>
      api<{ cancelled: boolean; setup: Setup | null }>(`/bookings/${bookingId}/proposal/accept`, {
        method: "POST",
        body: JSON.stringify({ created_at: createdAt }),
      }),
    onSuccess: ({ cancelled, setup }) => {
      if (!cancelled) return client.setQueryData(setupKey(bookingId), setup)
      navigate(`/overview?cancelled=0${teams ? "&teams=1" : ""}`)
      client.removeQueries({ queryKey: setupKey(bookingId) })
    },
    onError: (error) => reloadAfterError(client, bookingId, error, { open: "proposal", onGone }),
    onSettled: refresh,
  })
}

/** A12: accept the partner's change to the frozen setup, in the version seen; it applies for both. */
export const useAcceptSetupProposal = (bookingId: number, onGone: (message: string) => void) =>
  useSetupChange(
    bookingId,
    (createdAt: string) =>
      api<Setup>(`/bookings/${bookingId}/setup/proposal/accept`, {
        method: "POST",
        body: JSON.stringify({ created_at: createdAt }),
      }),
    { open: "setup_proposal", onGone },
  )

/** A12: decline the partner's change to the frozen setup or withdraw one's own; the agreed setup stays. */
export const useDropSetupProposal = (bookingId: number, onGone: (message: string) => void) =>
  useSetupChange(
    bookingId,
    (createdAt: string) =>
      api<Setup>(`/bookings/${bookingId}/setup/proposal?created_at=${encodeURIComponent(createdAt)}`, {
        method: "DELETE",
      }),
    { open: "setup_proposal", onGone },
  )

/** #54: end the session for both, then rate it. */
export function useEndSession(bookingId: number) {
  const client = useQueryClient()
  const navigate = useNavigate()
  return useMutation({
    mutationFn: () => api<Setup>(`/bookings/${bookingId}/end`, { method: "POST" }),
    onSuccess: (setup) => {
      client.setQueryData(setupKey(bookingId), setup)
      navigate(`/sessions/${bookingId}/rate`)
    },
    onSettled: () => client.invalidateQueries({ queryKey: keys.overview }),
  })
}

/**
 * Microsoft Teams opens its form for a new meeting, filled in with the time, a title and the
 * partner's address; saving it there invites the partner. No sign-in to Microsoft from our side:
 * HSG lets students grant third-party apps only email and sign-in rights (calendar spike, CS 1).
 * Documented format: learn.microsoft.com, "Deep link to a workflow in Teams".
 */
export function teamsMeetingUrl(setup: Setup, myName?: string): string {
  const end = new Date(Date.parse(setup.start) + setup.duration_minutes * 60_000)
  // Both names: Teams sends the subject unchanged to the partner (review of PR #16 by CS 2).
  const names = [myName, setup.partner.name].filter(Boolean).join(" and ")
  const params = {
    subject: `Sankt Ready: ${label(setup.format)} mock interview, ${names}`,
    startTime: new Date(setup.start).toISOString(),
    endTime: end.toISOString(),
    content: `Booked on Sankt Ready: ${window.location.origin}/sessions/${setup.booking_id}`,
    attendees: setup.partner_email ?? "",
  }
  // encodeURIComponent, not URLSearchParams: Teams does not read "+" as a space.
  const query = Object.entries(params)
    .map(([key, value]) => `${key}=${encodeURIComponent(value)}`)
    .join("&")
  return `https://teams.microsoft.com/l/meeting/new?${query}`
}

/**
 * FR-10: cancel a session, then show the overview with a notice (0 or 1 blacklist point).
 * Navigating here, not in the page: the page loses its session data once the setup is dropped, and
 * a callback passed to mutate() does not run for a component that is gone (fix after own test).
 */
export function useCancelSession(bookingId: number, teams = false) {
  const refresh = useRefresh()
  const client = useQueryClient()
  const navigate = useNavigate()
  return useMutation({
    mutationFn: () => api<{ points: number }>(`/bookings/${bookingId}/cancel`, { method: "POST" }),
    onSuccess: ({ points }) => {
      navigate(`/overview?cancelled=${points}${teams ? "&teams=1" : ""}`)
      client.removeQueries({ queryKey: setupKey(bookingId) })
    },
    onSettled: refresh,
  })
}
