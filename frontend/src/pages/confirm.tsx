import { type FormEvent, useState } from "react"
import { Link, useNavigate } from "react-router"

import { AuthLayout } from "@/components/auth-layout"
import { Field, FormError } from "@/components/form"
import { Button } from "@/components/ui/button"
import { ApiError } from "@/lib/api"
import { errorMessage, useConfirm, useTokenFromUrl } from "@/lib/auth"
import { clearOnboardingDraft } from "@/lib/onboarding-draft"

/**
 * FR-2, FR-23: the link from the e-mail lands here. The student confirms with the password they
 * chose when signing up, and only then the account is created.
 *
 * - The password (review of PR #3 by CS 2): without it, someone could register a stranger's
 *   address with their own password, and the stranger's click would create an account that the
 *   other person can log in to.
 * - A form, not a request on page load: HSG Outlook (Microsoft Safe Links) opens links from
 *   e-mails in a browser that runs JavaScript, before the student does. It does not fill in forms.
 */
export function ConfirmPage() {
  const token = useTokenFromUrl()
  const navigate = useNavigate()
  const confirm = useConfirm()
  const [password, setPassword] = useState("")

  // Wrong password: stay on the form. Anything else (expired, used, too many tries): link is dead.
  const wrongPassword =
    confirm.error instanceof ApiError &&
    typeof confirm.error.detail === "string" &&
    confirm.error.detail.includes("password")

  if (!token || (confirm.isError && !wrongPassword)) {
    return (
      <AuthLayout
        title="This link does not work"
        intro={
          confirm.isError
            ? `${errorMessage(confirm.error)} Links are valid for 24 hours and work once. If you already confirmed, log in.`
            : "Open the link from the e-mail again."
        }
      >
        <div className="flex flex-wrap gap-3">
          <Button asChild>
            <Link to="/login">Log in</Link>
          </Button>
          <Button asChild variant="outline">
            <Link to="/onboarding">Create profile again</Link>
          </Button>
        </div>
      </AuthLayout>
    )
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    confirm.mutate(
      { token: token!, password },
      {
        onSuccess: () => {
          clearOnboardingDraft()
          navigate("/slots?welcome=1", { replace: true }) // FR-25
        },
      },
    )
  }

  return (
    <AuthLayout
      title="Confirm your account"
      intro="Enter the password you chose when you signed up. Your profile is saved and you are logged in right after."
    >
      <form className="grid gap-5" onSubmit={submit}>
        <Field
          label="Password"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
        <FormError>{wrongPassword && errorMessage(confirm.error)}</FormError>
        <Button type="submit" size="lg" disabled={confirm.isPending || !password}>
          {confirm.isPending ? "Creating your account…" : "Confirm my account"}
        </Button>
      </form>
    </AuthLayout>
  )
}
