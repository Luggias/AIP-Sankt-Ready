import { useMutation } from "@tanstack/react-query"
import { type FormEvent, type ReactNode, useEffect, useMemo, useRef, useState } from "react"
import { Link } from "react-router"

import { SearchSelect, TagInput } from "@/components/combobox"
import { Choices, Field, FormError } from "@/components/form"
import { RidgeProgress } from "@/components/ridge-progress"
import { SiteHeader } from "@/components/site-header"
import { Button } from "@/components/ui/button"
import { api } from "@/lib/api"
import { errorMessage, type Format, type Gpa, MIN_PASSWORD, type ProfileDraft as Profile, type Track } from "@/lib/auth"
import { countTiers, firmKey, firmOptions, formatTiers, useFirms, useProgrammes } from "@/lib/firms"
import { COMMON_LANGUAGE_OPTIONS, COMMON_LANGUAGES, languageName, OTHER_LANGUAGE_OPTIONS } from "@/lib/languages"
import { loadDraft, saveDraft } from "@/lib/onboarding-draft"

/*
 * FR-18 to FR-25: onboarding without an account; e-mail and password only in the last step.
 * The CV step is a placeholder for CS 2 (FR-19, FR-20): their upload fills `profile` with
 * suggestions, and every later step lets the student confirm or change them (FR-21, FR-22).
 * Which fields the CV fills, and in which format: docs/onboarding-cv-autofill.md.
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
const TIER_HINTS = [
  "Tier 1: top strategy consultancies, bulge-bracket and elite-boutique banks, leading PE funds and law firms.",
  "Tier 2: other established firms, e.g. Big Four, mid-market banks and funds.",
  "Tier 3: every other internship, e.g. corporates and start-ups, and firms we do not know.",
]

const EMPTY: Profile = {
  name: "",
  programme: "",
  semester: null, // FR-22: no preselection (review of PR #3 by CS 2)
  tracks: [],
  formats: [],
  languages: [],
  gpa: null,
  internship_firms: [],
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
  const firms = useFirms()
  const programmes = useProgrammes()
  const programmeOptions = useMemo(
    () => (programmes.data ?? []).map((p) => ({ value: p.label, label: p.label, keywords: [p.abbreviation, ...p.aliases] })),
    [programmes.data],
  )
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
          <Field
            label="Full name"
            autoComplete="name"
            placeholder="First and last name"
            value={profile.name}
            error={err("name")}
            onChange={(e) => update({ name: e.target.value })}
          />
          <SearchSelect
            label="Programme"
            hint="Search by name or abbreviation, e.g. MBF or Business Administration."
            placeholder="Start typing your programme"
            options={programmeOptions}
            value={profile.programme}
            error={err("programme")}
            onChange={(programme) => update({ programme })}
          />
          <Field
            label="Current semester"
            type="number"
            inputMode="numeric"
            min={1}
            max={20}
            className="max-w-40"
            value={profile.semester ?? ""}
            error={err("semester")}
            onChange={(e) => update({ semester: e.target.value === "" ? null : Number(e.target.value) })}
          />
          <div className="grid gap-4">
            <Choices
              legend="Languages you can interview in"
              options={COMMON_LANGUAGE_OPTIONS}
              value={profile.languages.filter((l) => COMMON_LANGUAGES.includes(l))}
              error={err("languages")}
              onChange={(common) =>
                update({ languages: [...common, ...profile.languages.filter((l) => !COMMON_LANGUAGES.includes(l))] })
              }
            />
            <TagInput
              label={<span className="font-normal text-muted-foreground">Other languages</span>}
              placeholder="Search, e.g. Portuguese"
              options={OTHER_LANGUAGE_OPTIONS}
              allowFree={false}
              value={profile.languages.filter((l) => !COMMON_LANGUAGES.includes(l))}
              onChange={(other) =>
                update({ languages: [...profile.languages.filter((l) => COMMON_LANGUAGES.includes(l)), ...other] })
              }
            />
          </div>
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
          <TagInput
            label={
              <>
                Firms you are preparing for <span className="font-normal text-muted-foreground">(optional)</span>
              </>
            }
            hint="Search known firms or type any other name. Separate firms with a comma or Enter."
            placeholder="e.g. McKinsey, UBS"
            options={firmOptions(firms.data)}
            matchKey={firmKey}
            value={profile.target_firms}
            onChange={(target_firms) => update({ target_firms })}
          />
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
          <TagInput
            label="Where did you do internships?"
            hint="One entry per firm. We work out the tiers from this list."
            placeholder="e.g. BCG, Migros"
            options={firmOptions(firms.data, true)}
            matchKey={firmKey}
            max={20}
            value={profile.internship_firms}
            onChange={(internship_firms) => update({ internship_firms })}
            footer={
              <div className="mt-1 rounded-2xl bg-card px-5 py-4 text-sm">
                <p className="font-medium">
                  {formatTiers(tiers) ? `Counted as ${formatTiers(tiers)}` : "No internships yet"}
                </p>
                <ul className="mt-2 grid gap-1 text-muted-foreground">
                  {TIER_HINTS.map((hint) => (
                    <li key={hint}>{hint}</li>
                  ))}
                </ul>
              </div>
            }
          />
          <Nav onBack={back} submit />
        </form>
      )}

      {step === 4 && (
        <div className="grid gap-8">
          <dl className="divide-y border-y">
            <Summary label="Full name" onEdit={() => setStep(1)}>{profile.name}</Summary>
            <Summary label="Programme" onEdit={() => setStep(1)}>
              {profile.programme}, semester {profile.semester}
            </Summary>
            <Summary label="Languages" onEdit={() => setStep(1)}>
              {profile.languages.map(languageName).join(", ")}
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
              {formatTiers(tiers) || <span className="text-muted-foreground">None</span>}
              {profile.internship_firms.length > 0 && (
                <span className="block text-sm text-muted-foreground">{profile.internship_firms.join(", ")}</span>
              )}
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
    if (p.name.trim().split(/\s+/).length < 2) e.name = "Enter your full name: first and last name."
    if (!p.programme) e.programme = "Choose your programme from the list."
    if (p.semester === null || !Number.isInteger(p.semester) || p.semester < 1 || p.semester > 20) {
      e.semester = "Enter a semester from 1 to 20."
    }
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
