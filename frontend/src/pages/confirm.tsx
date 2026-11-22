import { useEffect, useRef } from "react"
import { Link, useNavigate } from "react-router"

import { AuthLayout } from "@/components/auth-layout"
import { Button } from "@/components/ui/button"
import { errorMessage, useConfirm, useTokenFromUrl } from "@/lib/auth"
import { clearOnboardingDraft } from "@/lib/onboarding-draft"

/**
 * FR-2, FR-23: the link from the e-mail lands here. The account is created by a POST from this
 * page, not by opening the link, so mail scanners that pre-open links (HSG Outlook) cannot
 * confirm an address on their own.
 */
export function ConfirmPage() {
  const token = useTokenFromUrl()
  const navigate = useNavigate()
  const confirm = useConfirm()
  const sent = useRef(false) // StrictMode runs effects twice in development

  useEffect(() => {
    if (!token || sent.current) return
    sent.current = true
    confirm.mutate(token, {
      onSuccess: () => {
        clearOnboardingDraft()
        navigate("/slots?welcome=1", { replace: true }) // FR-25
      },
    })
  }, [token, confirm, navigate])

  if (!token || confirm.isError) {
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

  return (
    <AuthLayout title="Creating your account…" intro="This takes a second.">
      <span className="sr-only" role="status">
        Creating your account
      </span>
    </AuthLayout>
  )
}
