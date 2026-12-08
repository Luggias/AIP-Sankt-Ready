/**
 * Blacklist points as peaks of the Alpstein, one per allowed point, rising toward the Säntis like the
 * onboarding ridge (design review of CS 2, decision Lukas 8.12.2026). A peak fills in plum per point;
 * only a suspension turns them red, so a single point reads as a note, not an alarm.
 */
const PEAK_W = 120
const H = 56

// a soft peak, left foot to right foot; the summit a little off centre like a real ridge
const peak = (x: number, height: number) =>
  `M${x},${H} C${x + 30},${H - height * 0.55} ${x + 46},${H - height} ${x + 62},${H - height} ` +
  `C${x + 76},${H - height} ${x + 92},${H - height * 0.5} ${x + PEAK_W},${H} Z`

export function PointsPeaks({ points, max, suspended }: { points: number; max: number; suspended: boolean }) {
  const filled = suspended ? max : Math.min(points, max)
  const width = max * PEAK_W - (max - 1) * 24 // the peaks overlap at their feet
  return (
    <svg
      viewBox={`0 0 ${width} ${H}`}
      className="h-14 w-auto max-w-full"
      role="img"
      aria-label={suspended ? "Suspended" : `${points} of ${max} points`}
    >
      {Array.from({ length: max }, (_, i) => {
        const on = i < filled
        return (
          <path
            key={i}
            d={peak(i * (PEAK_W - 24), 38 + (i * 16) / Math.max(max - 1, 1))}
            fill={on ? (suspended ? "var(--destructive)" : "var(--primary)") : "var(--muted)"}
            stroke="var(--background)"
            strokeWidth={2}
            className="transition-[fill] duration-(--t3) ease-(--ease)"
          />
        )
      })}
    </svg>
  )
}
