import { Trash2 } from "lucide-react"
import { type FormEvent, useState } from "react"

import { Field, FormError } from "@/components/form"
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { errorMessage, useDeleteAccount } from "@/lib/auth"

/**
 * #52 (weekly of 2.12.2026): at the bottom of the profile page. The dialog says what happens and asks
 * for the password, so a session left open on someone else's laptop cannot delete the account.
 */
export function DeleteAccount() {
  const [open, setOpen] = useState(false)
  const [password, setPassword] = useState("")
  const remove = useDeleteAccount()

  function change(next: boolean) {
    setOpen(next)
    if (!next) {
      setPassword("")
      remove.reset()
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (password) remove.mutate(password)
  }

  return (
    <section aria-labelledby="delete-account" className="mt-16 grid max-w-2xl justify-items-start gap-3 border-t pt-8">
      <h2 id="delete-account" className="text-base font-medium">
        Delete account
      </h2>
      <p className="text-sm text-muted-foreground">
        Your profile, calendars, messages, the files you added and the scores and feedback you received are deleted, and
        your coming sessions are cancelled.
      </p>
      <Button variant="destructive" onClick={() => change(true)}>
        <Trash2 aria-hidden />
        Delete account…
      </Button>

      <AlertDialog open={open} onOpenChange={change}>
        <AlertDialogContent>
          <form onSubmit={submit} className="grid gap-4">
            <AlertDialogTitle>Delete your account?</AlertDialogTitle>
            <AlertDialogDescription asChild>
              <div className="grid gap-2 text-sm">
                <ul className="grid list-disc gap-1.5 pl-5">
                  <li>
                    Your coming sessions are cancelled, and your partners get an e-mail. Less than 24 hours before a
                    session, this gives a blacklist point as usual.
                  </li>
                  <li>Your profile, free slots, calendars and the files you added to sessions are deleted.</li>
                  <li>All messages between you and your partners are deleted, for them as well.</li>
                  <li>
                    The scores and feedback of the ratings you received are deleted; that a rating was given, and a
                    no-show report, stay.
                  </li>
                  <li>
                    Past sessions and the ratings you gave stay for your partners, shown as “Deleted account”.
                  </li>
                  <li>
                    Blacklist points stay with your address while they count, and until 7 days after your last
                    session, when a no-show can still be reported. If you sign up again with it, they come back, and so
                    does a suspension.
                  </li>
                  <li>Backups of the database are kept for 7 days.</li>
                </ul>
              </div>
            </AlertDialogDescription>
            <Field
              label="Your password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
            <FormError>{remove.isError && errorMessage(remove.error)}</FormError>
            <div className="flex flex-wrap justify-end gap-2">
              <AlertDialogCancel asChild>
                <Button type="button" variant="ghost">
                  Keep my account
                </Button>
              </AlertDialogCancel>
              <Button type="submit" variant="destructive" disabled={!password || remove.isPending}>
                <Trash2 aria-hidden />
                {remove.isPending ? "Deleting…" : "Delete account"}
              </Button>
            </div>
          </form>
        </AlertDialogContent>
      </AlertDialog>
    </section>
  )
}
