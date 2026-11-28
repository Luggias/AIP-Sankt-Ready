/**
 * ADR-0006: the video call of one session, an extension of FR-11. Its own page (call.html, loaded in
 * full from the session page): Zoom's UI Toolkit brings its own React and global styles, which must
 * not reach the other pages.
 *
 * The server decides who may join and when (app/api/call.py); this page asks once for the notice on
 * what Zoom receives (NFR-5), fetches a token and hands it to the toolkit.
 */
import { useEffect, useRef, useState } from "react"
import { flushSync } from "react-dom"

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

type State =
  | { step: "loading" }
  | { step: "error"; message: string }
  | { step: "notice"; setup: Setup }
  | { step: "ready"; setup: Setup }
  | { step: "joining" }
  | { step: "in-call" }

function message(error: unknown) {
  return error instanceof ApiError || error instanceof Error ? error.message : "Something went wrong."
}

export function CallPage() {
  const [state, setState] = useState<State>(() =>
    bookingId === null ? { step: "error", message: "Session not found." } : { step: "loading" },
  )
  const container = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (bookingId === null) return
    api<Setup>(`/bookings/${bookingId}/setup`).then(
      (setup) => {
        if (!setup.video_call) setState({ step: "error", message: "This session has no video call in Sankt Ready." })
        else if (Date.now() < Date.parse(setup.call_opens_at))
          setState({ step: "error", message: `The call opens at ${formatMoment(setup.call_opens_at)}.` })
        else if (Date.now() > Date.parse(setup.call_closes_at)) setState({ step: "error", message: "The call has ended." })
        else setState({ step: setup.call_notice_accepted ? "ready" : "notice", setup })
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

  async function join(setup: Setup, acceptNotice: boolean) {
    setState({ step: "joining" })
    // The toolkit shows the Zoom session name (random, see app/services/video_call.py) as its title;
    // call.css puts this one in its place.
    const partner = setup.partner.name.split(" ")[0]
    container.current!.style.setProperty("--call-title", JSON.stringify(`Mock interview with ${partner}`))
    try {
      const call = await api<CallToken>(`/bookings/${bookingId}/call-token`, {
        method: "POST",
        body: JSON.stringify({ accept_notice: acceptNotice }),
      })
      // Loaded only here: several MB, which no other page needs.
      const [{ default: uitoolkit }] = await Promise.all([
        import("@zoom/videosdk-ui-toolkit"),
        import("@zoom/videosdk-ui-toolkit/dist/videosdk-ui-toolkit.css"),
      ])
      flushSync(() => setState({ step: "in-call" })) // the toolkit measures its container
      await uitoolkit.joinSession(container.current!, {
        videoSDKJWT: call.token,
        sessionName: call.topic,
        userName: call.name,
        featuresOptions: {
          preview: { enable: true },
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
    } catch (error) {
      setState({ step: "error", message: message(error) })
    }
  }

  return (
    <div className="min-h-svh">
      <header className="mx-auto flex min-h-16 w-full max-w-[1200px] items-center justify-between gap-4 px-4 sm:px-6">
        <span className="flex items-center gap-2 text-[1.05rem] font-medium tracking-[-0.02em]">
          <Logo className="size-6 text-primary" />
          Sankt Ready
        </span>
        <a href={sessionPage} className="text-sm underline underline-offset-4">
          Back to the session
        </a>
      </header>
      <main className="mx-auto max-w-[1200px] px-4 pb-16 sm:px-6">
        {state.step === "loading" && <p className="mt-10 text-muted-foreground">Loading…</p>}
        {state.step === "joining" && <p className="mt-10 text-muted-foreground">Connecting…</p>}
        {state.step === "error" && (
          <div className="mt-10 grid justify-items-start gap-4">
            <p className="text-destructive">{state.message}</p>
            <Button asChild variant="outline">
              <a href={sessionPage}>Back to the session</a>
            </Button>
          </div>
        )}
        {state.step === "notice" && <Notice onAccept={() => join(state.setup, true)} />}
        {state.step === "ready" && (
          <div className="mt-10 grid max-w-2xl justify-items-start gap-4">
            <h1 className="text-title font-normal">Video call</h1>
            <p className="text-muted-foreground">
              Check your camera and microphone on the next screen, then join.
            </p>
            <Button onClick={() => join(state.setup, false)}>Join the call</Button>
          </div>
        )}
        <div ref={container} className={state.step === "in-call" ? "mt-2 h-[min(80svh,760px)]" : "hidden"} />
      </main>
    </div>
  )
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
