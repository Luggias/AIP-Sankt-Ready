import { type FormEvent, useState } from "react"
import { Link, useNavigate, useSearchParams } from "react-router"

import { AuthLayout } from "@/components/auth-layout"
import { Field, FormError } from "@/components/form"
import { Button } from "@/components/ui/button"
import { errorMessage, safeNext, useLogin } from "@/lib/auth"

export function LoginPage() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const login = useLogin()
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")

  function submit(event: FormEvent) {
    event.preventDefault()
    login.mutate(
      { email, password },
      { onSuccess: () => navigate(safeNext(params.get("next")), { replace: true }) },
    )
  }

  return (
    <AuthLayout
      title="Log in"
      intro={
        params.get("reset") === "done"
          ? "Your password is changed. Log in with the new one."
          : "Use your HSG address and your Sankt Ready password."
      }
    >
      <form onSubmit={submit} className="grid gap-5" noValidate>
        <Field
          label="HSG e-mail"
          type="email"
          autoComplete="username"
          placeholder="firstname.lastname@student.unisg.ch"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
        />
        <Field
          label="Password"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
        <FormError>{login.isError && errorMessage(login.error)}</FormError>
        <Button type="submit" size="lg" disabled={login.isPending || !email || !password}>
          {login.isPending ? "Logging in…" : "Log in"}
        </Button>
      </form>
      <div className="mt-8 grid gap-2 text-sm text-muted-foreground">
        <Link to="/forgot-password" className="underline-offset-4 hover:text-foreground hover:underline">
          Forgot your password?
        </Link>
        <p>
          New here?{" "}
          <Link to="/onboarding" className="text-foreground underline underline-offset-4">
            Create a profile
          </Link>
        </p>
      </div>
    </AuthLayout>
  )
}
