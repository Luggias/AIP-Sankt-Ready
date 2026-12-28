import { useMutation } from "@tanstack/react-query"
import { type FormEvent, useState } from "react"
import { Link, useNavigate } from "react-router"

import { AuthLayout } from "@/components/auth-layout"
import { Field, FormError } from "@/components/form"
import { Button } from "@/components/ui/button"
import { api } from "@/lib/api"
import { errorMessage, MIN_PASSWORD, useTokenFromUrl } from "@/lib/auth"

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("")
  const request = useMutation({
    mutationFn: () =>
      api("/auth/password-reset", { method: "POST", body: JSON.stringify({ email }) }),
  })

  if (request.isSuccess) {
    return (
      <AuthLayout
        title="Check your inbox"
        intro={
          <>
            If <strong className="font-medium text-foreground">{email}</strong> has an account, we
            sent a link to choose a new password. It works for one hour.
          </>
        }
      >
        <Button asChild variant="outline">
          <Link to="/login">Back to log in</Link>
        </Button>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout
      title="Reset your password"
      intro="Enter your university address. We send you a link to choose a new password."
    >
      <form
        className="grid gap-5"
        onSubmit={(event: FormEvent) => {
          event.preventDefault()
          request.mutate()
        }}
      >
        <Field
          label="University e-mail"
          type="email"
          autoComplete="username"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
        />
        <FormError>{request.isError && errorMessage(request.error)}</FormError>
        <Button type="submit" size="lg" disabled={request.isPending || !email}>
          Send link
        </Button>
      </form>
    </AuthLayout>
  )
}

export function ResetPasswordPage() {
  const token = useTokenFromUrl()
  const navigate = useNavigate()
  const [password, setPassword] = useState("")
  const [repeat, setRepeat] = useState("")
  const reset = useMutation({
    mutationFn: () =>
      api("/auth/password-reset/confirm", {
        method: "POST",
        body: JSON.stringify({ token, password }),
      }),
    onSuccess: () => navigate("/login?reset=done", { replace: true }),
  })

  if (!token) {
    return (
      <AuthLayout title="This link is incomplete" intro="Open the link from the e-mail again, or ask for a new one.">
        <Button asChild>
          <Link to="/forgot-password">Ask for a new link</Link>
        </Button>
      </AuthLayout>
    )
  }

  const tooShort = password.length > 0 && password.length < MIN_PASSWORD
  const mismatch = repeat.length > 0 && repeat !== password

  return (
    <AuthLayout title="Choose a new password" intro="After saving, you are logged out on every device.">
      <form
        className="grid gap-5"
        onSubmit={(event: FormEvent) => {
          event.preventDefault()
          reset.mutate()
        }}
      >
        <Field
          label="New password"
          type="password"
          autoComplete="new-password"
          hint={`At least ${MIN_PASSWORD} characters.`}
          error={tooShort ? `Use at least ${MIN_PASSWORD} characters.` : undefined}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <Field
          label="Repeat password"
          type="password"
          autoComplete="new-password"
          error={mismatch ? "The passwords do not match." : undefined}
          value={repeat}
          onChange={(e) => setRepeat(e.target.value)}
        />
        <FormError>
          {reset.isError && (
            <>
              {errorMessage(reset.error)}{" "}
              <Link to="/forgot-password" className="underline underline-offset-4">
                Ask for a new link
              </Link>
            </>
          )}
        </FormError>
        <Button
          type="submit"
          size="lg"
          disabled={reset.isPending || password.length < MIN_PASSWORD || repeat !== password}
        >
          Save password
        </Button>
      </form>
    </AuthLayout>
  )
}
