import { useQuery } from "@tanstack/react-query"

import { api } from "@/lib/api"

/* #120: the universities whose addresses may register (domain/universities.py). */

export interface University {
  name: string
  domains: string[]
}

/** Where to ask for another university, and for everything in the privacy policy. Forwarded by
 *  Forward Email to the inboxes of CS 1 and CS 2 (runbook, «Eigene Domain»). */
export const CONTACT_EMAIL = "hello@sanktready.ch"

export function useUniversities() {
  return useQuery({
    queryKey: ["universities"],
    queryFn: () => api<University[]>("/universities"),
    staleTime: Infinity,
  })
}

/** The university of an address: exactly one of its domains, as the server decides. */
export function universityOf(email: string, universities: University[]): University | undefined {
  const at = email.lastIndexOf("@")
  if (at < 1) return undefined
  const domain = email.slice(at + 1).trim().toLowerCase()
  return universities.find((u) => u.domains.includes(domain))
}
