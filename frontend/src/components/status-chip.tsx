import type { LucideIcon } from "lucide-react"
import { CircleCheck, CircleDashed, Clock } from "lucide-react"
import type { ReactNode } from "react"

/**
 * Where something stands, in one word or a few, the same everywhere (design proposal of CS 2, 8.12.2026).
 * Three tones only: `due` it is your turn (plum), `done` nothing left to do (moss), `waiting` someone
 * else's turn or no action at all (grey). The colour is never the only sign: each tone has its icon.
 */
export type ChipTone = "due" | "done" | "waiting"

const TONES: Record<ChipTone, { className: string; icon: LucideIcon }> = {
  due: { className: "bg-primary/10 text-primary", icon: CircleDashed },
  // the moss of --success, a little darker so small text keeps its contrast on the tint
  done: {
    className: "bg-success/12 text-[color-mix(in_oklab,var(--success)_78%,var(--foreground))]",
    icon: CircleCheck,
  },
  waiting: { className: "bg-muted text-muted-foreground", icon: Clock },
}

export function StatusChip({ tone, icon, children }: { tone: ChipTone; icon?: LucideIcon; children: ReactNode }) {
  const { className, icon: ToneIcon } = TONES[tone]
  const Icon = icon ?? ToneIcon
  return (
    <span
      className={`inline-flex h-6 items-center gap-1.5 rounded-full pr-2.5 pl-2 text-xs font-medium whitespace-nowrap ${className}`}
    >
      <Icon aria-hidden className="size-3.5 shrink-0" strokeWidth={2.25} />
      {children}
    </span>
  )
}
