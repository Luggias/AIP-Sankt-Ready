import { Download, ExternalLink, X } from "lucide-react"
import type { PDFDocumentLoadingTask, PDFDocumentProxy } from "pdfjs-dist"
import { useEffect, useRef, useState } from "react"
import { Dialog as DialogPrimitive } from "radix-ui"

import { Button } from "@/components/ui/button"
import { fileUrl, loadFile } from "@/lib/session-files"

/**
 * A session file, shown in the page. pdf.js draws the pages on canvases from the bytes it got with fetch: the PDF of
 * the other student never becomes a document on our origin. The route stays an attachment with CSP sandbox
 * (app/api/session_files.py), and Chrome would not show a PDF in a sandboxed frame anyway. pdf.js and its worker
 * (about 1 MB) load only when a preview opens.
 */
export function PdfPreview({
  bookingId,
  file,
  onClose,
}: {
  bookingId: number
  file: { id: number; name: string } | null
  onClose: () => void
}) {
  return (
    <DialogPrimitive.Root open={file !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-black/40 duration-100 data-open:animate-in data-open:fade-in-0 data-closed:animate-out data-closed:fade-out-0" />
        {/* the whole screen on a phone, a large panel from sm on */}
        <DialogPrimitive.Content className="fixed inset-0 z-50 flex flex-col bg-background text-foreground shadow-lg outline-none duration-100 data-open:animate-in data-open:fade-in-0 data-closed:animate-out data-closed:fade-out-0 sm:inset-x-auto sm:top-1/2 sm:left-1/2 sm:h-[90dvh] sm:w-[calc(100%-2rem)] sm:max-w-4xl sm:-translate-x-1/2 sm:-translate-y-1/2 sm:rounded-2xl sm:ring-1 sm:ring-foreground/10">
          {file && <Preview key={file.id} bookingId={bookingId} file={file} />}
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  )
}

type State = { kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; doc: PDFDocumentProxy; blob: Blob }

function Preview({ bookingId, file }: { bookingId: number; file: { id: number; name: string } }) {
  const [state, setState] = useState<State>({ kind: "loading" })

  useEffect(() => {
    let gone = false
    let task: PDFDocumentLoadingTask | undefined
    ;(async () => {
      try {
        const [bytes, pdfjs] = await Promise.all([loadFile(bookingId, file.id), loadPdfjs()])
        if (gone) return
        // pdf.js takes the buffer over (it is moved to the worker), so the blob for a new tab gets its own copy
        const blob = new Blob([bytes.slice()], { type: "application/pdf" })
        task = pdfjs.getDocument({ data: bytes, enableXfa: false })
        const doc = await task.promise
        if (!gone) setState({ kind: "ready", doc, blob })
      } catch (failed) {
        if (!gone) setState({ kind: "error", message: previewError(failed) })
      }
    })()
    return () => {
      gone = true
      void task?.destroy() // the document and its worker
    }
  }, [bookingId, file.id])

  return (
    <>
      <div className="flex items-center gap-2 border-b px-4 py-3 sm:px-5">
        <DialogPrimitive.Title className="min-w-0 flex-1 truncate text-base font-medium">{file.name}</DialogPrimitive.Title>
        <DialogPrimitive.Description className="sr-only">Preview of the PDF</DialogPrimitive.Description>
        {state.kind === "ready" && <NewTab blob={state.blob} />}
        <Button asChild variant="ghost" size="sm">
          <a href={fileUrl(bookingId, file.id)} download={file.name} aria-label={`Download ${file.name}`}>
            <Download aria-hidden />
            <span className="max-sm:sr-only">Download</span>
          </a>
        </Button>
        <DialogPrimitive.Close asChild>
          <Button variant="ghost" size="sm" aria-label="Close the preview">
            <X aria-hidden />
          </Button>
        </DialogPrimitive.Close>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto bg-muted px-2 py-4 sm:px-6">
        {state.kind === "loading" && <p className="p-4 text-center text-sm text-muted-foreground">Opening the file…</p>}
        {state.kind === "error" && (
          <p role="alert" className="p-4 text-center text-sm text-destructive">
            {state.message}
          </p>
        )}
        {state.kind === "ready" && <Pages doc={state.doc} />}
      </div>
    </>
  )
}

/**
 * A blob of the bytes already here, not the route: that one is an attachment, and a tab on it would show the browser's
 * reader on our origin. The blob is typed as a PDF, so the browser opens its own reader for it. The address goes with
 * the preview: a tab that loaded it keeps the file.
 */
function NewTab({ blob }: { blob: Blob }) {
  const url = useRef<string | null>(null)
  useEffect(
    () => () => {
      if (url.current) URL.revokeObjectURL(url.current)
    },
    [],
  )
  function open() {
    url.current ??= URL.createObjectURL(blob)
    window.open(url.current, "_blank", "noopener")
  }
  return (
    <Button variant="ghost" size="sm" onClick={open} aria-label="Open in a new tab">
      <ExternalLink aria-hidden />
      <span className="max-sm:sr-only">New tab</span>
    </Button>
  )
}

/** Every page as wide as the panel (at most 900 px); a page is drawn only when it comes near the view. */
function Pages({ doc }: { doc: PDFDocumentProxy }) {
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    if (box.current) setWidth(Math.min(box.current.clientWidth, 900))
  }, [])
  return (
    <div ref={box} className="mx-auto grid max-w-[900px] gap-4">
      {width > 0 &&
        Array.from({ length: doc.numPages }, (_, i) => <Page key={i} doc={doc} number={i + 1} width={width} />)}
    </div>
  )
}

function Page({ doc, number, width }: { doc: PDFDocumentProxy; number: number; width: number }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const [ratio, setRatio] = useState(1.414) // A4 until the page is known
  const [near, setNear] = useState(number === 1)

  useEffect(() => {
    const element = canvas.current
    if (!element || near) return
    const observer = new IntersectionObserver(([entry]) => entry.isIntersecting && setNear(true), { rootMargin: "100% 0px" })
    observer.observe(element)
    return () => observer.disconnect()
  }, [near])

  useEffect(() => {
    if (!near) return
    let task: { cancel: () => void; promise: Promise<void> } | undefined
    let gone = false
    void doc.getPage(number).then((page) => {
      const element = canvas.current
      if (gone || !element) return
      const plain = page.getViewport({ scale: 1 })
      setRatio(plain.height / plain.width)
      // sharp on high-density screens, at most twice: a 5 MB PDF of many pages stays light
      const viewport = page.getViewport({ scale: (width / plain.width) * Math.min(window.devicePixelRatio || 1, 2) })
      element.width = Math.floor(viewport.width)
      element.height = Math.floor(viewport.height)
      task = page.render({ canvas: element, viewport })
      task.promise.catch(() => {}) // cancelled when the preview closes
    })
    return () => {
      gone = true
      task?.cancel()
    }
  }, [doc, number, width, near])

  return (
    <canvas
      ref={canvas}
      role="img"
      aria-label={`Page ${number} of ${doc.numPages}`}
      className="w-full rounded-sm bg-white shadow-sm"
      style={{ aspectRatio: `1 / ${ratio}` }}
    />
  )
}

let pdfjsModule: Promise<typeof import("pdfjs-dist")> | undefined

/** Once per page load: pdf.js and its worker, from our own origin (Vite bundles both). */
function loadPdfjs() {
  pdfjsModule ??= Promise.all([import("pdfjs-dist"), import("pdfjs-dist/build/pdf.worker.min.mjs?url")]).then(
    ([pdfjs, worker]) => {
      pdfjs.GlobalWorkerOptions.workerSrc = worker.default
      return pdfjs
    },
  )
  return pdfjsModule
}

function previewError(failed: unknown): string {
  if (failed instanceof Error && "status" in failed && failed.status === 404) {
    return "This file is gone: deleted, or the session was more than 7 days ago."
  }
  if (failed instanceof Error && failed.name === "InvalidPDFException") {
    return "This PDF cannot be shown here. Download it to open it."
  }
  return "The file could not be opened. Try again, or download it."
}
