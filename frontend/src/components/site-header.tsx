import { Link } from "react-router"

import { Button } from "@/components/ui/button"
import { Logo } from "@/components/logo"

export function SiteHeader() {
  return (
    <header className="mx-auto flex h-16 w-full max-w-[1200px] items-center justify-between px-4 sm:px-6">
      <Link
        to="/"
        className="flex items-center gap-2 rounded-full text-[1.05rem] whitespace-nowrap font-medium tracking-[-0.02em]"
      >
        <Logo className="size-6 text-primary" />
        Sankt Ready
      </Link>
      <nav className="flex items-center gap-1 sm:gap-2">
        <Button asChild variant="ghost">
          <Link to="/login">Anmelden</Link>
        </Button>
        <Button asChild className="hidden sm:inline-flex">
          <Link to="/onboarding">Profil erstellen</Link>
        </Button>
      </nav>
    </header>
  )
}
