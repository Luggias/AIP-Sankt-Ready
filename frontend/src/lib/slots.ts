import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { api } from "@/lib/api"

export interface Person {
  id: number
  name: string
  programme: string
  tracks: string[]
  formats: string[]
  languages: string[]
  target_firms: string[]
}

export interface MySlot {
  id: number
  start: string
  duration_minutes: number
  online: boolean
  booked: boolean
  booked_by: Person | null
}

export interface OpenSlot {
  id: number
  start: string
  duration_minutes: number
  online: boolean
  owner: Person
}

export interface Session {
  id: number
  start: string
  duration_minutes: number
  online: boolean
  role: "booker" | "owner"
  partner: Person
}

export const DURATIONS = [30, 45, 60, 90] // same as app/schemas.py SLOT_DURATIONS

const keys = { mine: ["slots", "mine"], open: ["slots", "open"], overview: ["overview"] }

export const useMySlots = () => useQuery({ queryKey: keys.mine, queryFn: () => api<MySlot[]>("/slots/mine") })
export const useOpenSlots = () => useQuery({ queryKey: keys.open, queryFn: () => api<OpenSlot[]>("/slots/open") })
export const useOverview = () =>
  useQuery({ queryKey: keys.overview, queryFn: () => api<{ upcoming: Session[]; past: Session[] }>("/overview") })

/** After any change, everything that shows slots or sessions is fetched again. */
function useRefresh() {
  const client = useQueryClient()
  return () => {
    client.invalidateQueries({ queryKey: ["slots"] })
    client.invalidateQueries({ queryKey: keys.overview })
  }
}

export function usePublishSlot() {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: (body: { start: string; duration_minutes: number; online: boolean }) =>
      api<MySlot>("/slots", { method: "POST", body: JSON.stringify(body) }),
    onSuccess: refresh,
  })
}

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
    mutationFn: (slotId: number) => api<Session>("/bookings", { method: "POST", body: JSON.stringify({ slot_id: slotId }) }),
    onSettled: refresh, // also after "already booked": the list must drop that slot
  })
}

const LABELS: Record<string, string> = {
  consulting: "Consulting",
  law: "Law",
  investment_banking: "Investment Banking",
  private_equity: "Private Equity",
  other: "Other",
  case_study: "Case study",
  technical: "Technical",
  personal_fit: "Personal fit",
}
export const label = (value: string) => LABELS[value] ?? value
