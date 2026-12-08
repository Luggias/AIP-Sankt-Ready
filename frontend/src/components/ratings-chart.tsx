import { formatScore, type ReceivedRating, SCORE_FIELDS } from "@/lib/ratings"

/**
 * #53, redrawn in the design review of CS 2: one small chart per score instead of four lines that
 * cross. Each tile reads at a glance: the newest value large, the line of all values below it, the
 * newest point marked. Plain SVG, so the page needs no chart library.
 */
export function RatingsChart({ ratings }: { ratings: ReceivedRating[] }) {
  const oldestFirst = [...ratings].reverse()
  return (
    <ul className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      {SCORE_FIELDS.map((field) => {
        const points = oldestFirst
          .map((r) => ({ at: r.session_start, value: r[field.key] }))
          .filter((p): p is { at: string; value: number } => p.value !== null)
        const last = points.at(-1)
        const mine = field.key === "performance"
        return (
          <li key={field.key} className="grid gap-1 rounded-2xl bg-card px-4 pt-3 pb-4">
            <p className="text-sm text-muted-foreground">
              {field.label}
              {/* FR-16: as the old legend said, visible, not only for screen readers (code review CS 2) */}
              {mine && <span className="block text-xs">Only you see it</span>}
            </p>
            {/* the newest score, said so: the rest of the page shows means (review of #74 by CS 1) */}
            <p className="flex items-baseline gap-1.5">
              <span className="text-3xl tracking-[-0.03em] tabular-nums">{last ? formatScore(last.value) : "–"}</span>
              {last && <span className="text-xs text-muted-foreground">latest</span>}
            </p>
            <Sparkline points={points} label={field.label} />
          </li>
        )
      })}
    </ul>
  )
}

const W = 120
const H = 32
const PAD = 3

function Sparkline({ points, label }: { points: { at: string; value: number }[]; label: string }) {
  if (points.length < 2) return <div className="aspect-[120/32]" />
  // 1 at the bottom, 5 at the top, the same scale in every tile so they can be compared
  const x = (i: number) => PAD + (i / (points.length - 1)) * (W - 2 * PAD)
  const y = (v: number) => H - PAD - ((v - 1) / 4) * (H - 2 * PAD)
  const path = points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(p.value).toFixed(1)}`).join(" ")
  const last = points.length - 1
  return (
    <svg
      viewBox={`0 0 ${W} ${H}`}
      className="mt-1 h-auto w-full overflow-visible"
      role="img"
      aria-label={`${label} over ${points.length} sessions: ${points.map((p) => formatScore(p.value)).join(", ")}`}
    >
      <path
        d={path}
        fill="none"
        stroke="var(--chart-2)"
        strokeWidth={1.75}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {/* the newest score, the one shown large above */}
      <circle cx={x(last)} cy={y(points[last].value)} r={3} fill="var(--primary)" />
    </svg>
  )
}
