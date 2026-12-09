import { Link } from "react-router"

/** On every page except the call, so imprint and privacy policy are always one click away. */
export function SiteFooter() {
  return (
    <footer className="mx-auto w-full max-w-[1200px] px-4 py-12 text-sm text-muted-foreground sm:px-6">
      <div className="flex flex-col gap-4 border-t pt-8 sm:flex-row sm:justify-between">
        <p className="max-w-xl">
          Sankt Ready is a student project in the course “AI for Programming” at the University of
          St. Gallen. It is not an official HSG service.
        </p>
        <div className="flex flex-col gap-2 sm:items-end">
          <nav aria-label="Legal" className="flex gap-5">
            <Link to="/imprint" className="hover:text-foreground">
              Imprint
            </Link>
            <Link to="/privacy" className="hover:text-foreground">
              Privacy policy
            </Link>
          </nav>
          <p>© 2026 Sankt Ready</p>
        </div>
      </div>
    </footer>
  )
}
