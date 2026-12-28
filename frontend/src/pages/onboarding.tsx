import { ArrowLeft } from "lucide-react"
import { useMutation } from "@tanstack/react-query"
import { type FormEvent, type ReactNode, useEffect, useRef, useState } from "react"
import { Link } from "react-router"

import { CvUpload } from "@/components/cv-upload"
import { Field, FormError } from "@/components/form"
import { AboutFields, BackgroundFields, GoalFields } from "@/components/profile-fields"
import { RidgeProgress } from "@/components/ridge-progress"
import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"
import { Button } from "@/components/ui/button"
import { UniversityList } from "@/components/university-list"
import { api } from "@/lib/api"
import { errorMessage, MIN_PASSWORD, type ProfileDraft as Profile } from "@/lib/auth"
import { countTiers, formatTiers, useFirms } from "@/lib/firms"
import { languageName } from "@/lib/languages"
import { loadDraft, saveDraft } from "@/lib/onboarding-draft"
import { GPAS, programmeLabel, validateAbout, validateBackground, validateGoals } from "@/lib/profile"
import { trackLabel } from "@/lib/slots"
import { universityOf, useUniversities } from "@/lib/universities"

/*
 * FR-18 to FR-25: onboarding without an account; e-mail and password only in the last step.
 * The CV step (CS 2, FR-19, FR-20, components/cv-upload.tsx) fills `profile` with suggestions,
 * and every later step lets the student confirm or change them (FR-21, FR-22).
 * Which fields the CV fills, and in which format: docs/onboarding-cv-autofill.md.
 * No time slots here (FR-25): they come right after the account is created.
 */

const STEPS = ["CV", "About you", "Interviews", "Background", "Check", "Account"]

const EMPTY: Profile = {
  name: "",
  programme: "",
  level: null,
  semester: null, // FR-22: no preselection (review of PR #3 by CS 2)
  tracks: [],
  languages: [],
  gpa: null,
  internship_firms: [],
  target_firms: [],
  other_track: null,
  linkedin_url: null,
}

const label = (options: { value: string; label: string }[], value: string) =>
  options.find((o) => o.value === value)?.label ?? value

export function OnboardingPage() {
  const [{ step: initialStep, profile: initialProfile }] = useState(() => loadDraft(EMPTY, STEPS.length))
  const [step, setStep] = useState(initialStep)
  const [profile, setProfile] = useState<Profile>(initialProfile)
  const [showErrors, setShowErrors] = useState(false)
  const [sentTo, setSentTo] = useState<string | null>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const firstRender = useRef(true)

  useEffect(() => saveDraft(step, profile), [step, profile])

  // Move focus to the new step's title, so keyboard and screen-reader users follow along.
  useEffect(() => {
    if (firstRender.current) {
      firstRender.current = false
      return
    }
    heading.current?.focus()
    window.scrollTo({ top: 0 })
  }, [step, sentTo])

  const update = (patch: Partial<Profile>) => setProfile((p) => ({ ...p, ...patch }))
  const firms = useFirms()
  const tiers = countTiers(profile.internship_firms, firms.data)

  const errors = validate(step, profile)
  function next(event?: FormEvent) {
    event?.preventDefault()
    if (Object.keys(errors).length) {
      setShowErrors(true)
      return
    }
    setShowErrors(false)
    setStep((s) => Math.min(s + 1, STEPS.length - 1))
  }
  const back = () => {
    setShowErrors(false)
    setStep((s) => Math.max(s - 1, 0))
  }
  const err = (key: string) => (showErrors ? errors[key] : undefined)

  if (sentTo) {
    return (
      <Shell step={STEPS.length - 1} heading={heading} title="Check your inbox">
        <p className="leading-relaxed text-muted-foreground">
          We sent a confirmation link to <strong className="font-medium text-foreground">{sentTo}</strong>.
          Open it and enter the password you just chose; then your account is created. The link is valid
          for 24 hours; after that we delete your details.
        </p>
        <p className="mt-4 text-sm text-muted-foreground">
          No e-mail after a few minutes? Check the junk folder in Outlook, or{" "}
          <button type="button" className="text-foreground underline underline-offset-4" onClick={() => setSentTo(null)}>
            use a different address
          </button>
          .
        </p>
      </Shell>
    )
  }

  return (
    <Shell step={step} heading={heading} title={TITLES[step]} intro={INTROS[step]}>
      {step === 0 && (
        <CvUpload
          onSuggestions={(suggestions) => {
            // FR-20: preselect, then go on; FR-21: every later step shows the values to confirm.
            update(suggestions)
            next()
          }}
          onSkip={() => next()}
        />
      )}

      {step === 1 && (
        <form className="grid gap-6" onSubmit={next} noValidate>
          <AboutFields profile={profile} update={update} err={err} />
          <Nav onBack={back} submit />
        </form>
      )}

      {step === 2 && (
        <form className="grid gap-8" onSubmit={next} noValidate>
          <GoalFields profile={profile} update={update} err={err} />
          <Nav onBack={back} submit />
        </form>
      )}

      {step === 3 && (
        <form className="grid gap-8" onSubmit={next} noValidate>
          <BackgroundFields profile={profile} update={update} err={err} />
          <Nav onBack={back} submit />
        </form>
      )}

      {step === 4 && (
        <div className="grid gap-8">
          <dl className="divide-y border-y">
            <Summary label="Full name" onEdit={() => setStep(1)}>{profile.name}</Summary>
            <Summary label="Programme" onEdit={() => setStep(1)}>
              {programmeLabel(profile)}, semester {profile.semester}
            </Summary>
            <Summary label="Languages" onEdit={() => setStep(1)}>
              {profile.languages.map(languageName).join(", ")}
            </Summary>
            <Summary label="Tracks" onEdit={() => setStep(2)}>
              {profile.tracks.map((t) => trackLabel(t, profile.other_track)).join(", ")}
            </Summary>
            <Summary label="Preparing for" onEdit={() => setStep(2)}>
              {profile.target_firms.length ? profile.target_firms.join(", ") : <span className="text-muted-foreground">No firms yet</span>}
            </Summary>
            <Summary label="GPA" onEdit={() => setStep(3)}>{label(GPAS, profile.gpa ?? "none")}</Summary>
            <Summary label="Internships" onEdit={() => setStep(3)}>
              {formatTiers(tiers) || <span className="text-muted-foreground">None</span>}
              {profile.internship_firms.length > 0 && (
                <span className="block text-sm text-muted-foreground">{profile.internship_firms.join(", ")}</span>
              )}
            </Summary>
            <Summary label="LinkedIn" onEdit={() => setStep(3)}>
              {profile.linkedin_url || <span className="text-muted-foreground">None</span>}
            </Summary>
          </dl>
          <Nav onBack={back} onNext={() => next()} nextLabel="Confirm profile" />
        </div>
      )}

      {step === 5 && <AccountStep profile={profile} onBack={back} onSent={setSentTo} />}
    </Shell>
  )
}

const TITLES = [
  "Start with your CV",
  "About you",
  "What you practise for",
  "Your background",
  "Check your profile",
  "Create your account",
]
const INTROS: (string | undefined)[] = [
  "Sankt Ready pairs you with students who prepare for the same interviews.",
  "Others see this when they look for a partner.",
  "Search shows you students with the same goal.",
  "Optional, but it helps others pick a partner at their level.",
  "Change anything that is not right. We save your profile only after you confirm it.",
  "You join with the e-mail address of your university. We send a link to confirm it.",
]

function validate(step: number, p: Profile): Record<string, string> {
  if (step === 1) return validateAbout(p)
  if (step === 2) return validateGoals(p)
  if (step === 3) return validateBackground(p)
  return {}
}

function Shell({
  step,
  title,
  intro,
  heading,
  children,
}: {
  step: number
  title: string
  intro?: string
  heading: React.RefObject<HTMLHeadingElement | null>
  children: ReactNode
}) {
  return (
    <div className="flex min-h-svh flex-col">
      <SiteHeader />
      <main className="mx-auto w-full max-w-[40rem] px-4 pt-8 pb-24 sm:px-6 sm:pt-12">
        <RidgeProgress steps={STEPS} current={step} />
        <h1 ref={heading} tabIndex={-1} className="mt-12 text-title font-normal text-balance outline-none">
          {title}
        </h1>
        {intro && <p className="mt-4 leading-relaxed text-muted-foreground">{intro}</p>}
        <div className="mt-10">{children}</div>
      </main>
      <SiteFooter />
    </div>
  )
}

function Nav({
  onBack,
  onNext,
  nextLabel = "Continue",
  submit = false,
  pending = false,
}: {
  onBack?: () => void
  onNext?: () => void
  nextLabel?: string
  submit?: boolean
  pending?: boolean
}) {
  return (
    <div className="mt-2 flex items-center justify-between gap-4 border-t pt-6">
      {onBack ? (
        <Button type="button" variant="ghost" onClick={onBack}>
          <ArrowLeft aria-hidden />
          Back
        </Button>
      ) : (
        <span />
      )}
      <Button type={submit ? "submit" : "button"} size="lg" onClick={submit ? undefined : onNext} disabled={pending}>
        {nextLabel}
      </Button>
    </div>
  )
}



function Summary({ label: name, onEdit, children }: { label: string; onEdit: () => void; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[8rem_1fr_auto] items-baseline gap-4 py-4 max-sm:grid-cols-[1fr_auto]">
      <dt className="text-sm text-muted-foreground max-sm:col-span-2">{name}</dt>
      <dd className="min-w-0">{children}</dd>
      <button type="button" onClick={onEdit} className="text-sm underline-offset-4 hover:underline" aria-label={`Change ${name.toLowerCase()}`}>
        Change
      </button>
    </div>
  )
}

function AccountStep({
  profile,
  onBack,
  onSent,
}: {
  profile: Profile
  onBack: () => void
  onSent: (email: string) => void
}) {
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [repeat, setRepeat] = useState("")
  const [touched, setTouched] = useState(false)
  const register = useMutation({
    mutationFn: () =>
      api("/auth/register", {
        method: "POST",
        body: JSON.stringify({ email: email.trim(), password, profile }),
      }),
    onSuccess: () => onSent(email.trim().toLowerCase()),
  })

  // Without the list (not loaded), the server alone decides.
  const universities = useUniversities().data ?? []
  const university = universityOf(email, universities)
  const typed = /^[^@\s]+@[^@\s]+$/.test(email.trim())
  const notListed = typed && universities.length > 0 && !university
  const emailError = !typed
    ? "Enter the e-mail address of your university."
    : notListed
      ? "This address is not from a university on our list."
      : /[^a-z0-9._%+-]/i.test(email.trim().split("@")[0]) // as the server checks it (app/schemas.py)
        ? "Check the part before the @: only letters without accents, digits and . _ % + - are possible."
        : undefined
  const passwordError = password.length < MIN_PASSWORD ? `Use at least ${MIN_PASSWORD} characters.` : undefined
  const repeatError = repeat !== password ? "The passwords do not match." : undefined

  function submit(event: FormEvent) {
    event.preventDefault()
    setTouched(true)
    if (emailError || passwordError || repeatError) return
    register.mutate()
  }

  return (
    <form className="grid gap-6" onSubmit={submit} noValidate>
      <Field
        label="University e-mail"
        type="email"
        autoComplete="username"
        placeholder="name@student.unisg.ch"
        hint={university && `Others see your university: ${university.name}.`}
        value={email}
        error={touched ? emailError : undefined}
        onChange={(e) => setEmail(e.target.value)}
      />
      <UniversityList universities={universities} open={touched && notListed} />
      <Field
        label="Password"
        type="password"
        autoComplete="new-password"
        hint={`At least ${MIN_PASSWORD} characters. A short sentence works well.`}
        value={password}
        error={touched ? passwordError : undefined}
        onChange={(e) => setPassword(e.target.value)}
      />
      <Field
        label="Repeat password"
        type="password"
        autoComplete="new-password"
        value={repeat}
        error={touched ? repeatError : undefined}
        onChange={(e) => setRepeat(e.target.value)}
      />
      <FormError>{register.isError && errorMessage(register.error)}</FormError>
      {/* informed where the data is collected (FADP); a new tab, so the passwords typed here stay */}
      <p className="text-sm text-muted-foreground">
        How we handle your data:{" "}
        <Link to="/privacy" target="_blank" className="text-foreground underline underline-offset-4">
          privacy policy
        </Link>
      </p>
      <p className="text-sm text-muted-foreground">
        Already have an account?{" "}
        <Link to="/login" className="text-foreground underline underline-offset-4">
          Log in
        </Link>
      </p>
      <Nav onBack={onBack} submit nextLabel={register.isPending ? "Sending link…" : "Create account"} pending={register.isPending} />
    </form>
  )
}
