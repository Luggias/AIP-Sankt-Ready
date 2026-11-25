import { useMutation } from "@tanstack/react-query"
import { FileText, LoaderCircle, Upload } from "lucide-react"
import { type DragEvent, useId, useRef, useState } from "react"

import { FormError } from "@/components/form"
import { Button } from "@/components/ui/button"
import { api } from "@/lib/api"
import { errorMessage, type ProfileDraft } from "@/lib/auth"
import { cn } from "@/lib/utils"

/*
 * FR-19, FR-20, FR-22 (CS 2): first onboarding step. The PDF goes to POST /api/cv/suggestions
 * and is not stored. Suggestions are only preselected: the next steps let the student confirm
 * or change each value (FR-21). Skipping is always possible (FR-19).
 */

const MAX_BYTES = 5 * 1024 * 1024 // FR-19; the server checks it as well

export type CvSuggestions = Partial<ProfileDraft>

interface CvOut {
  status: "ok" | "empty" | "unavailable"
  suggestions: {
    name: string | null
    programme: string | null
    semester: number | null
    tracks: ProfileDraft["tracks"]
    languages: string[]
    gpa: ProfileDraft["gpa"]
    internship_firms: string[]
    target_firms: string[]
  }
}

/** Only the values the CV gave; empty ones must not wipe what the student already typed. */
function filled(s: CvOut["suggestions"]): CvSuggestions {
  const out: CvSuggestions = {}
  if (s.name) out.name = s.name
  if (s.programme) out.programme = s.programme
  if (s.semester) out.semester = s.semester
  if (s.tracks.length) out.tracks = s.tracks
  if (s.languages.length) out.languages = s.languages
  if (s.gpa) out.gpa = s.gpa
  if (s.internship_firms.length) out.internship_firms = s.internship_firms
  if (s.target_firms.length) out.target_firms = s.target_firms
  return out
}

const NOTICE: Record<CvOut["status"], string> = {
  ok: "",
  empty: "We could not find profile details in this CV. Please fill them in yourself.",
  unavailable: "Reading CVs is not available right now. Please fill in your profile yourself.",
}

export function CvUpload({
  onSuggestions,
  onSkip,
}: {
  onSuggestions: (suggestions: CvSuggestions) => void
  onSkip: () => void
}) {
  const inputId = useId()
  const input = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [localError, setLocalError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [dragging, setDragging] = useState(false)

  // FR-19: skipping is always possible, also while the CV is read (review of PR #7 by CS 1).
  // Skipping aborts the request, so a late answer cannot overwrite what the student types.
  const controller = useRef<AbortController | null>(null)

  const upload = useMutation({
    mutationFn: (pdf: File) => {
      controller.current?.abort()
      const current = new AbortController()
      controller.current = current
      return api<CvOut>("/cv/suggestions", {
        method: "POST",
        headers: { "Content-Type": "application/pdf" },
        body: pdf,
        signal: current.signal,
      })
    },
    onSuccess: (result) => {
      if (result.status === "ok") onSuggestions(filled(result.suggestions))
      else setNotice(NOTICE[result.status])
    },
  })

  function choose(chosen: File | undefined) {
    setNotice(null)
    upload.reset()
    if (!chosen) return
    if (chosen.type !== "application/pdf" && !chosen.name.toLowerCase().endsWith(".pdf")) {
      setLocalError("Please choose a PDF file.")
      return
    }
    if (chosen.size > MAX_BYTES) {
      setLocalError("Your CV may be at most 5 MB.")
      return
    }
    setLocalError(null)
    setFile(chosen)
    upload.mutate(chosen)
  }

  function drop(event: DragEvent) {
    event.preventDefault()
    setDragging(false)
    choose(event.dataTransfer.files[0])
  }

  function skip() {
    controller.current?.abort()
    upload.reset()
    onSkip()
  }

  const reading = upload.isPending

  return (
    <div className="grid gap-6">
      <label
        htmlFor={inputId}
        onDragOver={(e) => {
          e.preventDefault()
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={drop}
        className={cn(
          "flex cursor-pointer flex-col items-center gap-3 rounded-[1.5rem] border border-dashed bg-card px-6 py-10 text-center transition-colors",
          dragging && "border-foreground bg-muted",
          reading && "pointer-events-none",
        )}
      >
        {reading ? (
          <LoaderCircle aria-hidden className="size-8 animate-spin text-muted-foreground" />
        ) : file ? (
          <FileText aria-hidden className="size-8 text-muted-foreground" />
        ) : (
          <Upload aria-hidden className="size-8 text-muted-foreground" />
        )}
        <span className="font-medium" aria-live="polite">
          {reading ? "Reading your CV…" : file ? file.name : "Upload your CV (PDF, max. 5 MB)"}
        </span>
        <span className="text-sm text-muted-foreground">
          {reading
            ? "This takes a few seconds. You confirm every value in the next steps."
            : "Drop it here or click to choose. We suggest your profile values and do not keep the file."}
        </span>
        <input
          id={inputId}
          ref={input}
          type="file"
          accept="application/pdf,.pdf"
          className="sr-only"
          disabled={reading}
          onChange={(e) => {
            choose(e.target.files?.[0])
            e.target.value = "" // choosing the same file again triggers onChange again
          }}
        />
      </label>

      <p className="text-sm text-muted-foreground">
        To suggest values, the PDF is sent once to Claude on Amazon Bedrock (AWS), processed only in the
        EU, and then discarded. If you prefer not to, fill in your profile yourself.
      </p>

      <FormError>{localError ?? (upload.isError ? errorMessage(upload.error) : notice)}</FormError>

      <div className="mt-2 flex items-center justify-end gap-4 border-t pt-6">
        <Button type="button" size="lg" variant={file && !reading ? "default" : "ghost"} onClick={skip}>
          {file && !reading ? "Continue" : "Fill in myself"}
        </Button>
      </div>
    </div>
  )
}
