/**
 * ADR-0006: the times of the video call, shared by the overview and the session page. The call
 * opens 15 minutes before the start (#76) and closes 30 minutes after the planned end; the server checks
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
 * What Zoom's SDK keeps in localStorage beyond one call. The SDK that runs is the copy inside the
 * toolkit 2.6.0-1 (SDK 2.6.0, videosdk-ui-toolkit.min.esm.js), not the package @zoom/videosdk next
 * to it, which the app does not load (review of #43 by CS 2):
 * - "zoom-local-storage": the SDK's own data, among it an id of the device from Zoom;
 * - "laplace-device-id", "laplace-uuid": random ids of its usage data (telemetry, review of #43).
 *   These three as the SDK builds the key: the name in base64, or plain if that fails;
 * - "probing_rid": Zoom's tracking id of the last test of the connection;
 * - "epr_suggested": the emojis used last in the chat.
 * Left: "theme", what the browser can encode ("webcodec…") and whether WebRTC connects, the same for
 * whoever uses this device. Found in the toolkit 2.6.0-1, check after an update.
 */
const ZOOM_STORAGE_KEYS = [
  "em9vbS1sb2NhbC1zdG9yYWdl",
  "zoom-local-storage",
  "bGFwbGFjZS1kZXZpY2UtaWQ=",
  "laplace-device-id",
  "bGFwbGFjZS11dWlk",
  "laplace-uuid",
  "probing_rid",
  "epr_suggested",
]

/**
 * The SDK's data of one call, in sessionStorage (this tab): among it a meeting token of Zoom and
 * the name. Its key is "zoom-storage-" and Zoom's meeting id, in base64 like "zoom-local-storage",
 * URL-safe and without "=" (review of #37 by CS 2). Zoom removes it on leaving; it stays when the
 * page is left during the call (reload, the link back to the session). Found in the toolkit 2.6.0-1
 * (its copy of the SDK, above), check after an update.
 */
const ZOOM_SESSION_PREFIX = "zoom-storage-"

/** The name behind a key of the SDK, or "" for a key that is not base64. */
function zoomKeyName(key: string) {
  try {
    const base64 = key.replace(/-/g, "+").replace(/_/g, "/")
    return atob(base64.padEnd(Math.ceil(base64.length / 4) * 4, "="))
  } catch {
    return ""
  }
}

/**
 * Once nobody is logged in: the device names ("Lukas's AirPods"), Zoom's ids of the device and of its
 * usage data and the SDK's data of the last call do not stay in the browser for the next person
 * (review of #34, reviews of #37 and #43 by CS 2). Called on logout, also when it fails, and when
 * the session has ended (expired, logged out elsewhere; second review of #34 by CS 2). sessionStorage only in this tab:
 * a logout elsewhere reaches it once this tab gets a 401, or when the tab is closed.
 */
export function forgetCallDevices() {
  const keys = [...Object.values(TOOLKIT_DEVICE_KEYS).flat(), ...ZOOM_STORAGE_KEYS]
  try {
    keys.forEach((key) => localStorage.removeItem(key))
  } catch {
    // storage blocked: nothing was stored either
  }
  try {
    // The keys first: removing while going through sessionStorage would skip some.
    Object.keys(sessionStorage)
      .filter((key) => zoomKeyName(key).startsWith(ZOOM_SESSION_PREFIX))
      .forEach((key) => sessionStorage.removeItem(key))
  } catch {
    // storage blocked: nothing was stored either
  }
}
