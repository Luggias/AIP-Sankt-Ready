import { Link, NavLink } from "react-router"

import { Logo } from "@/components/logo"
import { Button } from "@/components/ui/button"
import { useLogout, useMe } from "@/lib/auth"
import { cn } from "@/lib/utils"

const NAV = [
  { to: "/overview", label: "Overview" },
  { to: "/find", label: "Book a slot" },
  { to: "/slots", label: "My slots" },
  { to: "/profile", label: "Profile" },
]

export function SiteHeader() {
  const me = useMe()
  const logout = useLogout()

  return (
    <header className="mx-auto flex min-h-16 w-full max-w-[1200px] flex-wrap items-center justify-between gap-x-4 px-4 py-2 sm:flex-nowrap sm:px-6 sm:py-0">
      <Link
        to={me.data ? "/overview" : "/"}
        className="flex items-center gap-2 rounded-full text-[1.05rem] whitespace-nowrap font-medium tracking-[-0.02em]"
      >
        <Logo className="size-6 text-primary" />
        Sankt Ready
      </Link>
      {me.data ? (
        <>
          {/* Phones: the three links get their own row under the logo, so nothing overflows. */}
          <nav
            aria-label="Main"
            className="order-last -mx-3 flex w-[calc(100%+1.5rem)] items-center gap-1 sm:order-none sm:mx-0 sm:ml-auto sm:w-auto"
          >
            {NAV.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  cn(
                    "rounded-full px-3 py-2 text-sm whitespace-nowrap transition-colors hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none",
                    isActive ? "font-medium text-foreground" : "text-muted-foreground",
                  )
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
          {/* After the links in the DOM, so the keyboard order matches what you see on a laptop. */}
          <Button variant="ghost" disabled={logout.isPending} onClick={() => logout.mutate()}>
            Log out
          </Button>
        </>
      ) : (
        <nav className="flex items-center gap-1 sm:gap-2">
          <Button asChild variant="ghost">
            <Link to="/login">Log in</Link>
          </Button>
          <Button asChild className="hidden sm:inline-flex">
            <Link to="/onboarding">Create profile</Link>
          </Button>
        </nav>
      )}
    </header>
  )
}
