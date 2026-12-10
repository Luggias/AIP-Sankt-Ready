import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { api, ApiError } from "@/lib/api"

/** #55: the PDFs of a session, without their content (GET /bookings/{id}/files). */
export type SessionFile = {
  id: number
  name: string
  size: number
  mine: boolean // only one's own files can be deleted
  uploaded_at: string
}

export type SessionFiles = {
  files: SessionFile[]
  uploads_open: boolean // until the session is over, also when ended early (#54)
  max_files: number // per person: each of the two has their own places
  max_bytes: number
}

const filesKey = (bookingId: number) => ["session-files", bookingId]

export const fileUrl = (bookingId: number, fileId: number) => `/api/bookings/${bookingId}/files/${fileId}`

/** The bytes for the preview (components/pdf-preview.tsx); a 404 when the file or the session is gone. */
export async function loadFile(bookingId: number, fileId: number): Promise<ArrayBuffer> {
  const response = await fetch(`/api/bookings/${bookingId}/files/${fileId}`, { credentials: "same-origin" })
  if (!response.ok) throw new ApiError(response.status, null)
  return response.arrayBuffer()
}

/** The partner's files come in like the setup: on returning to the tab and every 30 seconds. */
export const useSessionFiles = (bookingId: number) =>
  useQuery({
    queryKey: filesKey(bookingId),
    queryFn: () => api<SessionFiles>(`/bookings/${bookingId}/files`),
    refetchOnWindowFocus: true,
    refetchInterval: 30_000,
  })

function useFilesChange<T>(bookingId: number, request: (input: T) => Promise<SessionFiles>) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: request,
    onSuccess: (files) => client.setQueryData(filesKey(bookingId), files),
    onError: () => client.invalidateQueries({ queryKey: filesKey(bookingId) }), // e.g. the session ended
  })
}

/**
 * The body is the PDF itself, like the CV. The name goes URL-encoded in a header, not in the query: the server logs
 * the path with the query, and a CV's name is often the student's own. The server cleans it.
 */
export const useUploadFile = (bookingId: number) =>
  useFilesChange(bookingId, (file: File) =>
    api<SessionFiles>(`/bookings/${bookingId}/files`, {
      method: "POST",
      headers: { "Content-Type": "application/pdf", "X-File-Name": encodeURIComponent(file.name) },
      body: file,
    }),
  )

export const useDeleteFile = (bookingId: number) =>
  useFilesChange(bookingId, (fileId: number) =>
    api<SessionFiles>(`/bookings/${bookingId}/files/${fileId}`, {
      method: "DELETE",
    }),
  )

/** 2.4 MB, 380 KB */
export function formatSize(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  return `${Math.max(1, Math.round(bytes / 1024))} KB`
}
