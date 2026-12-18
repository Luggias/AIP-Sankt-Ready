import { vi } from "vitest"

export interface Call {
  path: string
  method: string
  body: unknown
}

/**
 * Replace fetch with fixed answers per path (`"POST /auth/register"` or `"/firms"` for GET) and
 * record every call, so a test can check what the page sent and when.
 */
export function fakeApi(answers: Record<string, { status?: number; body?: unknown }>) {
  const calls: Call[] = []
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
      const path = String(input).replace(/^\/api/, "")
      const method = init.method ?? "GET"
      const body = typeof init.body === "string" ? JSON.parse(init.body) : undefined
      calls.push({ path, method, body })
      const answer = answers[`${method} ${path}`] ?? answers[path] ?? { status: 404, body: { detail: "Not Found" } }
      return new Response(JSON.stringify(answer.body ?? null), {
        status: answer.status ?? 200,
        headers: { "Content-Type": "application/json" },
      })
    }),
  )
  return calls
}
