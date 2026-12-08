/**
 * Booked, setup, session, rate: the four steps of every session, with the one it is at marked (design
 * review of CS 2). `at`: 1 the setup is open, 2 the setup is agreed, 3 the session took place.
 */
const STEPS = ["Booked", "Setup", "Session", "Rate"]

export function SessionSteps({ at }: { at: 1 | 2 | 3 }) {
  return (
    <ol className="grid grid-cols-4 gap-2 text-xs" aria-label="Steps of this session">
      {STEPS.map((step, i) => (
        <li
          key={step}
          aria-current={i === at ? "step" : undefined}
          className={`grid gap-1.5 ${
            i < at
              ? "text-[color-mix(in_oklab,var(--success)_78%,var(--foreground))]"
              : i === at
                ? "font-medium text-foreground"
                : "text-muted-foreground"
          }`}
        >
          <span
            aria-hidden
            className={`h-1 rounded-full ${
              i < at
                ? "bg-success"
                : i === at
                  ? "bg-[linear-gradient(to_right,var(--primary)_50%,var(--border)_50%)]"
                  : "bg-border"
            }`}
          />
          {step}
          <span className="sr-only">{i < at ? ", done" : i === at ? ", now" : ""}</span>
        </li>
      ))}
    </ol>
  )
}
