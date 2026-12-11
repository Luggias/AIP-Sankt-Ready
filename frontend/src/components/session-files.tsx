import { Eye, FileText, Trash2 } from "lucide-react"
import { useEffect, useRef, useState } from "react"
import { useLocation } from "react-router"

import { FileDrop } from "@/components/file-drop"
import { FormError } from "@/components/form"
import { PdfPreview } from "@/components/pdf-preview"
import { Button } from "@/components/ui/button"
import { errorMessage } from "@/lib/auth"
import { formatSize, useDeleteFile, useSessionFiles, useUploadFile } from "@/lib/session-files"

/**
 * #55 (weekly of 2.12.2026): PDFs for the preparation, e.g. a case or a CV. A section of its own, not
 * in the setup form: that one closes at the start, files can be added until the session is over
 * (decision Lukas, 8.12.2026). Only the two of them see the files; the server deletes them 7 days
 * after the session and at once with a cancellation.
 */
export function SessionFiles({ bookingId, partner }: { bookingId: number; partner: string }) {
  const query = useSessionFiles(bookingId)
  const upload = useUploadFile(bookingId)
  const remove = useDeleteFile(bookingId)
  const [localError, setLocalError] = useState<string | null>(null)
  // the file stays while the preview closes (its fade-out); `previewOpen` opens and closes it
  const [preview, setPreview] = useState<{ id: number; name: string } | null>(null)
  const [previewOpen, setPreviewOpen] = useState(false)
  function show(file: { id: number; name: string }) {
    setPreview(file)
    setPreviewOpen(true)
  }
  const data = query.data
  // From the overview's «2 files from Ben» (#files): the page loads first, so the browser cannot jump there itself.
  const { hash } = useLocation()
  const section = useRef<HTMLElement>(null)
  const loaded = data !== undefined
  useEffect(() => {
    if (loaded && hash === "#files") section.current?.scrollIntoView({ block: "start" })
  }, [loaded, hash])
  if (!data) return query.isError ? <FormError>{errorMessage(query.error)}</FormError> : null

  const mine = data.files.filter((f) => f.mine).length
  const full = mine >= data.max_files // each of the two has their own places
  const maxBytes = data.max_bytes
  const megabytes = Math.round(maxBytes / (1024 * 1024))

  function choose(file: File | undefined) {
    upload.reset()
    remove.reset()
    if (!file) return
    // The server checks the content; these only spare a 5 MB upload that would be refused.
    if (file.type !== "application/pdf" && !file.name.toLowerCase().endsWith(".pdf")) {
      setLocalError("Only PDF files can be added.")
      return
    }
    if (file.size > maxBytes) {
      setLocalError(`A file may be at most ${megabytes} MB.`)
      return
    }
    setLocalError(null)
    upload.mutate(file)
  }

  const error =
    localError ??
    (upload.isError ? errorMessage(upload.error) : null) ??
    (remove.isError ? errorMessage(remove.error) : null)
  return (
    <section ref={section} aria-labelledby="files" className="grid scroll-mt-24 gap-4">
      <div className="grid gap-1">
        <h2 id="files" className="text-xl font-medium tracking-[-0.02em]">
          Files
        </h2>
        <p className="text-sm text-muted-foreground">
          PDFs to prepare, e.g. a case or a CV. Only you and {partner} see them; they are deleted 7 days after the
          session.
        </p>
      </div>

      {data.files.length > 0 && (
        <ul className="divide-y rounded-2xl border">
          {data.files.map((f) => (
            <li key={f.id} className="flex items-center gap-3 px-4 py-3">
              <FileText aria-hidden className="size-5 shrink-0 text-muted-foreground" />
              <div className="grid min-w-0 flex-1">
                {/* the name opens the preview; the download is in its header */}
                <button
                  type="button"
                  onClick={() => show(f)}
                  className="truncate text-left text-sm font-medium underline-offset-4 hover:underline"
                >
                  {f.name}
                </button>
                <span className="text-xs text-muted-foreground tabular-nums">
                  {formatSize(f.size)}, {f.mine ? "from you" : `from ${partner}`}
                </span>
              </div>
              <Button variant="outline" size="sm" onClick={() => show(f)} aria-label={`Open ${f.name}`}>
                <Eye aria-hidden />
                <span className="max-sm:sr-only">Open</span>
              </Button>
              {f.mine && (
                <Button
                  variant="destructive"
                  size="sm"
                  disabled={remove.isPending}
                  onClick={() => {
                    upload.reset()
                    remove.mutate(f.id)
                  }}
                  aria-label={`Delete ${f.name}`}
                >
                  <Trash2 aria-hidden />
                  <span className="max-sm:sr-only">Delete</span>
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}

      {data.uploads_open && !full && (
        <FileDrop
          accept="application/pdf,.pdf"
          busy={upload.isPending}
          compact
          title={upload.isPending ? "Adding the file…" : "Add a PDF"}
          hint={`Drop it here or click to choose. Up to ${data.max_files} files each, at most ${megabytes} MB per file.`}
          onFile={choose}
        />
      )}
      {data.uploads_open && full && (
        <p className="text-sm text-muted-foreground">
          You added {data.max_files} files, the most per person. Delete one to add another.
        </p>
      )}
      {!data.uploads_open && data.files.length === 0 && (
        <p className="text-sm text-muted-foreground">No files. Files are deleted 7 days after the session.</p>
      )}
      <FormError>{error}</FormError>
      <PdfPreview bookingId={bookingId} file={preview} open={previewOpen} onClose={() => setPreviewOpen(false)} />
    </section>
  )
}
