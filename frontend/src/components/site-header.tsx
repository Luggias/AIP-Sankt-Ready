import { LogOut, UserRound } from "lucide-react"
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
import { type Me, useLogout, useMe } from "@/lib/auth"
import { cn } from "@/lib/utils"

const NAV = [
  { to: "/overview", label: "Overview" },
  { to: "/find", label: "Book a slot" },
  { to: "/slots", label: "My slots" },
]

export function SiteHeader() {
  const me = useMe()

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
          {/* Phones: the links get their own row under the logo and the account button. */}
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
  const logout = useLogout()
  const navigate = useNavigate()
  const onProfile = useLocation().pathname.startsWith("/profile")

  return (
    <DropdownMenu modal={false}>
      <DropdownMenuTrigger
        aria-label="Account menu"
        className={cn(
          // 40 px on phones (easy to tap), 36 px from sm up like the other header buttons.
          "flex size-10 shrink-0 items-center justify-center rounded-full bg-accent text-sm font-medium text-accent-foreground transition-colors hover:bg-accent/80 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none data-[state=open]:ring-2 data-[state=open]:ring-ring sm:size-9",
          onProfile && "ring-2 ring-primary/40",
        )}
      >
        {initials(me)}
      </DropdownMenuTrigger>
      <DropdownMenuContent>
        <DropdownMenuLabel className="flex flex-col gap-0.5">
          {me.profile?.name && <span className="truncate font-medium">{me.profile.name}</span>}
          <span className="truncate text-xs text-muted-foreground">{me.email}</span>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => navigate("/profile")}>
          <UserRound />
          Profile
        </DropdownMenuItem>
        <DropdownMenuItem disabled={logout.isPending} onSelect={() => logout.mutate()}>
          <LogOut />
          Log out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
