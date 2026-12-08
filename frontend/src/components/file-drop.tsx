import { FileText, LoaderCircle, Upload } from "lucide-react"
import { type DragEvent, type ReactNode, useId, useState } from "react"

import { cn } from "@/lib/utils"

/**
 * A field to drop a file on or click to choose one (CS 2; used for the CV in the onboarding and
 * on the profile page). Hovering with the mouse or dragging a file over it highlights it. It is a
 * label around a hidden file input, so keyboard and screen readers use the normal file dialog,
 * and on phones, where there is no drag and drop, a tap opens the file picker. `compact`: a lower field
 * for a section that is not the point of the page (the files of a session, #55).
 */
export function FileDrop({
  accept,
  busy = false,
  compact = false,
  fileName,
  title,
  hint,
  onFile,
}: {
  accept: string
  busy?: boolean
  compact?: boolean
  fileName?: string | null
  title: ReactNode
  hint: ReactNode
  onFile: (file: File | undefined) => void
}) {
  const inputId = useId()
  const [dragging, setDragging] = useState(false)

  function drop(event: DragEvent) {
    event.preventDefault()
    setDragging(false)
    if (!busy) onFile(event.dataTransfer.files[0])
  }

  return (
    <label
      htmlFor={inputId}
      onDragOver={(e) => {
        e.preventDefault()
        if (!busy) setDragging(true)
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={drop}
      data-dragging={dragging || undefined}
      className={cn(
        "flex cursor-pointer flex-col items-center rounded-[1.5rem] border border-dashed bg-card px-6 text-center transition-colors",
        compact ? "gap-1.5 py-5" : "gap-3 py-10",
        "hover:border-foreground/40 hover:bg-accent has-focus-visible:ring-3 has-focus-visible:ring-ring/50",
        dragging && "border-foreground bg-accent",
        busy && "pointer-events-none",
      )}
    >
      {busy ? (
        <LoaderCircle aria-hidden className={cn(compact ? "size-5" : "size-8", "animate-spin text-muted-foreground")} />
      ) : fileName ? (
        <FileText aria-hidden className={cn(compact ? "size-5" : "size-8", "text-muted-foreground")} />
      ) : (
        <Upload aria-hidden className={cn(compact ? "size-5" : "size-8", "text-muted-foreground")} />
      )}
      <span className="font-medium" aria-live="polite">
        {title}
      </span>
      <span className="text-sm text-muted-foreground">{hint}</span>
      <input
        id={inputId}
        type="file"
        accept={accept}
        className="sr-only"
        disabled={busy}
        onChange={(e) => {
          onFile(e.target.files?.[0])
          e.target.value = "" // choosing the same file again triggers onChange again
        }}
      />
    </label>
  )
}
