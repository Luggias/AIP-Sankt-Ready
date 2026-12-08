/**
 * Initials in one of three quiet tones, fixed per person: Anna has the same colour in the overview, the
 * search and her session, so she is recognised before her name is read (design review of CS 2).
 */
const TONES = [
  "bg-accent text-accent-foreground",
  "bg-success/15 text-[color-mix(in_oklab,var(--success)_78%,var(--foreground))]",
  "bg-muted text-foreground",
]

export function initialsOf(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean)
  if (!parts.length) return "?"
  return (parts[0].charAt(0) + (parts.length > 1 ? parts[parts.length - 1].charAt(0) : "")).toUpperCase()
}

function toneOf(name: string) {
  let hash = 0
  for (const char of name) hash = (hash * 31 + char.charCodeAt(0)) | 0
  return TONES[Math.abs(hash) % TONES.length]
}

export function Avatar({ name, size = "md" }: { name: string; size?: "md" | "lg" }) {
  const box = size === "lg" ? "size-11 text-sm" : "size-9 text-xs"
  return (
    <span
      aria-hidden
      className={`inline-grid shrink-0 place-items-center rounded-full font-semibold tracking-wide ${box} ${toneOf(name)}`}
    >
      {initialsOf(name)}
    </span>
  )
}
