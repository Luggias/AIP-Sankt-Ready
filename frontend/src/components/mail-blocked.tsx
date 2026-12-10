import { MailX } from "lucide-react"
import { useId } from "react"

import { toast } from "@/components/toast"
import { Button } from "@/components/ui/button"
import { errorMessage, useLiftMailBlock, useMe } from "@/lib/auth"
import { formatDate } from "@/lib/time"

/**
 * Runbook, NFR-5 («Abmelden-Link»): Brevo adds its own “Unsubscribe” link to every e-mail, and one click on it stops
 * all of them, bookings and calendar invitations too. Only the app can tell the student (the tick finds the block,
 * app/services/mail_blocks.py); the button takes their own address off Brevo's list.
 */
export function MailBlockedNotice() {
  const id = useId()
  const me = useMe().data
  const lift = useLiftMailBlock()
  if (!me?.mail_blocked_at) return null
  return (
    <section
      aria-labelledby={id}
      className="mb-10 grid max-w-2xl justify-items-start gap-3 rounded-2xl bg-muted px-5 py-4 text-sm"
    >
      <h2 id={id} className="flex items-center gap-2 font-medium">
        <MailX aria-hidden className="size-4 shrink-0" />
        Our e-mails no longer reach you
      </h2>
      <p className="text-muted-foreground">
        Since {formatDate(me.mail_blocked_at)}, our mail service has dropped every e-mail to {me.email}, usually after a
        click on “Unsubscribe” in one of them. You get no e-mails about bookings and changes, no reminders and no calendar
        invitations. E-mails of this time do not come again; your sessions are all on this page.
      </p>
      <Button
        size="sm"
        disabled={lift.isPending}
        onClick={() => lift.mutate(undefined, { onSuccess: () => toast("You receive our e-mails again") })}
      >
        Receive e-mails again
      </Button>
      {lift.isError && (
        <p role="alert" className="text-destructive">
          {errorMessage(lift.error)}
        </p>
      )}
    </section>
  )
}
