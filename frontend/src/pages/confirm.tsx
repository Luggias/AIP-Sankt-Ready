import { Link, useNavigate } from "react-router"

import { AuthLayout } from "@/components/auth-layout"
import { Button } from "@/components/ui/button"
import { errorMessage, useConfirm, useTokenFromUrl } from "@/lib/auth"
import { clearOnboardingDraft } from "@/lib/onboarding-draft"

/**
 * FR-2, FR-23: the link from the e-mail lands here, and the student confirms with a button.
 *
 * Not automatically on page load: HSG Outlook (Microsoft Safe Links) opens every link in a
 * browser that runs JavaScript, minutes before the student does. When this page confirmed on
 * load, the scanner created the account and the student's own click then showed "link invalid"
 * (seen in the logs on 23.11.2026). Scanners open pages but do not press buttons.
 */
export function ConfirmPage() {
  const token = useTokenFromUrl()
  const navigate = useNavigate()
  const confirm = useConfirm()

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
    <AuthLayout
      title="Confirm your account"
      intro="One click and your profile is saved. You are logged in right after."
    >
      <Button
        size="lg"
        disabled={confirm.isPending}
        onClick={() =>
          confirm.mutate(token, {
            onSuccess: () => {
              clearOnboardingDraft()
              navigate("/slots?welcome=1", { replace: true }) // FR-25
            },
          })
        }
      >
        {confirm.isPending ? "Creating your account…" : "Confirm my account"}
      </Button>
    </AuthLayout>
  )
}
