/**
 * A page restored from the browser's back/forward cache would show the data of a session that may
 * have ended (logout on a shared computer, then Back). Load it again, so the server decides
 * (security review of the cleanup after #18). Imported by both entries, main.tsx and call.tsx: the
 * call page keeps a token in memory that "Join" would use without asking again (review of #37).
 */
window.addEventListener("pageshow", (event) => {
  if (event.persisted) window.location.reload()
})
