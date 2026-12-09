import { CalendarDays, LogOut, ShieldAlert, Star, UserRound } from "lucide-react"
import { useRef } from "react"
import { Link, NavLink, useLocation, useNavigate } from "react-router"

import { Logo } from "@/components/logo"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { LOGOUT_FROM_MENU, type Me, useMe } from "@/lib/auth"
import { cn } from "@/lib/utils"

// The calendar is in the account menu since #50 (weekly of 2.12.2026): set up once, rarely opened.
const NAV = [
  { to: "/overview", label: "Overview" },
  { to: "/find", label: "Book a slot" },
  { to: "/slots", label: "Publish slots" },
]

export function SiteHeader() {
  const me = useMe()

  return (
    <header className="mx-auto flex min-h-16 w-full max-w-[1200px] flex-wrap items-center justify-between gap-x-4 px-4 py-2 sm:flex-nowrap sm:px-6 sm:py-0">
      {/* the logo always leads to the start page; the overview has its own link in the nav (feedback CS 1, 9.12.2026) */}
      <Link
        to="/"
        className="flex items-center gap-2 rounded-full text-[1.05rem] whitespace-nowrap font-medium tracking-[-0.02em]"
      >
        <Logo className="size-6 text-primary" />
        Sankt Ready
      </Link>
      {me.data ? (
        <>
          {/* Phones: the links get their own row under the logo and the account button, so nothing overflows. */}
          <nav
            aria-label="Main"
            className="order-last -mx-2 flex w-[calc(100%+1rem)] items-center sm:order-none sm:mx-0 sm:ml-auto sm:w-auto sm:gap-1"
          >
            {NAV.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  cn(
                    // Phones: less padding, so the links fit on 360 px also with "Publish slots" (#49).
                    "rounded-full px-2 py-2 text-sm whitespace-nowrap transition-colors hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none sm:px-3",
                    // the current page as a quiet pill, the same shape as hover (design review of CS 2)
                    isActive ? "bg-muted font-medium text-foreground" : "text-muted-foreground",
                  )
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
          {/* After the links in the DOM, so the keyboard order matches what you see on a laptop. */}
          <AccountMenu me={me.data} />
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

/** "Mia Muster" -> "MM"; without a profile the first letter of the address. */
function initials(me: Me): string {
  const parts = (me.profile?.name ?? "").trim().split(/\s+/).filter(Boolean)
  if (parts.length === 0) return me.email.charAt(0).toUpperCase()
  const first = parts[0].charAt(0)
  const last = parts.length > 1 ? parts[parts.length - 1].charAt(0) : ""
  return (first + last).toUpperCase()
}

/** Round button with the initials; opens a menu with the profile and logging out. */
function AccountMenu({ me }: { me: Me }) {
  const navigate = useNavigate()
  // The button is marked while one of its pages is open, as the main links are.
  const path = useLocation().pathname
  const onMenuPage = ["/profile", "/ratings", "/calendar", "/blacklist"].some((page) => path.startsWith(page))
  // After choosing an entry the menu puts the focus back on its button, also when the page has
  // just opened its "Leave without saving?" dialog; the dialog keeps it instead (review of PR #18).
  const leaving = useRef(false)
  const go = (to: string, state?: unknown) => {
    leaving.current = true
    navigate(to, { state })
  }

  return (
    <DropdownMenu modal={false}>
      <DropdownMenuTrigger
        aria-label="Account menu"
        className={cn(
          // 40 px on phones (easy to tap), 36 px from sm up like the other header buttons.
          "flex size-10 shrink-0 items-center justify-center rounded-full bg-accent text-sm font-medium text-accent-foreground transition-colors hover:bg-accent/80 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none data-[state=open]:ring-2 data-[state=open]:ring-ring sm:size-9",
          onMenuPage && "ring-2 ring-primary/40",
        )}
      >
        {initials(me)}
      </DropdownMenuTrigger>
      <DropdownMenuContent
        onCloseAutoFocus={(event) => {
          if (leaving.current) event.preventDefault()
          leaving.current = false
        }}
      >
        <DropdownMenuLabel className="flex flex-col gap-0.5">
          {me.profile?.name && <span className="truncate font-medium">{me.profile.name}</span>}
          <span className="truncate text-xs text-muted-foreground">{me.email}</span>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => go("/profile")}>
          <UserRound />
          Profile
        </DropdownMenuItem>
        {/* #53, decision Lukas 8.12.2026: the ratings under the profile, so the main links stay three */}
        <DropdownMenuItem onSelect={() => go("/ratings")}>
          <Star />
          Ratings
        </DropdownMenuItem>
        {/* #50: from the main links into the menu, between the profile and the blacklist. */}
        <DropdownMenuItem onSelect={() => go("/calendar")}>
          <CalendarDays />
          Calendar
        </DropdownMenuItem>
        {/* FR-27: one's points; in the menu, so the main links stay short on phones. */}
        <DropdownMenuItem onSelect={() => go("/blacklist")}>
          <ShieldAlert />
          Blacklist
        </DropdownMenuItem>
        {/* Through the router: a page with unsaved changes asks first (review of PR #18, CS 1). */}
        <DropdownMenuItem onSelect={() => go("/logout", LOGOUT_FROM_MENU)}>
          <LogOut />
          Log out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
