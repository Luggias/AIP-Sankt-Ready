import { Link } from "react-router"

import { SiteHeader } from "@/components/site-header"
import { Button } from "@/components/ui/button"

/** Stand-in for pages of later packages (login and onboarding follow in package B). */
export function PlaceholderPage({ title }: { title: string }) {
  return (
    <div className="min-h-svh">
      <SiteHeader />
      <main className="mx-auto max-w-[1200px] px-4 py-24 sm:px-6">
        <h1 className="text-title font-normal">{title}</h1>
        <p className="mt-4 max-w-md text-muted-foreground">
          This page is still being built. Check back soon.
        </p>
        <Button asChild variant="outline" className="mt-8">
          <Link to="/">Back to home</Link>
        </Button>
      </main>
    </div>
  )
}

export function NotFoundPage() {
  return (
    <div className="min-h-svh">
      <SiteHeader />
      <main className="mx-auto max-w-[1200px] px-4 py-24 sm:px-6">
        <h1 className="text-title font-normal">This page does not exist.</h1>
        <p className="mt-4 max-w-md text-muted-foreground">
          Check the address or go back to the home page.
        </p>
        <Button asChild variant="outline" className="mt-8">
          <Link to="/">Back to home</Link>
        </Button>
      </main>
    </div>
  )
}
