import { Link, useSearchParams } from "react-router"

import { SiteHeader } from "@/components/site-header"
import { Button } from "@/components/ui/button"
import { useMe } from "@/lib/auth"

/** FR-25: right after the account is created, ask for slots. The slot form follows in package D. */
export function SlotsPage() {
  const [params] = useSearchParams()
  const me = useMe()
  const firstName = me.data?.profile?.name.split(" ")[0]
  return (
    <div className="min-h-svh">
      <SiteHeader />
      <main className="mx-auto max-w-[1200px] px-4 py-16 sm:px-6 sm:py-24">
        <h1 className="max-w-2xl text-title font-normal text-balance">
          {params.get("welcome") ? `Welcome, ${firstName ?? "and thanks"}. Now publish your first slots.` : "Your slots"}
        </h1>
        <p className="mt-5 max-w-xl leading-relaxed text-muted-foreground">
          Others can only book you when you have open slots. Choose a few times in the coming weeks when you
          can do a mock interview.
        </p>
        <p className="mt-8 max-w-xl rounded-2xl bg-card px-5 py-4 text-sm text-muted-foreground">
          Publishing slots is still being built. Check back soon.
        </p>
        <Button asChild variant="outline" className="mt-8">
          <Link to="/overview">Go to overview</Link>
        </Button>
      </main>
    </div>
  )
}

export function OverviewPage() {
  const me = useMe()
  return (
    <div className="min-h-svh">
      <SiteHeader />
      <main className="mx-auto max-w-[1200px] px-4 py-16 sm:px-6 sm:py-24">
        <h1 className="text-title font-normal">Overview</h1>
        <p className="mt-5 max-w-xl leading-relaxed text-muted-foreground">
          Logged in as {me.data?.email}. Your upcoming bookings and past sessions appear here.
        </p>
        <Button asChild className="mt-8">
          <Link to="/slots">Publish slots</Link>
        </Button>
      </main>
    </div>
  )
}
