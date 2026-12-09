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
 *
 * #54: either of the two ends the session for both ("End session for both", next to the call). The
 * server then gives no token any more; the student with the slot (Zoom's host) ends the Zoom session
 * for both, the other leaves it. The other page notices it either way, by the toolkit or by asking
 * the server every 5 seconds, and both go on to the rating.
 */
import { ArrowLeft, Maximize, Minimize } from "lucide-react"
import { type ReactNode, useEffect, useRef, useState } from "react"
import { flushSync } from "react-dom"

import { CallPreview, type MediaChoice } from "@/components/call-preview"
import { Logo } from "@/components/logo"
import { Button } from "@/components/ui/button"
import { api, ApiError } from "@/lib/api"
import { forgetCallDevices, useNow } from "@/lib/call"
import { firstName, type Setup } from "@/lib/slots"
import { formatMoment } from "@/lib/time"

interface CallToken {
  token: string
  topic: string
  name: string
}

const param = new URLSearchParams(window.location.search).get("session") ?? ""
const bookingId = /^\d{1,9}$/.test(param) ? Number(param) : null
const sessionPage = bookingId === null ? "/overview" : `/sessions/${bookingId}`
const ratePage = bookingId === null ? "/overview" : `/sessions/${bookingId}/rate`
const fetchSetup = () => api<Setup>(`/bookings/${bookingId}/setup`)

type Toolkit = typeof import("@zoom/videosdk-ui-toolkit").default

type State =
  | { step: "loading" }
  | { step: "error"; message: string }
  | { step: "notice"; setup: Setup }
  | { step: "preparing" }
  // joinError: why the last "Join" did not get through, "" if none
  | { step: "preview"; setup: Setup; name: string; toolkit: Toolkit; joining: boolean; joinError: string }
  | { step: "in-call" }

// The preview asks the server whether the student may join (times, notice, suspension), so it says
// so early, but gets no token: the first token counts as joining the call (A12), and who only opened
// the page has not joined (re-review of #62 by CS 2). The token comes on "Join", checked again at
// that moment: whoever logged out in another tab or was suspended while the preview was open no
// longer gets in (review of #37 by CS 2).
const checkCall = (acceptNotice: boolean) =>
  api<{ name: string }>(`/bookings/${bookingId}/call-check`, {
    method: "POST",
    body: JSON.stringify({ accept_notice: acceptNotice }),
  })

const fetchToken = (acceptNotice: boolean) =>
  api<CallToken>(`/bookings/${bookingId}/call-token`, {
    method: "POST",
    body: JSON.stringify({ accept_notice: acceptNotice }),
  })

function message(error: unknown) {
  return error instanceof ApiError || error instanceof Error ? error.message : "Something went wrong."
}

const loggedOut = (error: unknown) => error instanceof ApiError && error.status === 401

/**
 * Why the token for "Join" did not come, if trying again may help: no connection (also no answer
 * through the gateway, 502 and 504) or too many tries (429). The preview then stays, with "Try
 * again" (review of #43 by CS 2). "" for anything else: suspended, the call has ended, logged out.
 */
function retryMessage(error: unknown) {
  if (error instanceof ApiError && error.status === 429) return error.message
  const noAnswer = !(error instanceof ApiError) || error.status === 502 || error.status === 504
  return noAnswer ? "Sankt Ready could not be reached. Check your connection and try again." : ""
}

// #54: the running call, for leaving it. One call per page: the page is loaded in full for it.
let running: { toolkit: Toolkit; host: boolean } | null = null
let leaving = false

/**
 * #54: out of the call and on to ``page``, once. ``forAll``: the session was ended for both, and the
 * host (the student with the slot) closes the Zoom session for both, through Zoom's client like the
 * toolkit's own "End for all" (zoomClient below). The other leaves it; their page follows anyway.
 */
async function leaveTo(page: string, forAll = false) {
  if (leaving) return
  leaving = true
  try {
    const client = forAll && running?.host ? (window as unknown as { zmClient?: ZoomClient }).zmClient : undefined
    if (client) await client.leave(true)
    else await running?.toolkit.leaveSession()
  } catch (error) {
    console.warn("Video call: leaving failed", error) // the next page closes the connection anyway
  }
  window.location.assign(page)
}

/** #54: end the session for both on the server, then leave the call. */
async function endForBoth() {
  await api<Setup>(`/bookings/${bookingId}/end`, { method: "POST" })
  await leaveTo(ratePage, true)
}

/** Not logged in (any more): the login leads back to the session page, which has the join button. */
function toLogin() {
  forgetCallDevices() // the session ended: nothing of the last call stays (lib/call.ts)
  window.location.assign(`/login?next=${encodeURIComponent(sessionPage)}`)
}

export function CallPage() {
  const [state, setState] = useState<State>(() =>
    bookingId === null ? { step: "error", message: "Session not found." } : { step: "loading" },
  )
  const container = useRef<HTMLDivElement>(null)
  const [callTitle, setCallTitle] = useState("")
  // #54: from the start until the planned end, the session can be ended for both
  const [planned, setPlanned] = useState<{ start: number; end: number } | null>(null)
  const now = useNow()
  const fullScreen = useFullScreen()

  // A 401 also on the token, above all on "Join" after a logout in another tab: to the login as on
  // loading, rather than "Please log in." with a button back to the session.
  const fail = (error: unknown) =>
    loggedOut(error) ? toLogin() : setState({ step: "error", message: message(error) })

  useEffect(() => {
    if (bookingId === null) return
    fetchSetup().then(
      (setup) => {
        if (setup.ended_at) window.location.assign(ratePage) // #54: ended early, on to the rating
        else if (!setup.video_call) setState({ step: "error", message: "This session has no video call in Sankt Ready." })
        else if (Date.now() < Date.parse(setup.call_opens_at))
          setState({ step: "error", message: `The call opens at ${formatMoment(setup.call_opens_at)}.` })
        else if (Date.now() > Date.parse(setup.call_closes_at)) setState({ step: "error", message: "The call has ended." })
        else if (setup.call_notice_accepted) prepare(setup, false) // straight to the preview
        else setState({ step: "notice", setup })
      },
      fail,
    )
  }, [])

  /** The check and the toolkit, then our preview; the toolkit loads while the camera is checked. */
  async function prepare(setup: Setup, acceptNotice: boolean) {
    setState({ step: "preparing" })
    try {
      // The server says here whether the student may join (times, notice, suspension), before the
      // camera is asked for; the token only comes on "Join" (checkCall above).
      const [{ name }, { default: toolkit }] = await Promise.all([
        checkCall(acceptNotice),
        // Loaded only here: several MB, which no other page needs. Its styles only on joining:
        // they sit outside our cascade layers and would restyle the preview (call.css).
        import("@zoom/videosdk-ui-toolkit"),
      ])
      setState({ step: "preview", setup, name, toolkit, joining: false, joinError: "" })
    } catch (error) {
      fail(error)
    }
  }

  async function join(setup: Setup, uitoolkit: Toolkit, choice: MediaChoice) {
    // The toolkit shows the Zoom session name (random, see app/services/video_call.py) as its title;
    // call.css puts this one in its place.
    const partner = firstName(setup.partner.name)
    const title = `Mock interview with ${partner}`
    setCallTitle(title)
    container.current!.style.setProperty("--call-title", JSON.stringify(title))
    // Joins audio muted if the microphone was off in our preview, so it is never open for a moment
    // (review of #34 by CS 2). In the toolkit (2.6.0-1, its defaults) but not in its types: set
    // apart, so TypeScript takes the extra field.
    const audio = { enable: true, muteEntry: !choice.mic }
    let call: CallToken
    try {
      call = await fetchToken(false) // checked by the server at this moment (checkCall above)
    } catch (error) {
      const joinError = retryMessage(error)
      if (!joinError) return fail(error)
      // Back to the preview, which turns camera and microphone on again
      setState((now) => (now.step === "preview" ? { ...now, joining: false, joinError } : now))
      return
    }
    try {
      await import("@zoom/videosdk-ui-toolkit/dist/videosdk-ui-toolkit.css")
      flushSync(() => setState({ step: "in-call" })) // the toolkit measures its container
      await uitoolkit.joinSession(container.current!, {
        videoSDKJWT: call.token,
        sessionName: call.topic,
        userName: call.name,
        // No debug: it showed a tracking id, "(WebRTC)", an info block and resolution buttons in the
        // call; Zoom's client comes from window.zmClient instead (applyChoice, review of #34 by CS 2).
        featuresOptions: {
          preview: { enable: false }, // ours, before (components/call-preview.tsx)
          video: { enable: true },
          audio,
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
      running = { toolkit: uitoolkit, host: setup.role === "owner" }
      const start = Date.parse(setup.start)
      setPlanned({ start, end: start + setup.duration_minutes * 60_000 })
      // Only after joinSession: before it, the toolkit has no session to listen to.
      let closed = false
      uitoolkit.onSessionClosed(() => {
        closed = true
        if (leaving) return // leaveTo goes on by itself
        leaving = true
        // #54: closed by the partner who ended the session for both, or left as before
        fetchSetup().then(
          (latest) => window.location.assign(latest.ended_at ? ratePage : sessionPage),
          () => window.location.assign(sessionPage),
        )
      })
      await applyChoice(uitoolkit, choice, () => closed)
    } catch (error) {
      fail(error)
    }
  }

  const inCall = state.step === "in-call"
  const full = inCall && fullScreen.active
  const endable = inCall && planned !== null && now >= planned.start && now < planned.end

  // #54: the partner ended the session for both and left, or ended it on the session page: the
  // server says so. Every 5 seconds while in the call; a failed request just waits for the next.
  useEffect(() => {
    if (!inCall) return
    const timer = window.setInterval(() => {
      fetchSetup().then(
        (setup) => {
          if (setup.ended_at) void leaveTo(ratePage)
        },
        () => undefined,
      )
    }, 5_000)
    return () => window.clearInterval(timer)
  }, [inCall])

  return (
    <div className={full ? "call-page flex h-svh flex-col" : "call-page flex min-h-svh flex-col"} data-full={full || undefined}>
      {!full && (
        <header className="flex min-h-14 w-full items-center justify-between gap-4 px-4 sm:px-6">
          <span className="flex items-center gap-2 text-[1.05rem] font-medium tracking-[-0.02em]">
            <Logo className="size-6 text-primary" />
            Sankt Ready
          </span>
          <span className="flex flex-wrap items-center justify-end gap-4">
            {endable && <EndForBoth />}
            {inCall && fullScreen.supported && (
              <BarButton onClick={fullScreen.enter}>
                <Maximize aria-hidden className="size-4!" />
                Full screen
              </BarButton>
            )}
            <a href={sessionPage} className="inline-flex items-center gap-1.5 text-sm underline underline-offset-4">
              <ArrowLeft aria-hidden className="size-4" />
              Back to the session
            </a>
          </span>
        </header>
      )}
      <main
        className={
          full
            ? "flex min-h-0 flex-1 flex-col"
            : inCall
              ? "flex min-h-0 flex-1 flex-col px-2 pb-2 sm:px-4 sm:pb-4"
              : "mx-auto w-full max-w-[1200px] px-4 pb-16 sm:px-6"
        }
      >
        {state.step === "loading" && <p className="mt-10 text-muted-foreground">Loading…</p>}
        {state.step === "preparing" && <p className="mt-10 text-muted-foreground">Getting the call ready…</p>}
        {state.step === "preview" && (
          <CallPreview
            title={`Mock interview with ${firstName(state.setup.partner.name)}`}
            name={state.name}
            joining={state.joining}
            joinError={state.joinError}
            onJoin={(choice) => {
              setState({ ...state, joining: true, joinError: "" })
              join(state.setup, state.toolkit, choice)
            }}
          />
        )}
        {state.step === "error" && (
          <div className="mt-10 grid justify-items-start gap-4">
            <p className="text-destructive">{state.message}</p>
            <Button asChild variant="outline">
              <a href={sessionPage}>
              <ArrowLeft aria-hidden />
              Back to the session
            </a>
            </Button>
          </div>
        )}
        {state.step === "notice" && <Notice onAccept={() => prepare(state.setup, true)} />}
        {/* In full screen the whole page goes full screen, not only the call: the toolkit opens its
            menus and dialogs (Leave, End for all) at the end of the page, outside the call, and
            they would not show (review of #34 by CS 2). The header goes, a bar of its own brings
            the way back: a button on top of the call covered the toolkit's controls (test of CS 1). */}
        <div className={inCall ? "flex min-h-[480px] flex-1 flex-col" : "hidden"}>
          {full && (
            <div className="flex! items-center! justify-between! gap-4! px-4! py-2! text-white!">
              <span className="text-sm! opacity-80">{callTitle}</span>
              <span className="flex! items-center! gap-4!">
                {endable && <EndForBoth dark />}
                <BarButton onClick={fullScreen.exit} dark>
                  <Minimize aria-hidden className="size-4!" />
                  Exit full screen
                </BarButton>
              </span>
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
function BarButton({
  onClick,
  dark = false,
  disabled = false,
  children,
}: {
  onClick: () => void
  dark?: boolean
  disabled?: boolean
  children: ReactNode
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={`inline-flex! cursor-pointer! items-center! gap-1.5! rounded-full! border! px-3! py-1.5! text-sm! font-medium! disabled:cursor-default! disabled:opacity-60! ${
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
 * #54: "End session for both", asked once more in place (a pop-up of ours would sit under the
 * toolkit's styles, see BarButton). An error of the server (not started, already over) shows here.
 */
function EndForBoth({ dark = false }: { dark?: boolean }) {
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")

  async function end() {
    setBusy(true)
    try {
      await endForBoth()
    } catch (failed) {
      setError(message(failed))
      setBusy(false)
    }
  }

  if (!asking) {
    return (
      <BarButton
        dark={dark}
        onClick={() => {
          setError("")
          setAsking(true)
        }}
      >
        End session for both
      </BarButton>
    )
  }
  return (
    <span role="group" aria-label="End the session for both" className="flex! flex-wrap! items-center! gap-2!">
      <span role={error ? "alert" : undefined} className={`text-sm! ${error ? "text-destructive!" : ""}`}>
        {error || "End it for both of you?"}
      </span>
      <BarButton dark={dark} disabled={busy} onClick={end}>
        {busy ? "Ending…" : "Yes, end it"}
      </BarButton>
      <BarButton dark={dark} disabled={busy} onClick={() => setAsking(false)}>
        Keep going
      </BarButton>
    </span>
  )
}

type ZoomClient = ReturnType<Toolkit["getClient"]> // typed as any by the toolkit

/**
 * Zoom's client. The toolkit sets window.zmClient once the session is connected, which comes after
 * joinSession: looked for ten times a second until then, however long joining takes, or until the
 * session closes. With 30 seconds at most, the camera stayed off on a slow connection (second
 * review of #34 by CS 2). getClient() gives it only with debug, which shows debug details in the
 * call (review of #34 by CS 2). Neither is documented; found in the toolkit 2.6.0-1, check after an
 * update.
 */
async function zoomClient(uitoolkit: Toolkit, closed: () => boolean): Promise<ZoomClient> {
  const found = () => (window as unknown as { zmClient?: ZoomClient }).zmClient ?? uitoolkit.getClient()
  while (!found() && !closed()) await new Promise((done) => setTimeout(done, 100))
  return found()
}

/**
 * The choice of our preview, in the call. The devices: the preview stored them where the toolkit
 * looks for them (components/call-preview.tsx), and audio joins muted or not as chosen (muteEntry,
 * join above). Without its own preview the toolkit joins with the camera off, so it is turned on
 * here through Zoom's client, as soon as the session is connected; the microphone is checked again
 * once audio is joined (the toolkit asks "Join audio?" itself: browsers start audio only after a
 * click). Found in the test of CS 1: without the client the camera stayed off and the default
 * microphone was used. A step that fails is logged and leaves the toolkit's state; its controls
 * work as usual.
 */
async function applyChoice(uitoolkit: Toolkit, choice: MediaChoice, closed: () => boolean) {
  const client = await zoomClient(uitoolkit, closed)
  const stream = client?.getMediaStream?.()
  if (!stream) {
    if (!closed()) console.warn("Video call: no access to Zoom's client, the choice of the preview is not applied")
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
  else if (choice.camera && choice.cameraId && stream.getActiveCamera?.() !== choice.cameraId)
    await run("switching the camera", () => stream.switchCamera(choice.cameraId))

  // The microphone once audio is joined: looked at twice a second rather than through the toolkit's
  // events, which did not bring the chosen microphone in the test of CS 1. For 10 minutes at most.
  // Only the device: muted or not is right from the start (muteEntry), and setting it again here
  // overruled whoever pressed the toolkit's button in that moment (second review of #34 by CS 2).
  const microphoneId = choice.micId
  if (!microphoneId) return
  const microphone = async () => {
    if (stream.getActiveMicrophone?.() !== microphoneId)
      await run("switching the microphone", () => stream.switchMicrophone(microphoneId))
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

/**
 * The Fullscreen API on the whole page (see the stage above); Safari on the iPhone has none, so the
 * button only shows where it works.
 */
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
    enter: () => void document.documentElement.requestFullscreen().catch(() => undefined),
    exit: () => void document.exitFullscreen().catch(() => undefined),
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
          <a href={sessionPage}>
              <ArrowLeft aria-hidden />
              Back to the session
            </a>
        </Button>
      </div>
    </div>
  )
}
