import { ChevronRight } from "lucide-react"
import { Link } from "react-router"

import { AppShell, EmptyState } from "@/components/app-shell"
import { Avatar } from "@/components/avatar"
import { Loading } from "@/components/loading"
import { errorMessage } from "@/lib/auth"
import { type Partner, usePartners } from "@/lib/partners"
import { formatShortDate } from "@/lib/time"

/** #91: everyone one had a session with, the one with the newest message or session first. */
export function PartnersPage() {
  const partners = usePartners()
  return (
    <AppShell
      title="Partners"
      intro="Everyone you had a session with. Write to them, for example to practise again."
    >
      {partners.isPending && <Loading label="Loading your partners…" />}
      {partners.isError && <p className="text-destructive">{errorMessage(partners.error)}</p>}
      {partners.data?.length === 0 && (
        <EmptyState title="No partners yet">
          After your first session, your partner shows up here.{" "}
          <Link to="/find" className="text-foreground underline underline-offset-4">
            Book a slot
          </Link>
        </EmptyState>
      )}
      {!!partners.data?.length && (
        <ul className="max-w-3xl divide-y border-y">
          {partners.data.map((partner) => (
            <Row key={partner.person.id} partner={partner} />
          ))}
        </ul>
      )}
    </AppShell>
  )
}

function Row({ partner: { person, sessions, last_session, last_message, unread } }: { partner: Partner }) {
  return (
    <li className="py-1.5">
      <Link
        to={`/partners/${person.id}`}
        className="-mx-3 grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-x-3 rounded-2xl px-3 py-2.5 transition-colors duration-(--t1) hover:bg-muted focus-visible:bg-muted focus-visible:outline-none"
      >
        <Avatar name={person.name} />
        <span className="grid min-w-0 gap-1">
          <span className="truncate font-medium">{person.name}</span>
          <span className="truncate text-sm text-muted-foreground">
            {last_message
              ? `${last_message.mine ? "You: " : ""}${last_message.text}`
              : `${sessions === 1 ? "1 session" : `${sessions} sessions`}, last on ${formatShortDate(last_session)}`}
          </span>
        </span>
        <span className="flex items-center gap-3">
          {unread > 0 && (
            <span className="rounded-full bg-primary px-2 py-0.5 text-xs font-medium text-primary-foreground">
              {unread} new
            </span>
          )}
          <ChevronRight aria-hidden className="go-arrow size-4 text-muted-foreground" />
        </span>
      </Link>
    </li>
  )
}
