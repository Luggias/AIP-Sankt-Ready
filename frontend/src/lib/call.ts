/**
 * ADR-0006: the times of the video call, shared by the overview and the session page. The call
 * opens 10 minutes before the start and closes 30 minutes after the planned end; the server checks
 * the same times (app/api/call.py).
 */
import { useEffect, useState } from "react"

export const CALL_LABEL = "Video call in Sankt Ready"

export const callHref = (bookingId: number) => `/call.html?session=${bookingId}`

/** The current time, renewed every 15 seconds: the join button appears and goes by itself. */
export function useNow() {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 15_000)
    return () => clearInterval(timer)
  }, [])
  return now
}

export type CallPhase = "before" | "open" | "ended"

export function callPhase(opensAt: string, closesAt: string, now: number): CallPhase {
  if (now < Date.parse(opensAt)) return "before"
  return now > Date.parse(closesAt) ? "ended" : "open"
}

/**
 * Where Zoom's UI Toolkit keeps the devices a student picked (id and name both, or it ignores
 * them); our preview writes them there too (components/call-preview.tsx). Found in the toolkit
 * 2.6.0-1, check after an update.
 */
export const TOOLKIT_DEVICE_KEYS = {
  camera: ["activeCameraDeviceId", "activeCameraDeviceLabel"],
  mic: ["activeMicrophoneDeviceId", "activeMicrophoneLabel"],
  speaker: ["activeSpeakerDeviceId", "activeSpeakerLabel"],
} as const

/**
 * Where Zoom's SDK keeps its own data in the browser, among it an id of the device from Zoom: the
 * name "zoom-local-storage" in base64. Found in the SDK 2.6.10, check after an update.
 */
const ZOOM_STORAGE_KEYS = ["em9vbS1sb2NhbC1zdG9yYWdl", "zoom-local-storage"]

/**
 * Once nobody is logged in: the device names ("Lukas's AirPods") and Zoom's id of the device do not
 * stay in the browser for the next person (review of #34). Called on logout, also when it fails,
 * and when the session has ended (expired, logged out elsewhere; second review of #34 by CS 2).
 */
export function forgetCallDevices() {
  const keys = [...Object.values(TOOLKIT_DEVICE_KEYS).flat(), ...ZOOM_STORAGE_KEYS]
  try {
    keys.forEach((key) => localStorage.removeItem(key))
  } catch {
    // storage blocked: nothing was stored either
  }
}
