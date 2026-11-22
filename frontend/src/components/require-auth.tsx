import type { ReactNode } from "react"
import { Navigate, useLocation } from "react-router"

import { useMe } from "@/lib/auth"

/**
 * Pages for logged-in students. The real protection is on the server (NFR-1, every /api route
 * answers 401); this only sends visitors to the login instead of showing an empty page.
 */
export function RequireAuth({ children }: { children: ReactNode }) {
  const me = useMe()
  const location = useLocation()
  if (me.isPending) return null
  if (!me.data) {
    const next = encodeURIComponent(location.pathname + location.search)
    return <Navigate to={`/login?next=${next}`} replace />
  }
  return children
}
