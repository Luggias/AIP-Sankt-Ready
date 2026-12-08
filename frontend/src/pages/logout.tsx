import { ArrowLeft } from "lucide-react"
import { useEffect, useRef } from "react"
import { Link, useLocation } from "react-router"

import { Button } from "@/components/ui/button"
import { errorMessage, LOGOUT_FROM_MENU, useLogout } from "@/lib/auth"

/**
 * "Log out" leads here through the router instead of logging out right away (review of PR #18 by
 * CS 1): a page with unsaved changes (the profile) asks first with its useBlocker, like for any
 * other link. Only once the user has left it does this page end the session; the full page load
 * that follows finds no form any more, so the browser does not ask a second time.
 *
 * Opened any other way (typed, or a link from another site) it only offers a button: otherwise
 * any website could log our users out with a link to /logout.
 */
export function LogoutPage() {
  const logout = useLogout()
  const fromMenu = (useLocation().state as typeof LOGOUT_FROM_MENU | null)?.fromMenu === true
  const started = useRef(false) // StrictMode runs the effect twice in development

  useEffect(() => {
    if (!fromMenu || started.current) return
    started.current = true
    logout.mutate()
  }, [fromMenu, logout])

  return (
    <main className="mx-auto max-w-[1200px] px-4 py-24 sm:px-6">
      {logout.isError ? (
        <div className="grid justify-items-start gap-4">
          <p className="text-destructive">{errorMessage(logout.error)}</p>
          <Button asChild variant="outline">
            <Link to="/overview">
              <ArrowLeft aria-hidden />
              Back to the overview
            </Link>
          </Button>
        </div>
      ) : fromMenu || logout.isPending || logout.isSuccess ? (
        <p className="text-muted-foreground">Logging out…</p>
      ) : (
        <div className="grid justify-items-start gap-4">
          <h1 className="text-title font-normal">Log out of Sankt Ready?</h1>
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => logout.mutate()}>Log out</Button>
            <Button asChild variant="ghost">
              <Link to="/overview">
              <ArrowLeft aria-hidden />
              Back to the overview
            </Link>
            </Button>
          </div>
        </div>
      )}
    </main>
  )
}
