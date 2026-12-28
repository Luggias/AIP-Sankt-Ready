import { type QueryClient, useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useEffect, useState } from "react"
import { useSearchParams } from "react-router"

import { api, ApiError } from "@/lib/api"
import { forgetCallDevices } from "@/lib/call"

export type Track = "consulting" | "law" | "investment_banking" | "private_equity" | "other"
export type Format = "case_study" | "technical" | "personal_fit"
export type Level = "bachelor" | "master" | "phd" | "other" // #120
export type Gpa = "5.5+" | "5.0-5.49" | "<5.0"

/** What the student fills in and confirms (FR-21); the CV upload of CS 2 pre-fills it. */
export interface ProfileDraft {
  name: string
  programme: string // a label from GET /api/programmes or typed (#120)
  level: Level | null // #120: null until chosen; follows from a programme of the list
  semester: number | null // null until entered: no preselection without a CV (FR-22)
  tracks: Track[]
  languages: string[] // ISO 639-1 codes
  gpa: Gpa | null
  internship_firms: string[] // FR-3b: tiers are derived from these on the server
  target_firms: string[]
  other_track: string | null // #51: which track "Other" is, only with "other" in tracks
  linkedin_url: string | null // #51: https://www.linkedin.com/in/… (the server keeps one form)
}

export interface Profile extends ProfileDraft {
  semester: number
  level: Level
  internships_tier1: number
  internships_tier2: number
  internships_tier3: number
}

export interface Me {
  id: number
  email: string
  university: string | null // #120: its name, from the address, so not part of the profile form
  profile: Profile | null
  mail_blocked_at: string | null // Brevo drops our e-mails to the address since then (app/services/mail_blocks.py)
}

export const ME = ["me"] as const

/** The logged-in student, or null for visitors (401). */
export function useMe() {
  return useQuery({
    queryKey: ME,
    queryFn: async () => {
      try {
        return await api<Me>("/me")
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) {
          forgetCallDevices() // nobody logged in, e.g. the session expired while the app was closed
          return null
        }
        throw error
      }
    },
    staleTime: 60_000,
  })
}

export function useLogin() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: { email: string; password: string }) =>
      api<Me>("/auth/login", { method: "POST", body: JSON.stringify(body) }),
    onSuccess: (me) => client.setQueryData(ME, me),
  })
}

/** Router state of "Log out" in the account menu; without it /logout asks first (pages/logout.tsx). */
export const LOGOUT_FROM_MENU = { fromMenu: true }

export function useLogout() {
  return useMutation({
    mutationFn: () => api<void>("/auth/logout", { method: "POST" }),
    // ADR-0006: the names of the devices picked for the video call, also if the logout failed
    // (second review of #34 by CS 2): whoever pressed it wants to leave nothing behind.
    onSettled: () => forgetCallDevices(),
    // A full page load to the landing page drops every cached query of the old session.
    // (Clearing the cache first made protected pages redirect to /login before we left.)
    // replace, not assign: "Back" does not land on /logout again, which would log out a second
    // time and show an error (review of #18). Earlier pages of the old session stay in the
    // history; restored from the back/forward cache, they reload (lib/reload-from-cache.ts).
    onSuccess: () => window.location.replace("/"),
  })
}

/** #52: delete one's own account with the password; then, like the logout, a full page load to "/". */
export function useDeleteAccount() {
  return useMutation({
    mutationFn: (password: string) => api<void>("/me", { method: "DELETE", body: JSON.stringify({ password }) }),
    onSuccess: () => {
      forgetCallDevices()
      window.location.replace("/")
    },
  })
}

/** «Receive e-mails again»: takes one's own address off Brevo's block list (components/mail-blocked.tsx). */
export function useLiftMailBlock() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: () => api<Me>("/me/mail-block", { method: "DELETE" }),
    onSuccess: (me) => client.setQueryData(ME, me),
  })
}

export function useConfirm() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: { token: string; password: string }) =>
      api<Me>("/auth/confirm", { method: "POST", body: JSON.stringify(body) }),
    onSuccess: (me) => client.setQueryData(ME, me),
  })
}

const UNREACHABLE = "The server is not reachable. Try again in a moment."

/** Readable message from an API error: FastAPI sends a string or a list of field errors. */
export function errorMessage(error: unknown): string {
  // fetch() throws a TypeError, not an ApiError, when there is no answer at all (review of
  // package B: the old check for status 0 could never match).
  if (error instanceof TypeError) return UNREACHABLE
  if (error instanceof ApiError) {
    if (typeof error.detail === "string") return error.detail
    if (Array.isArray(error.detail) && error.detail[0]?.msg) {
      return String(error.detail[0].msg).replace(/^Value error, /, "")
    }
    if (error.status >= 500) return UNREACHABLE
  }
  return "Something went wrong. Try again."
}

/**
 * A 401 while the app thinks someone is logged in means the session ended (expired, logged
 * out elsewhere, password reset). Forget the user, so RequireAuth sends them to the login, and the
 * devices of the video call (ADR-0006).
 */
export function forgetUserOnSessionEnd(client: QueryClient, error: unknown) {
  if (error instanceof ApiError && error.status === 401 && client.getQueryData(ME)) {
    client.setQueryData(ME, null)
    forgetCallDevices()
  }
}

export const MIN_PASSWORD = 10 // FR-24

/** Only same-site paths, so ?next= cannot send people to another website. */
export function safeNext(next: string | null, fallback = "/overview") {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : fallback
}

/** Read ?token= once and remove it from the address bar (and so from the browser history). */
export function useTokenFromUrl() {
  const [params] = useSearchParams()
  const [token] = useState(() => params.get("token"))
  useEffect(() => {
    if (token) window.history.replaceState(null, "", window.location.pathname)
  }, [token])
  return token
}
