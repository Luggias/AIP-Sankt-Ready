import { Lock, LockOpen, Pencil, Save } from "lucide-react"
import { type FormEvent, type ReactNode, useEffect, useRef, useState } from "react"
import { useBlocker } from "react-router"

import { AppShell } from "@/components/app-shell"
import { CvUpload, type CvSuggestions } from "@/components/cv-upload"
import { DeleteAccount } from "@/components/delete-account"
import { FormError } from "@/components/form"
import { Loading } from "@/components/loading"
import { toast } from "@/components/toast"
import { AboutFields, BackgroundFields, GoalFields } from "@/components/profile-fields"
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { errorMessage, type Profile, type ProfileDraft, useMe } from "@/lib/auth"
import { languageName } from "@/lib/languages"
import { changedFields, GPAS, LEVELS, useSaveProfile, validateAbout, validateBackground, validateGoals } from "@/lib/profile"
import { TRACKS } from "@/lib/slots"

/**
 * Package P (CS 2): change the profile after the onboarding (FR-3, FR-3a, FR-3b), with the same
 * fields and rules. A new CV can be uploaded here too: its values are only suggestions, shown
 * as a list of changes the student picks from (FR-21), and nothing is saved before "Save".
 */
export function ProfilePage() {
  const me = useMe()
  const profile = me.data?.profile
  return (
    <AppShell title="Your profile" intro="Others see these details when they look for a partner. Change them at any time.">
      {me.isPending && <Loading label="Loading your profile…" />}
      {me.isError && <p className="text-destructive">{errorMessage(me.error)}</p>}
      {/* Keyed by the student, not the profile: after saving, the form keeps its "Saved." state. */}
      {profile && me.data && <ProfileForm key={me.data.id} saved={draftOf(profile)} />}
      {profile && <DeleteAccount />}
    </AppShell>
  )
}

/** What the form edits: the profile without the tier counts, which the server derives (FR-3b). */
function draftOf(p: Profile): ProfileDraft {
  return {
    name: p.name,
    programme: p.programme,
    level: p.level,
    semester: p.semester,
    tracks: p.tracks,
    languages: p.languages,
    gpa: p.gpa,
    internship_firms: p.internship_firms,
    target_firms: p.target_firms,
    other_track: p.other_track,
    linkedin_url: p.linkedin_url,
  }
}

function ProfileForm({ saved }: { saved: ProfileDraft }) {
  const [profile, setProfile] = useState<ProfileDraft>(saved)
  const [suggestion, setSuggestion] = useState<CvSuggestions | null>(null)
  const [showErrors, setShowErrors] = useState(false)
  // UI review of CS 2 (decision Lukas, 8.12.2026): the profile is shown locked; "Edit" unlocks every field
  const [editing, setEditing] = useState(false)
  const save = useSaveProfile()
  // Review of #75 by CS 1: the button that was pressed goes away, so the focus moves on with it: to the first field
  // when editing starts, back to «Edit profile» after saving or cancelling (not on the first render)
  const fields = useRef<HTMLFieldSetElement>(null)
  const editButton = useRef<HTMLButtonElement>(null)
  const toggled = useRef(false)
  useEffect(() => {
    if (!toggled.current) return
    if (editing) fields.current?.querySelector<HTMLElement>("input, textarea, select, button")?.focus()
    else editButton.current?.focus()
  }, [editing])
  const setEditingAndFocus = (on: boolean) => {
    toggled.current = true
    setEditing(on)
  }

  // The semester goes up by itself each February and August. A page opened before that still shows the old
  // number; sent back unchanged, it would keep the profile one semester behind for good. So the semester
  // the form was filled with is only sent if the student changed it (review of #88 by CS 2).
  const filledSemester = useRef(saved.semester)
  const update = (patch: Partial<ProfileDraft>) => setProfile((p) => ({ ...p, ...patch }))
  const stopEditing = () => {
    setProfile(saved)
    filledSemester.current = saved.semester
    setSuggestion(null)
    setShowErrors(false)
    save.reset()
    setEditingAndFocus(false)
  }
  const errors = { ...validateAbout(profile), ...validateGoals(profile), ...validateBackground(profile) }
  const err = (key: string) => (showErrors ? errors[key] : undefined)
  const dirty = JSON.stringify(profile) !== JSON.stringify(saved)

  // Unsaved changes: ask before leaving the page, inside the app and when closing the tab.
  const blocker = useBlocker(({ currentLocation, nextLocation }) => dirty && currentLocation.pathname !== nextLocation.pathname)
  useEffect(() => {
    if (!dirty) return
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault()
      event.returnValue = "" // older Safari and Chrome only ask with this set
    }
    window.addEventListener("beforeunload", warn)
    return () => window.removeEventListener("beforeunload", warn)
  }, [dirty])

  function submit(event: FormEvent) {
    event.preventDefault()
    if (Object.keys(errors).length) {
      setShowErrors(true)
      return
    }
    setShowErrors(false)
    // The server tidies some values (spaces in the name, firm names): show what it stored.
    const { semester, ...rest } = profile
    save.mutate(semester === filledSemester.current ? rest : profile, {
      onSuccess: (me) => {
        if (me.profile) {
          setProfile(draftOf(me.profile))
          filledSemester.current = me.profile.semester
        }
        setEditingAndFocus(false)
        toast("Profile saved")
      },
    })
  }

  return (
    <div className="grid max-w-2xl gap-14">
      {editing && (
      <Section title="Update from your CV" intro="Upload a newer CV and pick which of its values to take over.">
        <CvUpload onSuggestions={(s) => setSuggestion(s)} />
        {suggestion && (
          <SuggestedChanges
            key={JSON.stringify(suggestion)} // a newer CV starts with a fresh selection
            current={profile}
            suggestion={suggestion}
            onApply={(patch) => {
              update(patch)
              setSuggestion(null)
            }}
            onDiscard={() => setSuggestion(null)}
          />
        )}
      </Section>
      )}

      <form className="grid gap-14" onSubmit={submit} noValidate>
        {/* disabled: the browser locks every control inside; they stay readable, not greyed out */}
        <fieldset
          ref={fields}
          disabled={!editing}
          className="grid min-w-0 gap-14 [&:disabled_:disabled]:cursor-default [&:disabled_:disabled]:opacity-100! [&:disabled_input]:border-transparent! [&:disabled_input]:bg-muted! [&:disabled_input]:placeholder:text-transparent [&:disabled_[data-tag-box]]:border-transparent [&:disabled_[data-tag-box]]:bg-muted"
        >
          <Section title="About you" locked={!editing}>
            <AboutFields profile={profile} update={update} err={err} />
          </Section>
          <Section title="What you practise for" locked={!editing}>
            <GoalFields profile={profile} update={update} err={err} />
          </Section>
          <Section title="Your background" locked={!editing}>
            <BackgroundFields profile={profile} update={update} err={err} locked={!editing} />
          </Section>
        </fieldset>

        {/* Phones: reaches down under the links at the bottom, so they float on it and nothing shows through. */}
        <div className="sticky bottom-0 -mx-4 grid gap-3 border-t bg-background/95 px-4 pt-4 pb-[calc(1rem+var(--tab-bar-space,0rem))] backdrop-blur sm:mx-0 sm:px-0">
          <FormError>
            {showErrors && Object.keys(errors).length > 0
              ? "Some details are missing. Check the fields marked above."
              : save.isError && errorMessage(save.error)}
          </FormError>
          <div className="flex flex-wrap items-center justify-end gap-x-4 gap-y-2">
            {/* Phones: the status gets its own line above the buttons. */}
            <p role="status" className="w-full text-sm text-muted-foreground empty:hidden sm:mr-auto sm:w-auto">
              {editing && dirty ? "You have unsaved changes." : ""}
            </p>
            {editing ? (
              <>
                <Button type="button" variant="ghost" onClick={stopEditing} disabled={save.isPending}>
                  {dirty ? "Discard" : "Cancel"}
                </Button>
                <Button type="submit" size="lg" disabled={!dirty || save.isPending}>
                  <Save aria-hidden />
                  {save.isPending ? "Saving…" : "Save changes"}
                </Button>
              </>
            ) : (
              <Button key="edit" ref={editButton} type="button" size="lg" onClick={() => setEditingAndFocus(true)}>
                <Pencil aria-hidden />
                Edit profile
              </Button>
            )}
          </div>
        </div>
      </form>

      {/* A real dialog (review of PR #18 by CS 1): focus moves in, Escape and "Stay" keep the page. */}
      <AlertDialog open={blocker.state === "blocked"} onOpenChange={(open) => !open && blocker.reset?.()}>
        <AlertDialogContent>
          <AlertDialogTitle>Leave without saving your changes?</AlertDialogTitle>
          <AlertDialogDescription>Your changes to the profile are lost.</AlertDialogDescription>
          <div className="flex flex-wrap justify-end gap-2">
            {/* AlertDialogCancel gets the focus when the dialog opens and closes it (onOpenChange). */}
            <AlertDialogCancel asChild>
              <Button variant="ghost">Stay</Button>
            </AlertDialogCancel>
            <Button variant="destructive" onClick={() => blocker.proceed?.()}>
              Leave
            </Button>
          </div>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}

function Section({
  title,
  intro,
  locked,
  children,
}: {
  title: string
  intro?: string
  locked?: boolean // undefined: a section without the lock (the CV upload)
  children: ReactNode
}) {
  const Icon = locked ? Lock : LockOpen
  return (
    <section className="grid gap-6">
      <div>
        <h2 className="flex items-center gap-2 text-lg font-medium">
          {title}
          {locked !== undefined && (
            <Icon
              aria-hidden
              className={`size-4 transition-colors duration-(--t2) ${locked ? "text-muted-foreground" : "text-primary"}`}
            />
          )}
        </h2>
        {intro && <p className="mt-1 text-sm text-muted-foreground">{intro}</p>}
      </div>
      {children}
    </section>
  )
}

const LABELS: Record<keyof ProfileDraft, string> = {
  name: "Full name",
  programme: "Programme",
  level: "Level",
  semester: "Semester",
  tracks: "Tracks",
  languages: "Languages",
  gpa: "GPA",
  internship_firms: "Internships",
  target_firms: "Preparing for",
  other_track: "Other track",
  linkedin_url: "LinkedIn",
}

function show(key: keyof ProfileDraft, value: ProfileDraft[keyof ProfileDraft]): string {
  if (value === null || value === "" || (Array.isArray(value) && value.length === 0)) return "–"
  if (key === "languages") return (value as string[]).map(languageName).join(", ")
  if (key === "tracks") return (value as string[]).map((t) => TRACKS.find((o) => o.value === t)?.label ?? t).join(", ")
  if (key === "level") return LEVELS.find((o) => o.value === value)?.label ?? String(value)
  if (key === "gpa") return GPAS.find((o) => o.value === value)?.label ?? String(value)
  return Array.isArray(value) ? value.join(", ") : String(value)
}

/** FR-21 on the profile page: each value of the new CV is taken over only if the student ticks it. */
function SuggestedChanges({
  current,
  suggestion,
  onApply,
  onDiscard,
}: {
  current: ProfileDraft
  suggestion: CvSuggestions
  onApply: (patch: Partial<ProfileDraft>) => void
  onDiscard: () => void
}) {
  const keys = changedFields(current, suggestion)
  const [picked, setPicked] = useState<Set<keyof ProfileDraft>>(() => new Set(keys))

  if (!keys.length) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-card px-5 py-4 text-sm">
        <p>Your CV matches your profile; nothing to change.</p>
        <Button variant="ghost" size="sm" onClick={onDiscard}>
          OK
        </Button>
      </div>
    )
  }

  const toggle = (key: keyof ProfileDraft) =>
    setPicked((p) => {
      const next = new Set(p)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })

  return (
    <fieldset className="grid gap-4 rounded-2xl bg-card px-5 py-4">
      <legend className="sr-only">Changes suggested by your CV</legend>
      <p className="text-sm font-medium">Your CV suggests these changes. Tick the ones to take over.</p>
      <ul className="grid gap-3">
        {keys.map((key) => (
          <li key={key}>
            <label className="grid cursor-pointer grid-cols-[auto_1fr] items-baseline gap-3 text-sm">
              <Checkbox checked={picked.has(key)} onCheckedChange={() => toggle(key)} className="translate-y-0.5" />
              <span>
                <span className="font-medium">{LABELS[key]}: </span>
                <span className="text-muted-foreground line-through">{show(key, current[key])}</span>
                {" → "}
                <span>{show(key, suggestion[key] as ProfileDraft[keyof ProfileDraft])}</span>
              </span>
            </label>
          </li>
        ))}
      </ul>
      <div className="flex justify-end gap-2">
        <Button variant="ghost" size="sm" onClick={onDiscard}>
          Keep my profile
        </Button>
        <Button
          size="sm"
          disabled={picked.size === 0}
          onClick={() => onApply(Object.fromEntries([...picked].map((k) => [k, suggestion[k]])) as Partial<ProfileDraft>)}
        >
          Take over {picked.size === 1 ? "1 change" : `${picked.size} changes`}
        </Button>
      </div>
      <p className="text-xs text-muted-foreground">Nothing is saved until you press “Save changes” below.</p>
    </fieldset>
  )
}
