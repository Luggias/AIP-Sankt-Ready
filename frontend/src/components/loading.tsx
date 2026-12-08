/**
 * While a page loads: a few quiet bars in the shape of text instead of a "Loading…" line (design review
 * of CS 2). They appear only after 150 ms, so a fast answer shows no flicker; screen readers hear the label.
 */
export function Loading({ label }: { label: string }) {
  return (
    <div role="status" className="loading-in grid max-w-xl gap-3">
      <span className="sr-only">{label}</span>
      <span aria-hidden className="skeleton h-3 w-1/3" />
      <span aria-hidden className="skeleton h-6 w-2/3" />
      <span aria-hidden className="skeleton h-3 w-1/2" />
    </div>
  )
}
