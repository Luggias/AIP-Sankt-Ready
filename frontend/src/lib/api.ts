/**
 * Minimal JSON client for the FastAPI backend. Same origin (Vite proxies /api in dev),
 * so the httpOnly session cookie is sent automatically.
 */
export class ApiError extends Error {
  readonly status: number
  readonly detail: unknown

  constructor(status: number, detail: unknown) {
    super(typeof detail === "string" ? detail : `Request failed with ${status}`)
    this.status = status
    this.detail = detail
  }
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  // new Headers() accepts objects, arrays and Headers instances; spreading a Headers instance
  // would silently drop every header (review of PR #2).
  const headers = new Headers(init.headers)
  headers.set("Accept", "application/json")
  // Only JSON strings get a JSON content type. FormData (CV upload) must keep the multipart
  // type with its boundary, which the browser sets itself.
  if (typeof init.body === "string" && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json")
  }
  const response = await fetch(`/api${path}`, { credentials: "same-origin", ...init, headers })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new ApiError(response.status, body?.detail ?? body)
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T)
}
