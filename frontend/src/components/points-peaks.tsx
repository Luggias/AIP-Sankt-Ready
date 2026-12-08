/**
 * Blacklist points as peaks of the Alpstein, one per allowed point, rising toward the Säntis like the
 * onboarding ridge (design review of CS 2, decision Lukas 8.12.2026). A peak fills in plum per point;
 * only a suspension turns them red, so a single point reads as a note, not an alarm.
 */
const H = 54
const STEP = 90 // the peaks overlap: each starts before the last one ends
const PEAK_W = 130

/**
 * A limestone peak in straight lines, as in the design draft: up to a shoulder, a small dip, then the
 * summit. The last one does not fall back to the ground; it runs on as the ridge to the edge.
 */
function peak(x: number, summit: number, last: boolean): string {
  const rise = `M${x} ${H} L${x + 40} ${summit + 20} L${x + 70} ${summit + 28} L${x + 100} ${summit}`
  return last ? `${rise} L${x + 120} ${summit + 14} L${x + 120} ${H}Z` : `${rise} L${x + PEAK_W} ${H}Z`
}

export function PointsPeaks({ points, max, suspended }: { points: number; max: number; suspended: boolean }) {
  const filled = suspended ? max : Math.min(points, max)
  const width = (max - 1) * STEP + 120
  return (
    <svg
      viewBox={`0 0 ${width} ${H}`}
      preserveAspectRatio="none"
      className="block h-14 max-w-full"
      style={{ width }} // as wide as the draft, so the peaks keep its slope; narrower on a small screen
      role="img"
      aria-label={suspended ? "Suspended" : `${points} of ${max} points`}
    >
      {Array.from({ length: max }, (_, i) => (
        <path
          key={i}
          d={peak(i * STEP, 10 - (4 * i) / Math.max(max - 1, 1), i === max - 1)}
          fill={i < filled ? (suspended ? "var(--destructive)" : "var(--primary)") : "var(--line)"}
          className="transition-[fill] duration-(--t3) ease-(--ease)"
        />
      ))}
    </svg>
  )
}
