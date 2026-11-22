import { Link } from "react-router"

import { Logo } from "@/components/logo"
import { Button } from "@/components/ui/button"
import { useLogout, useMe } from "@/lib/auth"

export function SiteHeader() {
  const me = useMe()
  const logout = useLogout()

  return (
    <header className="mx-auto flex h-16 w-full max-w-[1200px] items-center justify-between px-4 sm:px-6">
      <Link
        to={me.data ? "/overview" : "/"}
        className="flex items-center gap-2 rounded-full text-[1.05rem] whitespace-nowrap font-medium tracking-[-0.02em]"
      >
        <Logo className="size-6 text-primary" />
        Sankt Ready
      </Link>
      <nav className="flex items-center gap-1 sm:gap-2">
        {me.data ? (
          <Button
            variant="ghost"
            disabled={logout.isPending}
            onClick={() => logout.mutate()}
          >
            Log out
          </Button>
        ) : (
          <>
            <Button asChild variant="ghost">
              <Link to="/login">Log in</Link>
            </Button>
            <Button asChild className="hidden sm:inline-flex">
              <Link to="/onboarding">Create profile</Link>
            </Button>
          </>
        )}
      </nav>
    </header>
  )
}
