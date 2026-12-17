/**
 * Onboarding progress drawn as the Alpstein ridge: the plum line climbs towards the Säntis
 * as the student moves through the steps. The one expressive element of the onboarding.
 */
// The footer puts a dot on the peak (640,0) by hand: move it there too if the peak moves.
export const RIDGE =
  "M0,46 C50,44 90,40 130,38 C180,35 210,28 260,30 C300,32 330,24 370,20 C410,16 440,22 480,18 L520,12 L560,8 L590,10 L620,4 L640,0 L660,6 L680,10"

export function RidgeProgress({
  steps,
  current,
}: {
  steps: string[]
  current: number // 0-based
}) {
  const progress = steps.length > 1 ? current / (steps.length - 1) : 1
  return (
    <div>
      <svg
        viewBox="0 -4 680 54"
        className="h-12 w-full overflow-visible"
        role="progressbar"
        aria-valuemin={1}
        aria-valuemax={steps.length}
        aria-valuenow={current + 1}
        aria-valuetext={`Step ${current + 1} of ${steps.length}: ${steps[current]}`}
      >
        <path d={RIDGE} pathLength={100} fill="none" stroke="var(--line)" strokeWidth={2} />
        <path
          d={RIDGE}
          pathLength={100}
          fill="none"
          stroke="var(--primary)"
          strokeWidth={2.5}
          strokeLinecap="round"
          strokeDasharray={`${Math.max(progress * 100, 0.01)} 100`}
          className="transition-[stroke-dasharray] duration-700 ease-out motion-reduce:transition-none"
        />
        {/* Säntis tower: reached when the profile is done */}
        <line
          x1={640}
          y1={0}
          x2={640}
          y2={-6}
          stroke={progress >= 1 ? "var(--primary)" : "var(--line)"}
          strokeWidth={1.5}
          strokeLinecap="round"
        />
      </svg>
      <ol className="mt-3 hidden grid-flow-col gap-2 text-[0.8125rem] whitespace-nowrap sm:grid" style={{ gridAutoColumns: "1fr" }}>
        {steps.map((step, i) => (
          <li
            key={step}
            aria-current={i === current ? "step" : undefined}
            className={i === current ? "font-medium text-foreground" : i < current ? "text-foreground/70" : "text-muted-foreground"}
          >
            <span className="tabular-nums">{i + 1}</span> {step}
          </li>
        ))}
      </ol>
      <p className="mt-3 text-sm text-muted-foreground sm:hidden">
        Step {current + 1} of {steps.length}: <span className="text-foreground">{steps[current]}</span>
      </p>
    </div>
  )
}
