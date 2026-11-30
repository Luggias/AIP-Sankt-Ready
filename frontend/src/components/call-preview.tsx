/**
 * ADR-0006: our own check of camera and microphone before the video call, in the design of the
 * app, instead of the preview of Zoom's UI Toolkit. It uses the browser's own media APIs
 * (getUserMedia for the picture, an AudioContext for the level): nothing goes to Zoom before
 * "Join". The device ids are the browser's, the same Zoom uses, so the choice (camera and
 * microphone on or off, which devices) goes to the call as it is (pages/call.tsx, applyChoice).
 *
 * Each change of camera or microphone stops the old capture before the new one starts, in order:
 * two captures of one camera at once fail in some browsers (the first version showed no picture).
 */
import { Mic, MicOff, Video, VideoOff } from "lucide-react"
import { type ReactNode, useEffect, useId, useRef, useState } from "react"

import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"

export interface MediaChoice {
  camera: boolean
  mic: boolean
  cameraId?: string
  micId?: string
}

/**
 * The toolkit keeps the devices a student picked in its own settings under these keys (id and name
 * both, or it ignores them) and joins with them; found in the toolkit 2.6.0-1, check after an update.
 */
const TOOLKIT_DEVICE_KEYS = {
  camera: ["activeCameraDeviceId", "activeCameraDeviceLabel"],
  mic: ["activeMicrophoneDeviceId", "activeMicrophoneLabel"],
} as const

function rememberForToolkit(kind: keyof typeof TOOLKIT_DEVICE_KEYS, device?: MediaDeviceInfo) {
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

export function CallPreview({
  title,
  name,
  joining,
  onJoin,
}: {
  title: string
  name: string
  joining: boolean
  onJoin: (choice: MediaChoice) => void
}) {
  const video = useRef<HTMLVideoElement>(null)
  const camera = useRef<MediaStream | null>(null)
  const microphone = useRef<MediaStream | null>(null)
  const [devices, setDevices] = useState<Devices | null>(null) // null: not asked yet
  const [choice, setChoice] = useState<MediaChoice>({ camera: true, mic: true })
  const [cameraError, setCameraError] = useState("")
  const [micError, setMicError] = useState("")
  const [level, setLevel] = useState(0)

  // Ask once for both, then list the devices: only with permission do they have ids and names.
  useEffect(() => {
    let gone = false
    navigator.mediaDevices
      .getUserMedia({ video: true, audio: true })
      .then(stop, () => undefined) // the error shows when each is started below
      .then(() => navigator.mediaDevices.enumerateDevices())
      .then((all) => {
        if (gone) return
        const cameras = all.filter((d) => d.kind === "videoinput" && d.deviceId)
        const mics = all.filter((d) => d.kind === "audioinput" && d.deviceId)
        setDevices({ cameras, mics })
        setChoice((c) => ({ ...c, cameraId: cameras[0]?.deviceId, micId: mics[0]?.deviceId }))
      })
      .catch(() => !gone && setDevices({ cameras: [], mics: [] }))
    return () => {
      gone = true
    }
  }, [])

  // The camera picture: a new capture for each change, the old one stopped first.
  useEffect(() => {
    if (!devices || !choice.camera) return
    let gone = false
    const element = video.current
    const constraints = choice.cameraId ? { deviceId: { exact: choice.cameraId } } : true
    navigator.mediaDevices.getUserMedia({ video: constraints }).then(
      (stream) => {
        if (gone) return stop(stream)
        camera.current = stream
        setCameraError("")
        if (element) element.srcObject = stream
      },
      (error) => {
        console.warn("Camera preview failed:", error instanceof DOMException ? error.name : error)
        if (!gone) setCameraError(problem(error, "camera"))
      },
    )
    return () => {
      gone = true
      stop(camera.current)
      camera.current = null
      if (element) element.srcObject = null
    }
  }, [devices, choice.camera, choice.cameraId])

  // The microphone level, read ten times a second while the microphone is on.
  useEffect(() => {
    if (!devices || !choice.mic) return
    let gone = false
    let timer: number | undefined
    let context: AudioContext | undefined
    const constraints = choice.micId ? { deviceId: { exact: choice.micId } } : true
    navigator.mediaDevices.getUserMedia({ audio: constraints }).then(
      (stream) => {
        if (gone) return stop(stream)
        microphone.current = stream
        setMicError("")
        context = new AudioContext()
        const analyser = context.createAnalyser()
        analyser.fftSize = 512
        context.createMediaStreamSource(stream).connect(analyser)
        const samples = new Float32Array(analyser.fftSize)
        timer = window.setInterval(() => {
          analyser.getFloatTimeDomainData(samples)
          const rms = Math.sqrt(samples.reduce((sum, x) => sum + x * x, 0) / samples.length)
          setLevel(Math.min(1, rms * 6))
        }, 100)
      },
      (error) => {
        console.warn("Microphone preview failed:", error instanceof DOMException ? error.name : error)
        if (!gone) setMicError(problem(error, "microphone"))
      },
    )
    return () => {
      gone = true
      window.clearInterval(timer)
      context?.close().catch(() => undefined)
      stop(microphone.current)
      microphone.current = null
    }
  }, [devices, choice.mic, choice.micId])

  function join() {
    // Free camera and microphone for the call: some browsers give a device to only one user.
    stop(camera.current)
    stop(microphone.current)
    rememberForToolkit("camera", devices?.cameras.find((d) => d.deviceId === choice.cameraId))
    rememberForToolkit("mic", devices?.mics.find((d) => d.deviceId === choice.micId))
    onJoin(choice)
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
              label={choice.mic ? "Turn microphone off" : "Turn microphone on"}
              onClick={() => setChoice({ ...choice, mic: !choice.mic })}
            >
              {choice.mic ? <Mic /> : <MicOff />}
            </Toggle>
            <Toggle
              on={choice.camera}
              label={choice.camera ? "Turn camera off" : "Turn camera on"}
              onClick={() => setChoice({ ...choice, camera: !choice.camera })}
            >
              {choice.camera ? <Video /> : <VideoOff />}
            </Toggle>
          </div>
        </div>
        {choice.camera && cameraError && <p className="text-sm text-destructive">{cameraError}</p>}
        {choice.mic && micError && <p className="text-sm text-destructive">{micError}</p>}
      </div>

      <div className="grid content-center gap-6">
        <div className="grid gap-1">
          <h1 className="text-title font-normal">Ready to join?</h1>
          <p className="text-muted-foreground">{title}</p>
        </div>
        <DeviceSelect
          label="Camera"
          devices={devices?.cameras ?? []}
          value={choice.cameraId}
          onChange={(cameraId) => setChoice({ ...choice, cameraId })}
        />
        <div className="grid gap-2">
          <DeviceSelect
            label="Microphone"
            devices={devices?.mics ?? []}
            value={choice.micId}
            onChange={(micId) => setChoice({ ...choice, micId })}
          />
          <div className="flex items-center gap-2" aria-hidden>
            <Mic className="size-4 text-muted-foreground" />
            <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-muted">
              <div className="h-full rounded-full bg-primary transition-[width] duration-100" style={{ width: `${choice.mic ? level * 100 : 0}%` }} />
            </div>
          </div>
          <p className="text-xs text-muted-foreground">Speak: the bar moves when your microphone works.</p>
        </div>
        <Button size="lg" className="h-12 text-base" disabled={joining} onClick={join}>
          {joining ? "Joining…" : "Join the call"}
        </Button>
        <p className="text-xs text-muted-foreground">
          Nothing is sent before you join. Audio and video go through Zoom; nothing is recorded.
        </p>
      </div>
    </div>
  )
}

function Toggle({ on, label, onClick, children }: { on: boolean; label: string; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      aria-label={label}
      aria-pressed={on}
      onClick={onClick}
      className={`grid size-12 place-items-center rounded-full border transition-colors focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none [&_svg]:size-5 ${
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
  onChange,
}: {
  label: string
  devices: MediaDeviceInfo[]
  value?: string
  onChange: (id: string) => void
}) {
  const id = useId()
  return (
    <div className="grid gap-2">
      <Label htmlFor={id}>{label}</Label>
      <select
        id={id}
        value={value ?? ""}
        disabled={!devices.length}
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
