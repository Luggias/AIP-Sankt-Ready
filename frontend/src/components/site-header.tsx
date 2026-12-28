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
import { NAV } from "@/lib/nav"
import { useUnread } from "@/lib/partners"
import { cn } from "@/lib/utils"

export function SiteHeader() {
  const me = useMe()

  return (
    <header className="mx-auto flex h-16 w-full max-w-[1200px] items-center justify-between gap-x-4 px-4 sm:px-6">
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
          <nav aria-label="Main" className="ml-auto hidden items-center gap-1 sm:flex">
            {NAV.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  cn(
                    "rounded-full px-3 py-2 text-sm whitespace-nowrap transition-colors hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none",
                    // the current page as a quiet pill, the same shape as hover (design review of CS 2)
                    isActive ? "bg-muted font-medium text-foreground" : "text-muted-foreground",
                  )
                }
              >
                {item.label}
                {item.to === "/partners" && <Unread className="ml-1.5" />}
              </NavLink>
            ))}
          </nav>
          <TabBar />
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

/**
 * Phones: the main links float at the bottom, in reach of the thumb, on the same glass as "Trusted by" on
 * the start page (feedback CS 1, 14.12.2026). `data-tab-bar` makes room for it on the page (index.css).
 */
function TabBar() {
  return (
    <nav
      aria-label="Main"
      data-tab-bar
      className="fixed inset-x-4 bottom-[calc(0.75rem+env(safe-area-inset-bottom))] z-40 mx-auto max-w-sm rounded-full border border-white/60 bg-white/50 p-1.5 backdrop-blur-md sm:hidden"
    >
      <ul className="flex gap-1">
        {NAV.map(({ to, label, icon: Icon }) => (
          <li key={to} className="flex-1">
            <NavLink
              to={to}
              className={({ isActive }) =>
                cn(
                  "relative flex flex-col items-center gap-0.5 rounded-full px-2 py-1.5 text-[0.6875rem] leading-tight whitespace-nowrap transition-colors focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none",
                  // the current page in the colours of the account button; the others in full ink, so they
                  // stay readable (about 4.7:1) where the bar floats over the plum footer (review CS 1 on #110)
                  isActive ? "bg-accent/85 font-medium text-accent-foreground" : "text-foreground active:bg-white/60",
                )
              }
            >
              <Icon aria-hidden className="size-5" />
              {label}
              {to === "/partners" && <Unread className="absolute top-0.5 left-1/2 ml-1" />}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  )
}

/** #91: how many messages of partners are unread; nothing without any. */
function Unread({ className }: { className?: string }) {
  const n = useUnread().data?.unread ?? 0
  if (!n) return null
  return (
    <span
      className={cn(
        "inline-grid h-4 min-w-4 place-items-center rounded-full bg-primary px-1 text-[0.625rem] leading-none font-semibold text-primary-foreground tabular-nums",
        className,
      )}
    >
      <span aria-hidden>{n > 99 ? "99+" : n}</span>
      <span className="sr-only"> ({n} unread)</span>
    </span>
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
        {/* #53, decision Lukas 8.12.2026: the ratings under the profile, so the main links stay few (four since #91) */}
        <DropdownMenuItem onSelect={() => go("/ratings")}>
          <Star />
          Ratings
        </DropdownMenuItem>
        {/* #50: from the main links into the menu, between the profile and the blacklist. */}
        <DropdownMenuItem onSelect={() => go("/calendar")}>
          <CalendarDays />
          Calendar
        </DropdownMenuItem>
        {/* FR-27: one's points; in the menu, so the four main links fit on phones. */}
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
