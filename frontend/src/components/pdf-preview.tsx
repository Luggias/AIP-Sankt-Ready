import { Download, ExternalLink, X } from "lucide-react"
import type { PDFDocumentLoadingTask, PDFDocumentProxy, RenderTask } from "pdfjs-dist"
import { type RefObject, useEffect, useRef, useState } from "react"
import { Dialog as DialogPrimitive } from "radix-ui"

import { Button } from "@/components/ui/button"
import { fileUrl, loadFile } from "@/lib/session-files"

/**
 * A session file, shown in the page. pdf.js draws the pages on canvases from the bytes it got with fetch: the PDF of
 * the other student never becomes a document on our origin, and no PDF script or link runs (no annotation layer).
 * The route stays an attachment with CSP sandbox (app/api/session_files.py), and Chrome would not show a PDF in a
 * sandboxed frame anyway. pdf.js and its worker (about 1.7 MB) load only when a preview opens.
 *
 * `file` stays set while the dialog closes, so its content does not vanish during the fade-out; `open` closes it.
 */
export function PdfPreview({
  bookingId,
  file,
  open,
  onClose,
}: {
  bookingId: number
  file: { id: number; name: string } | null
  open: boolean
  onClose: () => void
}) {
  return (
    <DialogPrimitive.Root open={open && file !== null} onOpenChange={(next) => !next && onClose()}>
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
  const scroller = useRef<HTMLDivElement>(null)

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
      <div ref={scroller} className="min-h-0 flex-1 overflow-y-auto bg-muted px-2 py-4 sm:px-6">
        {state.kind === "loading" && <p className="p-4 text-center text-sm text-muted-foreground">Opening the file…</p>}
        {state.kind === "error" && (
          <p role="alert" className="p-4 text-center text-sm text-destructive">
            {state.message}
          </p>
        )}
        {state.kind === "ready" && <Pages doc={state.doc} scroller={scroller} />}
      </div>
    </>
  )
}

/**
 * A blob of the bytes already here, typed as a PDF by us: the browser opens its own reader for it (or downloads it),
 * never HTML. The route itself is an attachment and would only download. The address is given up a minute after the
 * preview closes, so a tab that is still loading it gets the file.
 */
function NewTab({ blob }: { blob: Blob }) {
  const url = useRef<string | null>(null)
  useEffect(
    () => () => {
      const last = url.current
      if (last) setTimeout(() => URL.revokeObjectURL(last), 60_000)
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

/** Every page as wide as the panel (at most 900 px); a page is drawn only near the view and given up far from it. */
function Pages({ doc, scroller }: { doc: PDFDocumentProxy; scroller: RefObject<HTMLDivElement | null> }) {
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    if (box.current) setWidth(Math.min(box.current.clientWidth, 900))
  }, [])
  return (
    <div ref={box} className="mx-auto grid max-w-[900px] gap-4">
      {width > 0 &&
        Array.from({ length: doc.numPages }, (_, i) => (
          <Page key={i} doc={doc} number={i + 1} width={width} scroller={scroller} />
        ))}
    </div>
  )
}

function Page({
  doc,
  number,
  width,
  scroller,
}: {
  doc: PDFDocumentProxy
  number: number
  width: number
  scroller: RefObject<HTMLDivElement | null>
}) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const [ratio, setRatio] = useState(1.414) // A4 until the page is known
  const [near, setNear] = useState(number === 1)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    const element = canvas.current
    if (!element) return
    // The pages scroll inside the panel, not the window. A page is drawn from one screen ahead and given up
    // three screens away, so its canvas goes back to 0 × 0: scrolling through a long PDF on an iPad (about 16 MB
    // a page) stays under Safari's cap for all canvases (re-review of PR #89 by CS 1). In between, a page keeps
    // what it is, so scrolling back and forth a little draws nothing again.
    const root = scroller.current
    const ahead = new IntersectionObserver(([entry]) => entry.isIntersecting && setNear(true), {
      root,
      rootMargin: "100% 0px",
    })
    const away = new IntersectionObserver(([entry]) => !entry.isIntersecting && setNear(false), {
      root,
      rootMargin: "300% 0px",
    })
    ahead.observe(element)
    away.observe(element)
    return () => {
      ahead.disconnect()
      away.disconnect()
    }
  }, [scroller])

  useEffect(() => {
    const element = canvas.current
    if (!near || !element) return
    let task: RenderTask | undefined
    let gone = false
    doc
      .getPage(number)
      .then((page) => {
        if (gone) return
        const plain = page.getViewport({ scale: 1 })
        setRatio(plain.height / plain.width)
        // sharp on high-density screens, at most twice: a 5 MB PDF of many pages stays light
        const viewport = page.getViewport({ scale: (width / plain.width) * Math.min(window.devicePixelRatio || 1, 2) })
        element.width = Math.floor(viewport.width)
        element.height = Math.floor(viewport.height)
        task = page.render({ canvas: element, viewport })
        return task.promise
      })
      .catch((error: unknown) => {
        // closing the preview cancels the drawing and ends the worker: no failure of the page
        if (!gone && !(error instanceof Error && error.name === "RenderingCancelledException")) setFailed(true)
      })
    return () => {
      gone = true
      task?.cancel()
      // Safari frees a canvas's memory only then, and caps all canvases of a page (as pdf.js's viewer does;
      // review of PR #89 by CS 1)
      element.width = element.height = 0
    }
  }, [doc, number, width, near])

  if (failed) {
    return (
      <p className="rounded-sm bg-white p-6 text-center text-sm text-muted-foreground">
        Page {number} cannot be shown here. Download the file to see it.
      </p>
    )
  }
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

/**
 * Once per page load: pdf.js and its worker, from our own origin (Vite bundles both). The legacy build: the modern
 * one calls built-ins that older Safari and Chrome lack (Map.getOrInsertComputed, Promise.try). A failed load is not
 * kept, so "Try again" can work.
 */
function loadPdfjs() {
  pdfjsModule ??= Promise.all([
    import("pdfjs-dist/legacy/build/pdf.mjs"),
    import("pdfjs-dist/legacy/build/pdf.worker.min.mjs?url"),
  ]).then(
    ([pdfjs, worker]) => {
      pdfjs.GlobalWorkerOptions.workerSrc = worker.default
      return pdfjs
    },
    (failed: unknown) => {
      pdfjsModule = undefined
      throw failed
    },
  )
  return pdfjsModule
}

function previewError(failed: unknown): string {
  if (failed instanceof Error && "status" in failed && failed.status === 404) {
    return "This file is gone: deleted, or the session was more than 7 days ago."
  }
  if (failed instanceof Error && failed.name === "PasswordException") {
    return "This PDF has a password. Download it to open it."
  }
  if (failed instanceof Error && failed.name === "InvalidPDFException") {
    return "This PDF cannot be shown here. Download it to open it."
  }
  return "The file could not be opened. Try again, or download it."
}
