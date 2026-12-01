/**
 * ADR-0006: our own check of camera and microphone before the video call, in the design of the
 * app, instead of the preview of Zoom's UI Toolkit. It uses the browser's own media APIs
 * (getUserMedia for the picture, an AudioContext for the level): nothing goes to Zoom before
 * "Join". The device ids are the browser's, the same Zoom uses, so the choice (camera and
 * microphone on or off, which devices) goes to the call as it is (pages/call.tsx, applyChoice).
 *
 * Each change of camera or microphone stops the old capture, and the new one starts only once the
 * request before it is answered: two captures of one camera at once fail in some browsers (the
 * first version showed no picture), and a request cannot be called off (review of #34 by CS 2).
 * The lists of devices are read again after each capture and when a device is plugged in or out:
 * before the browser allows a capture they are empty, e.g. for a student with only a microphone.
 * A device unplugged while in use is forgotten and its capture starts again with another.
 * While the tab is hidden, or once "Join" is pressed, camera and microphone are free.
 */
import { Mic, MicOff, Video, VideoOff } from "lucide-react"
import { type ReactNode, useCallback, useEffect, useId, useRef, useState } from "react"

import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { TOOLKIT_DEVICE_KEYS } from "@/lib/call"

export interface MediaChoice {
  camera: boolean
  mic: boolean
  cameraId?: string
  micId?: string
}

type Kind = "camera" | "mic"

/** The toolkit joins with the devices stored under its keys (lib/call.ts). */
function rememberForToolkit(kind: Kind, device?: MediaDeviceInfo) {
  if (!device?.deviceId || !device.label) return
  const [idKey, labelKey] = TOOLKIT_DEVICE_KEYS[kind]
  try {
    localStorage.setItem(idKey, device.deviceId)
    localStorage.setItem(labelKey, device.label)
  } catch {
    // storage blocked: the toolkit takes the browser's default device, the choice is set in the call
  }
}

type Devices = { cameras: MediaDeviceInfo[]; mics: MediaDeviceInfo[] }

const stop = (stream: MediaStream | null) => stream?.getTracks().forEach((t) => t.stop())

/** Why the browser gave no picture or sound, for the student. */
function problem(error: unknown, what: "camera" | "microphone"): string {
  const name = error instanceof DOMException ? error.name : ""
  if (name === "NotAllowedError" || name === "SecurityError")
    return `The browser does not let Sankt Ready use your ${what}. Allow it in the site settings (the icon left of the address), then reload the page.`
  if (name === "NotReadableError" || name === "AbortError")
    return `Your ${what} is in use by another app or tab. Close it there, then turn it off and on here.`
  if (name === "NotFoundError" || name === "OverconstrainedError") return `No ${what} found.`
  return `Your ${what} could not be started.`
}

type Queue = { current: Record<Kind, Promise<void>> }

/** Runs `task` once the request before it of the same kind is answered; a failure does not stop the next. */
function enqueue(queue: Queue, kind: Kind, task: () => Promise<void>) {
  queue.current[kind] = queue.current[kind]
    .then(task)
    .catch((error) => console.warn(`Preview of the ${kind} failed:`, error))
}

/** Whether the page is hidden (another tab, minimised window). */
function useHidden() {
  const [hidden, setHidden] = useState(() => document.visibilityState === "hidden")
  useEffect(() => {
    const changed = () => setHidden(document.visibilityState === "hidden")
    document.addEventListener("visibilitychange", changed)
    return () => document.removeEventListener("visibilitychange", changed)
  }, [])
  return hidden
}

export function CallPreview({
  title,
  name,
  joining,
  joinError,
  onJoin,
}: {
  title: string
  name: string
  joining: boolean
  /** Why the last "Join" did not get through, if trying again may help (pages/call.tsx); "" if none */
  joinError: string
  onJoin: (choice: MediaChoice) => void
}) {
  const video = useRef<HTMLVideoElement>(null)
  const camera = useRef<MediaStream | null>(null)
  const microphone = useRef<MediaStream | null>(null)
  // One request per kind at a time: the next waits until the one before is answered.
  const queue = useRef<Record<Kind, Promise<void>>>({ camera: Promise.resolve(), mic: Promise.resolve() })
  const [devices, setDevices] = useState<Devices | null>(null) // null: not asked yet
  const [choice, setChoice] = useState<MediaChoice>({ camera: true, mic: true })
  // The devices the browser chose while none is picked in the lists: its defaults
  const [inUse, setInUse] = useState<{ camera?: string; mic?: string }>({})
  // Counts up when a device in use ends, so its capture starts again (`lost` below)
  const [restarts, setRestarts] = useState<Record<Kind, number>>({ camera: 0, mic: 0 })
  const [cameraError, setCameraError] = useState("")
  const [micError, setMicError] = useState("")
  const [level, setLevel] = useState(0)
  const hidden = useHidden()
  const ready = devices !== null
  const capturing = ready && !hidden && !joining

  /**
   * The lists. A device that is gone (unplugged) is forgotten, picked or the browser's default: an
   * old id would go to the call, and the camera stay off there although it was on here (second
   * review of #34 by CS 2). Without an id the call takes the browser's default.
   */
  const list = useCallback(async () => {
    const all = await navigator.mediaDevices.enumerateDevices()
    const cameras = all.filter((d) => d.kind === "videoinput" && d.deviceId)
    const mics = all.filter((d) => d.kind === "audioinput" && d.deviceId)
    const present = (found: MediaDeviceInfo[], id?: string) => (found.some((d) => d.deviceId === id) ? id : undefined)
    setDevices({ cameras, mics })
    setChoice((c) => ({ ...c, cameraId: present(cameras, c.cameraId), micId: present(mics, c.micId) }))
    setInUse((d) => ({ camera: present(cameras, d.camera), mic: present(mics, d.mic) }))
  }, [])

  /**
   * A device in use ended (unplugged, or taken by the system): its id goes, and the capture starts
   * again, with the browser's new default unless one is picked. Not called when we stop it ourselves.
   */
  const lost = useCallback((kind: Kind) => {
    setInUse((d) => ({ ...d, [kind]: undefined }))
    setRestarts((r) => ({ ...r, [kind]: r[kind] + 1 }))
  }, [])

  // Ask once for both (one prompt of the browser), then list. If that fails, e.g. without a camera,
  // each capture below asks for itself and lists again.
  useEffect(() => {
    let gone = false
    navigator.mediaDevices
      .getUserMedia({ video: true, audio: true })
      .then(stop, () => undefined) // the error shows when each is started below
      .then(() => (gone ? undefined : list()))
      .catch(() => !gone && setDevices({ cameras: [], mics: [] }))
    const changed = () => void list().catch(() => undefined)
    navigator.mediaDevices.addEventListener("devicechange", changed)
    return () => {
      gone = true
      navigator.mediaDevices.removeEventListener("devicechange", changed)
    }
  }, [list])

  // The camera picture: a new capture for each change, the old one stopped first.
  useEffect(() => {
    if (!capturing || !choice.camera) return
    let gone = false
    const element = video.current
    const constraints = choice.cameraId ? { deviceId: { exact: choice.cameraId } } : true
    enqueue(queue, "camera", async () => {
      if (gone) return
      let stream: MediaStream
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: constraints })
      } catch (error) {
        console.warn("Camera preview failed:", error instanceof DOMException ? error.name : error)
        if (!gone) setCameraError(problem(error, "camera"))
        return
      }
      if (gone) return stop(stream)
      camera.current = stream
      setCameraError("")
      setInUse((d) => ({ ...d, camera: stream.getVideoTracks()[0]?.getSettings().deviceId }))
      stream.getTracks().forEach((t) => t.addEventListener("ended", () => !gone && lost("camera")))
      if (element) element.srcObject = stream
      void list().catch(() => undefined) // now with ids and names
    })
    return () => {
      gone = true
      stop(camera.current)
      camera.current = null
      if (element) element.srcObject = null
    }
  }, [capturing, choice.camera, choice.cameraId, list, lost, restarts.camera])

  // The microphone level, read ten times a second while the microphone is on.
  useEffect(() => {
    if (!capturing || !choice.mic) return
    let gone = false
    let timer: number | undefined
    let context: AudioContext | undefined
    const resume = () => void context?.resume().catch(() => undefined)
    const constraints = choice.micId ? { deviceId: { exact: choice.micId } } : true
    enqueue(queue, "mic", async () => {
      if (gone) return
      let stream: MediaStream
      try {
        stream = await navigator.mediaDevices.getUserMedia({ audio: constraints })
      } catch (error) {
        console.warn("Microphone preview failed:", error instanceof DOMException ? error.name : error)
        if (!gone) setMicError(problem(error, "microphone"))
        return
      }
      if (gone) return stop(stream)
      microphone.current = stream
      setMicError("")
      setInUse((d) => ({ ...d, mic: stream.getAudioTracks()[0]?.getSettings().deviceId }))
      stream.getTracks().forEach((t) => t.addEventListener("ended", () => !gone && lost("mic")))
      void list().catch(() => undefined)
      context = new AudioContext()
      // Without a click on this page the browser may start it paused (after a reload, Safari), and
      // the bar would not move: resumed right away where allowed, else at the first click.
      if (context.state === "suspended") {
        resume()
        document.addEventListener("pointerdown", resume, { once: true })
      }
      const analyser = context.createAnalyser()
      analyser.fftSize = 512
      context.createMediaStreamSource(stream).connect(analyser)
      const samples = new Float32Array(analyser.fftSize)
      timer = window.setInterval(() => {
        analyser.getFloatTimeDomainData(samples)
        const rms = Math.sqrt(samples.reduce((sum, x) => sum + x * x, 0) / samples.length)
        setLevel(Math.min(1, rms * 6))
      }, 100)
    })
    return () => {
      gone = true
      window.clearInterval(timer)
      document.removeEventListener("pointerdown", resume)
      context?.close().catch(() => undefined)
      stop(microphone.current)
      microphone.current = null
    }
  }, [capturing, choice.mic, choice.micId, list, lost, restarts.mic])

  const cameraId = choice.cameraId ?? inUse.camera
  const micId = choice.micId ?? inUse.mic

  function join() {
    // Free camera and microphone for the call: some browsers give a device to only one user.
    stop(camera.current)
    stop(microphone.current)
    rememberForToolkit("camera", devices?.cameras.find((d) => d.deviceId === cameraId))
    rememberForToolkit("mic", devices?.mics.find((d) => d.deviceId === micId))
    onJoin({ ...choice, cameraId, micId })
  }

  const initials = name
    .split(" ")
    .map((part) => part[0])
    .join("")
    .slice(0, 2)
    .toUpperCase()

  return (
    <div className="mx-auto grid w-full max-w-5xl gap-8 py-6 lg:grid-cols-[minmax(0,1fr)_20rem] lg:items-center lg:gap-10">
      <div className="grid gap-4">
        <div className="relative aspect-video overflow-hidden rounded-2xl bg-[#1d1a1f]">
          <video
            ref={video}
            muted
            playsInline
            autoPlay
            className={choice.camera && !cameraError ? "size-full -scale-x-100 object-cover" : "hidden"}
          />
          {(!choice.camera || cameraError) && (
            <div className="absolute inset-0 grid place-items-center">
              <span className="grid size-24 place-items-center rounded-full bg-white/10 text-3xl font-medium text-white">
                {initials}
              </span>
            </div>
          )}
          <span className="absolute bottom-3 left-3 rounded-full bg-black/50 px-3 py-1 text-sm text-white">{name}</span>
          <div className="absolute inset-x-0 bottom-3 flex justify-center gap-3">
            <Toggle
              on={choice.mic}
              label="Microphone"
              disabled={joining}
              onClick={() => setChoice({ ...choice, mic: !choice.mic })}
            >
              {choice.mic ? <Mic /> : <MicOff />}
            </Toggle>
            <Toggle
              on={choice.camera}
              label="Camera"
              disabled={joining}
              onClick={() => setChoice({ ...choice, camera: !choice.camera })}
            >
              {choice.camera ? <Video /> : <VideoOff />}
            </Toggle>
          </div>
        </div>
        {choice.camera && cameraError && (
          <p role="alert" className="text-sm text-destructive">
            {cameraError}
          </p>
        )}
        {choice.mic && micError && (
          <p role="alert" className="text-sm text-destructive">
            {micError}
          </p>
        )}
      </div>

      <div className="grid content-center gap-6">
        <div className="grid gap-1">
          <h1 className="text-title font-normal">Ready to join?</h1>
          <p className="text-muted-foreground">{title}</p>
        </div>
        <DeviceSelect
          label="Camera"
          devices={devices?.cameras ?? []}
          value={cameraId}
          disabled={joining}
          onChange={(id) => setChoice({ ...choice, cameraId: id })}
        />
        <div className="grid gap-2">
          <DeviceSelect
            label="Microphone"
            devices={devices?.mics ?? []}
            value={micId}
            disabled={joining}
            onChange={(id) => setChoice({ ...choice, micId: id })}
          />
          <div className="flex items-center gap-2" aria-hidden>
            <Mic className="size-4 text-muted-foreground" />
            <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-muted">
              <div
                className="h-full rounded-full bg-primary transition-[width] duration-100"
                style={{ width: `${choice.mic && capturing ? level * 100 : 0}%` }}
              />
            </div>
          </div>
          <p className="text-xs text-muted-foreground">Speak: the bar moves when your microphone works.</p>
        </div>
        {joinError && !joining && (
          <p role="alert" className="text-sm text-destructive">
            {joinError}
          </p>
        )}
        <Button size="lg" className="h-12 text-base" disabled={joining} onClick={join}>
          {joining ? "Joining…" : joinError ? "Try again" : "Join the call"}
        </Button>
        <p className="text-xs text-muted-foreground">
          Nothing is sent before you join. Audio and video go through Zoom; nothing is recorded.
        </p>
      </div>
    </div>
  )
}

/** On or off: the name stays the same and aria-pressed says the state ("Microphone, pressed"). */
function Toggle({
  on,
  label,
  disabled,
  onClick,
  children,
}: {
  on: boolean
  label: string
  disabled: boolean
  onClick: () => void
  children: ReactNode
}) {
  return (
    <button
      type="button"
      aria-label={label}
      aria-pressed={on}
      disabled={disabled}
      onClick={onClick}
      className={`grid size-12 place-items-center rounded-full border transition-colors focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none disabled:opacity-60 [&_svg]:size-5 ${
        on ? "border-white/30 bg-black/40 text-white hover:bg-black/60" : "border-transparent bg-destructive text-white hover:bg-destructive/90"
      }`}
    >
      {children}
    </button>
  )
}

function DeviceSelect({
  label,
  devices,
  value,
  disabled,
  onChange,
}: {
  label: string
  devices: MediaDeviceInfo[]
  value?: string
  disabled: boolean
  onChange: (id: string) => void
}) {
  const id = useId()
  return (
    <div className="grid gap-2">
      <Label htmlFor={id}>{label}</Label>
      <select
        id={id}
        value={value ?? ""}
        disabled={disabled || !devices.length}
        onChange={(e) => onChange(e.target.value)}
        className="h-11 w-full rounded-xl border border-input bg-background px-3 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-60 md:text-sm"
      >
        {devices.length ? (
          devices.map((d, i) => (
            <option key={d.deviceId} value={d.deviceId}>
              {d.label || `${label} ${i + 1}`}
            </option>
          ))
        ) : (
          <option value="">No {label.toLowerCase()} found</option>
        )}
      </select>
    </div>
  )
}
