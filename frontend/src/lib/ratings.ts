import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { api } from "@/lib/api"
import type { Format } from "@/lib/auth"

/** Package G (CS 2): rating a session (FR-13, FR-26), one's ratings (FR-15, FR-16), the blacklist (FR-27). */

/** FR-15: what others see, averages 1-5; null below 3 ratings. Never performance or feedback. */
export interface Scores {
  punctuality: number
  engagement: number
  preparation: number
}

export const SCORE_FIELDS = [
  { key: "punctuality", label: "Punctuality", hint: "On time, and ready when the session started." },
  { key: "engagement", label: "Engagement", hint: "How well they interviewed you, and how useful their feedback was." },
  { key: "preparation", label: "Preparation", hint: "Knew the format and brought what was needed." },
  { key: "performance", label: "Performance", hint: "How they did in the interview. Only they see this." },
] as const

export type ScoreKey = (typeof SCORE_FIELDS)[number]["key"]

export interface RatingInput {
  no_show: boolean
  punctuality?: number
  engagement?: number
  preparation?: number
  performance?: number
  feedback?: string
}

export interface ReceivedRating {
  session_start: string
  format: Format
  submitted_at: string
  no_show: boolean
  punctuality: number | null
  engagement: number | null
  preparation: number | null
  performance: number | null
  feedback: string
}

export interface Received {
  scores: Scores | null
  ratings: ReceivedRating[]
}

export type Reason = "late_cancellation" | "no_show"

export interface BlacklistPoint {
  at: string
  reason: Reason
  points: number
  counted: number // what it added (BWL 3's status)
  not_counted_because: "suspension" | "free_mutual" | null
  mutual: boolean
  session_start: string
  format: Format
  partner: string
}

export interface Blacklist {
  points: number
  suspended_until: string | null
  provisional_until: string | null
  history: BlacklistPoint[]
}

export const MAX_FEEDBACK = 2000 // app/schemas.py MAX_FEEDBACK
export const MAX_POINTS = 3 // domain/ratings_blacklist.py: suspended with more than this

const keys = { received: ["ratings", "received"] as const, blacklist: ["blacklist"] as const }

export const useReceived = () => useQuery({ queryKey: keys.received, queryFn: () => api<Received>("/ratings/received") })

export const useBlacklist = () => useQuery({ queryKey: keys.blacklist, queryFn: () => api<Blacklist>("/blacklist") })

/** FR-13: sent once; there is no way to change it afterwards (NFR-4). */
export function useRate(bookingId: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: RatingInput) =>
      api<{ booking_id: number; no_show: boolean }>(`/bookings/${bookingId}/rating`, {
        method: "POST",
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["overview"] })
      client.invalidateQueries({ queryKey: keys.received }) // the other's rating may show now
    },
  })
}

/** "4.3" for an average, as on the search results. */
export const formatScore = (value: number) => value.toFixed(1)
