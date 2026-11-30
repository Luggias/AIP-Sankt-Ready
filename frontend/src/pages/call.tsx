/**
 * ADR-0006: the video call of one session, an extension of FR-11. Its own page (call.html, loaded in
 * full from the session page): Zoom's UI Toolkit brings its own React and global styles, which must
 * not reach the other pages.
 *
 * The server decides who may join and when (app/api/call.py); this page asks once for the notice on
 * what Zoom receives (NFR-5), fetches a token and hands it to the toolkit. Once the notice is
 * accepted, it goes straight to our own preview (components/call-preview.tsx: camera, microphone,
 * "Join"), not the toolkit's; the choice made there is applied once in the call. The call fills
 * the window and can go full screen.
 */
import { Maximize, Minimize } from "lucide-react"
import { type ReactNode, useEffect, useRef, useState } from "react"
import { flushSync } from "react-dom"

import { CallPreview, type MediaChoice } from "@/components/call-preview"
import { Logo } from "@/components/logo"
import { Button } from "@/components/ui/button"
import { api, ApiError } from "@/lib/api"
import type { Setup } from "@/lib/slots"
import { formatMoment } from "@/lib/time"

interface CallToken {
  token: string
  topic: string
  name: string
}

const param = new URLSearchParams(window.location.search).get("session") ?? ""
const bookingId = /^\d{1,9}$/.test(param) ? Number(param) : null
const sessionPage = bookingId === null ? "/overview" : `/sessions/${bookingId}`

type Toolkit = typeof import("@zoom/videosdk-ui-toolkit").default

type State =
  | { step: "loading" }
  | { step: "error"; message: string }
  | { step: "notice"; setup: Setup }
  | { step: "preparing" }
  | { step: "preview"; setup: Setup; call: CallToken; toolkit: Toolkit; joining: boolean }
  | { step: "in-call" }

function message(error: unknown) {
  return error instanceof ApiError || error instanceof Error ? error.message : "Something went wrong."
}

export function CallPage() {
  const [state, setState] = useState<State>(() =>
    bookingId === null ? { step: "error", message: "Session not found." } : { step: "loading" },
  )
  const container = useRef<HTMLDivElement>(null)
  const [callTitle, setCallTitle] = useState("")
  const stage = useRef<HTMLDivElement>(null)
  const fullScreen = useFullScreen()

  useEffect(() => {
    if (bookingId === null) return
    api<Setup>(`/bookings/${bookingId}/setup`).then(
      (setup) => {
        if (!setup.video_call) setState({ step: "error", message: "This session has no video call in Sankt Ready." })
        else if (Date.now() < Date.parse(setup.call_opens_at))
          setState({ step: "error", message: `The call opens at ${formatMoment(setup.call_opens_at)}.` })
        else if (Date.now() > Date.parse(setup.call_closes_at)) setState({ step: "error", message: "The call has ended." })
        else if (setup.call_notice_accepted) prepare(setup, false) // straight to the preview
        else setState({ step: "notice", setup })
      },
      (error) => {
        // Not logged in: the login leads back to the session page, which has the join button.
        if (error instanceof ApiError && error.status === 401) {
          window.location.assign(`/login?next=${encodeURIComponent(sessionPage)}`)
          return
        }
        setState({ step: "error", message: message(error) })
      },
    )
  }, [])

  /** The token and the toolkit, then our preview; the toolkit loads while the camera is checked. */
  async function prepare(setup: Setup, acceptNotice: boolean) {
    setState({ step: "preparing" })
    try {
      const [call, { default: toolkit }] = await Promise.all([
        api<CallToken>(`/bookings/${bookingId}/call-token`, {
          method: "POST",
          body: JSON.stringify({ accept_notice: acceptNotice }),
        }),
        // Loaded only here: several MB, which no other page needs. Its styles only on joining:
        // they sit outside our cascade layers and would restyle the preview (call.css).
        import("@zoom/videosdk-ui-toolkit"),
      ])
      setState({ step: "preview", setup, call, toolkit, joining: false })
    } catch (error) {
      setState({ step: "error", message: message(error) })
    }
  }

  async function join(setup: Setup, call: CallToken, uitoolkit: Toolkit, choice: MediaChoice) {
    // The toolkit shows the Zoom session name (random, see app/services/video_call.py) as its title;
    // call.css puts this one in its place.
    const partner = setup.partner.name.split(" ")[0]
    const title = `Mock interview with ${partner}`
    setCallTitle(title)
    container.current!.style.setProperty("--call-title", JSON.stringify(title))
    try {
      await import("@zoom/videosdk-ui-toolkit/dist/videosdk-ui-toolkit.css")
      flushSync(() => setState({ step: "in-call" })) // the toolkit measures its container
      await uitoolkit.joinSession(container.current!, {
        videoSDKJWT: call.token,
        sessionName: call.topic,
        userName: call.name,
        // Only with debug does the toolkit hand out Zoom's client (getClient), which applyChoice needs
        // to turn the camera on as chosen in our preview. Debug also logs more to the console and
        // shows two labels in the call's header, which call.css hides.
        debug: true,
        featuresOptions: {
          preview: { enable: false }, // ours, before (components/call-preview.tsx)
          video: { enable: true },
          audio: { enable: true },
          share: { enable: true },
          chat: { enable: true, enableEmoji: true },
          users: { enable: true },
          settings: { enable: true },
          leave: { enable: true },
          // Nothing recorded or transcribed (ADR-0006), no dial-in, no invitations of others.
          recording: { enable: false },
          caption: { enable: false },
          phone: { enable: false },
          invite: { enable: false },
          subsession: { enable: false },
          feedback: { enable: false },
        },
      })
      // Only after joinSession: before it, the toolkit has no session to listen to.
      uitoolkit.onSessionClosed(() => window.location.assign(sessionPage))
      await applyChoice(uitoolkit, choice)
    } catch (error) {
      setState({ step: "error", message: message(error) })
    }
  }

  const inCall = state.step === "in-call"
  return (
    <div className="flex min-h-svh flex-col">
      <header className="flex min-h-14 w-full items-center justify-between gap-4 px-4 sm:px-6">
        <span className="flex items-center gap-2 text-[1.05rem] font-medium tracking-[-0.02em]">
          <Logo className="size-6 text-primary" />
          Sankt Ready
        </span>
        <span className="flex items-center gap-4">
          {inCall && fullScreen.supported && (
            <BarButton onClick={() => fullScreen.enter(stage.current!)}>
              <Maximize aria-hidden className="size-4!" />
              Full screen
            </BarButton>
          )}
          <a href={sessionPage} className="text-sm underline underline-offset-4">
            Back to the session
          </a>
        </span>
      </header>
      <main className={inCall ? "flex min-h-0 flex-1 flex-col px-2 pb-2 sm:px-4 sm:pb-4" : "mx-auto w-full max-w-[1200px] px-4 pb-16 sm:px-6"}>
        {state.step === "loading" && <p className="mt-10 text-muted-foreground">Loading…</p>}
        {state.step === "preparing" && <p className="mt-10 text-muted-foreground">Getting the call ready…</p>}
        {state.step === "preview" && (
          <CallPreview
            title={`Mock interview with ${state.setup.partner.name.split(" ")[0]}`}
            name={state.call.name}
            joining={state.joining}
            onJoin={(choice) => {
              setState({ ...state, joining: true })
              join(state.setup, state.call, state.toolkit, choice)
            }}
          />
        )}
        {state.step === "error" && (
          <div className="mt-10 grid justify-items-start gap-4">
            <p className="text-destructive">{state.message}</p>
            <Button asChild variant="outline">
              <a href={sessionPage}>Back to the session</a>
            </Button>
          </div>
        )}
        {state.step === "notice" && <Notice onAccept={() => prepare(state.setup, true)} />}
        {/* The stage goes full screen, with a bar of its own to get back: the header is not shown
            then, and a button on top of the call covered the toolkit's controls (test of CS 1). */}
        <div ref={stage} className={inCall ? "call-stage flex min-h-[480px] flex-1 flex-col" : "hidden"}>
          {fullScreen.active && (
            <div className="flex! items-center! justify-between! gap-4! px-4! py-2! text-white!">
              <span className="text-sm! opacity-80">{callTitle}</span>
              <BarButton onClick={fullScreen.exit} dark>
                <Minimize aria-hidden className="size-4!" />
                Exit full screen
              </BarButton>
            </div>
          )}
          <div className="relative min-h-0 flex-1">
            {/* Absolute: a size the toolkit can fill (with flex alone its content stayed 300 px high) */}
            <div ref={container} className="absolute inset-0 overflow-hidden rounded-xl" />
          </div>
        </div>
      </main>
    </div>
  )
}

/**
 * A button next to the call. Its look is forced (the ! of Tailwind): once the call runs, the
 * toolkit's global styles sit outside our cascade layers and reset buttons (call.css).
 */
function BarButton({ onClick, dark = false, children }: { onClick: () => void; dark?: boolean; children: ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`inline-flex! cursor-pointer! items-center! gap-1.5! rounded-full! border! px-3! py-1.5! text-sm! font-medium! ${
        dark
          ? "border-white/40! bg-white/10! text-white! hover:bg-white/20!"
          : "border-input! bg-background! text-foreground! hover:bg-muted!"
      }`}
    >
      {children}
    </button>
  )
}

/**
 * The choice of our preview, in the call. The devices: the preview stored them where the toolkit
 * looks for them (components/call-preview.tsx). Without its own preview the
 * toolkit joins with the camera off, so it is turned on here through Zoom's client (getClient, only
 * with debug); the microphone is checked again once audio is joined (the toolkit asks "Join audio?"
 * itself: browsers start audio only after a click). Found in the test of CS 1: without getClient the
 * camera stayed off and the default microphone was used. A step that fails is logged and leaves the
 * toolkit's state; its controls work as usual.
 */
async function applyChoice(uitoolkit: Toolkit, choice: MediaChoice) {
  const client = uitoolkit.getClient() // typed as any by the toolkit; null without debug
  const stream = client?.getMediaStream?.()
  if (!stream) {
    console.warn("Video call: no access to Zoom's client, the choice of the preview is not applied")
    return
  }
  // Zoom's calls report a failure as their result, not as an error (ExecutedResult)
  const run = async (what: string, call: () => Promise<unknown>) => {
    try {
      const result = await call()
      if (result) console.warn(`Video call: ${what} failed`, result)
    } catch (error) {
      console.warn(`Video call: ${what} failed`, error)
    }
  }
  if (choice.camera && !stream.isCapturingVideo())
    await run("starting the camera", () => stream.startVideo(choice.cameraId ? { cameraId: choice.cameraId } : {}))
  else if (!choice.camera && stream.isCapturingVideo()) await run("stopping the camera", () => stream.stopVideo())
  else if (choice.camera && choice.cameraId) await run("switching the camera", () => stream.switchCamera(choice.cameraId))

  // The microphone once audio is joined: looked at twice a second rather than through the toolkit's
  // events, which did not bring the chosen microphone in the test of CS 1. For 10 minutes at most.
  const microphone = async () => {
    if (choice.micId) await run("switching the microphone", () => stream.switchMicrophone(choice.micId))
    if (choice.mic && stream.isAudioMuted()) await run("unmuting", () => stream.unmuteAudio())
    if (!choice.mic && !stream.isAudioMuted()) await run("muting", () => stream.muteAudio())
  }
  const joined = () => Boolean(client.getCurrentUserInfo?.()?.audio)
  const started = Date.now()
  const timer = window.setInterval(() => {
    if (joined()) {
      window.clearInterval(timer)
      window.setTimeout(microphone, 500) // a moment for the toolkit to finish joining audio
    } else if (Date.now() - started > 10 * 60_000) window.clearInterval(timer)
  }, 500)
}

/** The Fullscreen API on the call; Safari on the iPhone has none, so the button only shows where it works. */
function useFullScreen() {
  const [active, setActive] = useState(false)
  useEffect(() => {
    const changed = () => setActive(document.fullscreenElement !== null)
    document.addEventListener("fullscreenchange", changed)
    return () => document.removeEventListener("fullscreenchange", changed)
  }, [])
  return {
    supported: document.fullscreenEnabled,
    active,
    enter: (element: HTMLElement) => element.requestFullscreen().catch(() => undefined),
    exit: () => document.exitFullscreen().catch(() => undefined),
  }
}

/** NFR-5: what Zoom receives, asked once per student before the first call (ADR-0006). */
function Notice({ onAccept }: { onAccept: () => void }) {
  return (
    <div className="mt-10 grid max-w-2xl justify-items-start gap-4">
      <h1 className="text-title font-normal">Before your first video call</h1>
      <p className="leading-relaxed">
        The video call runs on Zoom. Audio and video go through Zoom servers in Germany and the Netherlands and
        are not recorded. Zoom, a US company, also receives connection and device data (such as your IP address)
        and processes it in the US.
      </p>
      <p className="leading-relaxed text-muted-foreground">
        If you prefer not to use Zoom, agree on a Teams link with your partner in the setup instead.
      </p>
      <div className="flex flex-wrap gap-2">
        <Button onClick={onAccept}>Accept and join</Button>
        <Button asChild variant="ghost">
          <a href={sessionPage}>Back to the session</a>
        </Button>
      </div>
    </div>
  )
}
