import { useMutation, useQuery } from "@tanstack/react-query"
import { type FormEvent, type ReactNode, useEffect, useId, useRef, useState } from "react"
import { Link } from "react-router"

import { Choices, Field, FormError } from "@/components/form"
import { RidgeProgress } from "@/components/ridge-progress"
import { SiteHeader } from "@/components/site-header"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { api } from "@/lib/api"
import { errorMessage, type Format, type Gpa, MIN_PASSWORD, type Profile, type Track } from "@/lib/auth"
import { loadDraft, saveDraft } from "@/lib/onboarding-draft"

/*
 * FR-18 to FR-25: onboarding without an account; e-mail and password only in the last step.
 * The CV step is a placeholder for CS 2 (FR-19, FR-20): their upload fills `profile` with
 * suggestions, and every later step lets the student confirm or change them (FR-21, FR-22).
 * No time slots here (FR-25): they come right after the account is created.
 */

const STEPS = ["CV", "About you", "Interviews", "Background", "Check", "Account"]
const HSG_DOMAIN = "@student.unisg.ch"

const TRACKS: { value: Track; label: string }[] = [
  { value: "consulting", label: "Consulting" },
  { value: "law", label: "Law" },
  { value: "investment_banking", label: "Investment Banking" },
  { value: "private_equity", label: "Private Equity" },
  { value: "other", label: "Other" },
]
const FORMATS: { value: Format; label: string }[] = [
  { value: "case_study", label: "Case study" },
  { value: "technical", label: "Technical" },
  { value: "personal_fit", label: "Personal fit" },
]
const GPAS: { value: Gpa | "none"; label: string }[] = [
  { value: "5.5+", label: "5.5 and above" },
  { value: "5.0-5.49", label: "5.0 to 5.49" },
  { value: "<5.0", label: "Below 5.0" },
  { value: "none", label: "Prefer not to say" },
]
const LANGUAGES = [
  { value: "de", label: "German" },
  { value: "en", label: "English" },
  { value: "fr", label: "French" },
  { value: "it", label: "Italian" },
  { value: "es", label: "Spanish" },
  { value: "pt", label: "Portuguese" },
  { value: "zh", label: "Chinese" },
]
const TIERS = [
  { key: "internships_tier1", label: "Tier 1", hint: "Top strategy consultancies, bulge-bracket and elite-boutique banks, leading PE funds and law firms" },
  { key: "internships_tier2", label: "Tier 2", hint: "Other established firms, e.g. Big Four, mid-market banks and funds" },
  { key: "internships_tier3", label: "Tier 3", hint: "Other internships, e.g. corporates and start-ups" },
] as const

const EMPTY: Profile = {
  name: "",
  programme: "",
  semester: 1,
  tracks: [],
  formats: [],
  languages: [],
  gpa: null,
  internships_tier1: 0,
  internships_tier2: 0,
  internships_tier3: 0,
  target_firms: [],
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
          Your account is created when you click it. The link is valid for 24 hours; after that we delete
          your details.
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
        <div className="grid gap-6">
          {/* Placeholder for CS 2: CV upload with LLM suggestions (FR-19, FR-20). */}
          <div className="rounded-[1.5rem] border border-dashed bg-card px-6 py-10 text-center">
            <p className="font-medium">CV upload is coming soon</p>
            <p className="mt-2 text-sm text-muted-foreground">
              Soon you can upload your CV as a PDF and we suggest your profile values. For now, fill them in
              yourself; it takes about two minutes.
            </p>
          </div>
          <Nav onNext={() => next()} nextLabel="Fill in myself" />
        </div>
      )}

      {step === 1 && (
        <form className="grid gap-6" onSubmit={next} noValidate>
          <Field label="Name" autoComplete="name" value={profile.name} error={err("name")} onChange={(e) => update({ name: e.target.value })} />
          <Field
            label="Programme"
            hint="Bachelor or master, e.g. BA Business Administration or MA Banking and Finance."
            value={profile.programme}
            error={err("programme")}
            onChange={(e) => update({ programme: e.target.value })}
          />
          <Field
            label="Current semester"
            type="number"
            inputMode="numeric"
            min={1}
            max={20}
            className="max-w-40"
            value={profile.semester}
            error={err("semester")}
            onChange={(e) => update({ semester: Number(e.target.value) })}
          />
          <Choices
            legend="Languages you can interview in"
            options={LANGUAGES}
            value={profile.languages}
            error={err("languages")}
            onChange={(languages) => update({ languages })}
          />
          <Nav onBack={back} submit />
        </form>
      )}

      {step === 2 && (
        <form className="grid gap-8" onSubmit={next} noValidate>
          <Choices
            legend="Tracks"
            hint="Which kind of job are you interviewing for?"
            options={TRACKS}
            value={profile.tracks}
            error={err("tracks")}
            onChange={(tracks) => update({ tracks })}
          />
          <Choices
            legend="Interview formats you want to practise"
            options={FORMATS}
            value={profile.formats}
            error={err("formats")}
            onChange={(formats) => update({ formats })}
          />
          <FirmPicker value={profile.target_firms} onChange={(target_firms) => update({ target_firms })} />
          <Nav onBack={back} submit />
        </form>
      )}

      {step === 3 && (
        <form className="grid gap-8" onSubmit={next} noValidate>
          <Choices
            legend="GPA on the HSG scale"
            multiple={false}
            options={GPAS}
            value={[profile.gpa ?? "none"]}
            onChange={([gpa]) => update({ gpa: gpa === "none" ? null : (gpa as Gpa) })}
          />
          <fieldset className="grid gap-4">
            <legend className="text-sm font-medium">Completed internships</legend>
            {TIERS.map((tier) => (
              <Counter
                key={tier.key}
                label={tier.label}
                hint={tier.hint}
                value={profile[tier.key]}
                onChange={(value) => update({ [tier.key]: value })}
              />
            ))}
          </fieldset>
          <Nav onBack={back} submit />
        </form>
      )}

      {step === 4 && (
        <div className="grid gap-8">
          <dl className="divide-y border-y">
            <Summary label="Name" onEdit={() => setStep(1)}>{profile.name}</Summary>
            <Summary label="Programme" onEdit={() => setStep(1)}>
              {profile.programme}, semester {profile.semester}
            </Summary>
            <Summary label="Languages" onEdit={() => setStep(1)}>
              {profile.languages.map((l) => label(LANGUAGES, l)).join(", ")}
            </Summary>
            <Summary label="Tracks" onEdit={() => setStep(2)}>
              {profile.tracks.map((t) => label(TRACKS, t)).join(", ")}
            </Summary>
            <Summary label="Formats" onEdit={() => setStep(2)}>
              {profile.formats.map((f) => label(FORMATS, f)).join(", ")}
            </Summary>
            <Summary label="Preparing for" onEdit={() => setStep(2)}>
              {profile.target_firms.length ? profile.target_firms.join(", ") : <span className="text-muted-foreground">No firms yet</span>}
            </Summary>
            <Summary label="GPA" onEdit={() => setStep(3)}>{label(GPAS, profile.gpa ?? "none")}</Summary>
            <Summary label="Internships" onEdit={() => setStep(3)}>
              Tier 1: {profile.internships_tier1}, Tier 2: {profile.internships_tier2}, Tier 3: {profile.internships_tier3}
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
  "Only HSG students can join. We send a link to confirm your address.",
]

function validate(step: number, p: Profile): Record<string, string> {
  const e: Record<string, string> = {}
  if (step === 1) {
    if (!p.name.trim()) e.name = "Enter your name."
    if (!p.programme.trim()) e.programme = "Enter your programme."
    if (!Number.isInteger(p.semester) || p.semester < 1 || p.semester > 20) e.semester = "Enter a semester from 1 to 20."
    if (!p.languages.length) e.languages = "Choose at least one language."
  }
  if (step === 2) {
    if (!p.tracks.length) e.tracks = "Choose at least one track."
    if (!p.formats.length) e.formats = "Choose at least one format."
  }
  return e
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
    <div className="min-h-svh">
      <SiteHeader />
      <main className="mx-auto w-full max-w-[40rem] px-4 pt-8 pb-24 sm:px-6 sm:pt-12">
        <RidgeProgress steps={STEPS} current={step} />
        <h1 ref={heading} tabIndex={-1} className="mt-12 text-title font-normal text-balance outline-none">
          {title}
        </h1>
        {intro && <p className="mt-4 leading-relaxed text-muted-foreground">{intro}</p>}
        <div className="mt-10">{children}</div>
      </main>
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

function Counter({
  label: name,
  hint,
  value,
  onChange,
}: {
  label: string
  hint: string
  value: number
  onChange: (value: number) => void
}) {
  return (
    <div className="flex items-center justify-between gap-6 rounded-2xl bg-card px-5 py-4">
      <div>
        <p className="font-medium">{name}</p>
        <p className="mt-1 text-sm text-muted-foreground">{hint}</p>
      </div>
      <div className="flex shrink-0 items-center gap-1" role="group" aria-label={`${name} internships`}>
        <Button type="button" variant="outline" size="icon" aria-label={`Fewer ${name} internships`} disabled={value <= 0} onClick={() => onChange(value - 1)}>
          −
        </Button>
        <output className="w-8 text-center text-lg tabular-nums" aria-live="polite">
          {value}
        </output>
        <Button type="button" variant="outline" size="icon" aria-label={`More ${name} internships`} disabled={value >= 20} onClick={() => onChange(value + 1)}>
          +
        </Button>
      </div>
    </div>
  )
}

/** Optional list of target firms with suggestions; the server stores them normalised. */
function FirmPicker({ value, onChange }: { value: string[]; onChange: (value: string[]) => void }) {
  const id = useId()
  const [text, setText] = useState("")
  const suggestions = useQuery({ queryKey: ["firms"], queryFn: () => api<string[]>("/firms"), staleTime: Infinity })
  const full = value.length >= 10

  function add() {
    const firm = text.trim().replace(/\s+/g, " ")
    if (!firm) return
    const known = suggestions.data?.find((s) => s.toLowerCase() === firm.toLowerCase())
    const name = known ?? firm
    if (!value.some((v) => v.toLowerCase() === name.toLowerCase())) onChange([...value, name])
    setText("")
  }

  return (
    <div className="grid gap-3">
      <Label htmlFor={id}>
        Firms you are preparing for <span className="font-normal text-muted-foreground">(optional)</span>
      </Label>
      <p className="-mt-1 text-sm text-muted-foreground">
        Add as many as you like, up to ten. Others can find you by firm.
      </p>
      <div className="flex gap-2">
        <Input
          id={id}
          list={`${id}-list`}
          placeholder={full ? "Ten firms added" : "e.g. McKinsey"}
          value={text}
          disabled={full}
          maxLength={80}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault()
              add()
            }
          }}
        />
        <Button type="button" variant="outline" className="h-11" onClick={add} disabled={!text.trim() || full}>
          Add
        </Button>
        <datalist id={`${id}-list`}>
          {suggestions.data?.map((firm) => <option key={firm} value={firm} />)}
        </datalist>
      </div>
      {value.length > 0 && (
        <ul className="flex flex-wrap gap-2" aria-label="Firms added">
          {value.map((firm) => (
            <li key={firm} className="flex items-center gap-1 rounded-full bg-accent py-1 pr-1 pl-4 text-sm text-accent-foreground">
              {firm}
              <button
                type="button"
                className="grid size-7 place-items-center rounded-full hover:bg-background/70 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
                aria-label={`Remove ${firm}`}
                onClick={() => onChange(value.filter((v) => v !== firm))}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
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

  const emailError = !email.trim().toLowerCase().endsWith(HSG_DOMAIN) ? `Use your HSG address ending in ${HSG_DOMAIN}.` : undefined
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
        label="HSG e-mail"
        type="email"
        autoComplete="username"
        placeholder={`firstname.lastname${HSG_DOMAIN}`}
        value={email}
        error={touched ? emailError : undefined}
        onChange={(e) => setEmail(e.target.value)}
      />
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
