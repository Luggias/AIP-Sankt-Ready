import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { api } from "@/lib/api"
import type { Format, Track } from "@/lib/auth"

/** Package G (CS 2): rating a session (FR-13, FR-26), one's ratings (FR-15, FR-16), the blacklist (FR-27). */

/** FR-15: what others see, averages 1-5; null below 3 ratings. Never performance or feedback. */
export interface Scores {
  punctuality: number
  engagement: number
  preparation: number
}

/** FR-13: what the person rating gives. #53: performance is no field any more, it is the mean of the sheet. */
export const RATED_FIELDS = [
  {
    key: "punctuality",
    label: "Punctuality",
    hint: "On time, and ready when the session started.",
  },
  {
    key: "engagement",
    label: "Engagement",
    hint: "How well they interviewed you, and how useful their feedback was.",
  },
  {
    key: "preparation",
    label: "Preparation",
    hint: "Knew the format and brought what was needed.",
  },
] as const

export type ScoreKey = (typeof RATED_FIELDS)[number]["key"]

/** What a rating received shows: the three scores and the performance (private, FR-16; one decimal since #53). */
export const SCORE_FIELDS = [
  ...RATED_FIELDS,
  { key: "performance", label: "Performance", hint: "The mean of the feedback sheet. Only you see it." },
] as const

/**
 * #53, issue #58: the performance the server will store, the mean of the sheet's scores rounded half up to one
 * decimal, like BWL 3's performance_of (3.25 gives 3.3). Whole tenths, so no binary float rounds it the other way.
 */
export function performanceOf(sub: Record<string, SubPoint>): number | null {
  const given = Object.values(sub).flatMap((p) => (p.score ? [p.score] : []))
  if (given.length === 0) return null
  const total = given.reduce((a, b) => a + b, 0)
  return Math.floor((20 * total + given.length) / (2 * given.length)) / 10
}

/**
 * FR-13 (issue #36): the feedback sheet. Per criterion of the session's format and the partner's track a score
 * from 1 to 5 and/or a comment, each optional. The criteria, their anchors and the scale are BWL 3's
 * (domain/ratings_blacklist.py) and come from the server, so there is no second copy here.
 */
export interface SubPoint {
  score?: number | null
  comment?: string | null
}

export interface Criterion {
  label: string
  low: string // what a 1 looks like
  mid: string // a 3
  high: string // a 5
}

export interface SubSheet {
  scale: Record<string, string> // "1", "3", "5"
  comment_max: number
  general: string[] // the general impression, last in every list
  criteria: Record<string, Criterion>
  sheets: Record<Format, Record<Track, string[]>>
}

/** The criteria of a session: personal fit has the same for every track, so it needs none. */
export function sheetFor(sheet: SubSheet, format: Format, track: Track | null) {
  const keys = format === "personal_fit" ? sheet.sheets[format]?.other : track ? sheet.sheets[format]?.[track] : null
  return (keys ?? []).filter((key) => sheet.criteria[key])
}

export interface RatingInput {
  no_show: boolean
  punctuality?: number
  engagement?: number
  preparation?: number
  feedback?: string
  track?: Track
  sub_feedback?: Record<string, SubPoint>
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
  track: Track | null // FR-13: only for the rated student, like performance; none for personal fit
  sub_feedback: Record<string, SubPoint>
}

/** #53: one criterion of the sheet over all ratings received; label and anchors come from the sheet. */
export interface CriterionStat {
  key: string
  mean: number
  count: number
}

/** #53: one of the two weakest criteria (at least 2 scores, a mean below 4), with the newest comments on it. */
export interface Focus extends CriterionStat {
  comments: string[]
  tip: string | null // how to practise it (app/services/practice_tips.py)
  sessions: SessionKind[] // the format and track of every sheet that has it
}

/** #53: a kind of session as the filters of «Book a slot» have it. */
export interface SessionKind {
  format: Format
  track: Track
}

/**
 * #53 (review of #70 by CS 1): the session to book to practise a weak point, of a track the student prepares for. A
 * rating takes the session's track (#49), so a technical session of another track never rates Mental math. The
 * current filter first, then the order of the student's tracks; null if none fits or the point is in every sheet
 * (presence, communication: any session trains it, nothing to suggest).
 */
export function sessionToPractise(
  focus: Focus,
  myTracks: Track[],
  general: string[],
  current?: SessionKind,
): SessionKind | null {
  if (general.includes(focus.key)) return null
  const mine = focus.sessions.filter((s) => myTracks.includes(s.track))
  if (current && mine.some((s) => s.format === current.format && s.track === current.track)) return current
  return [...mine].sort((a, b) => myTracks.indexOf(a.track) - myTracks.indexOf(b.track))[0] ?? null
}

export interface Received {
  scores: Scores | null
  ratings: ReceivedRating[]
  criteria: CriterionStat[] // the best mean first
  focus: Focus[] // the weakest first
  focus_possible: boolean // a point has enough scores: an empty focus then means nothing below 4 (review of #75)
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
  rules: PointRules
}

/** #53: how points work, the values of the domain modules (the page copies none). */
export interface PointRules {
  points: Record<Reason, number>
  late_cancellation_hours: number
  max_points: number
  suspension_days: number
  expiry_days: number
  mutual_free_days: number
  no_show_report_days: number
  no_show_after_minutes: number
}

export const MAX_FEEDBACK = 2000 // app/schemas.py MAX_FEEDBACK

const keys = {
  received: ["ratings", "received"] as const,
  criteria: ["ratings", "criteria"] as const,
  blacklist: ["blacklist"] as const,
}

export const useReceived = () =>
  useQuery({
    queryKey: keys.received,
    queryFn: () => api<Received>("/ratings/received"),
  })

/** FR-13: the same for everyone and fixed while the page is open. */
export const useSubSheet = () =>
  useQuery({
    queryKey: keys.criteria,
    queryFn: () => api<SubSheet>("/ratings/criteria"),
    staleTime: Infinity,
  })

export const useBlacklist = () =>
  useQuery({
    queryKey: keys.blacklist,
    queryFn: () => api<Blacklist>("/blacklist"),
  })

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
