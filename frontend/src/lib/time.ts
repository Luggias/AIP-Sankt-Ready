/**
 * Times: the API speaks UTC (ISO strings with a zone), people think in St. Gallen time.
 * Everything a student types or reads is Europe/Zurich, including the switch to summer time.
 */
export const ZONE = "Europe/Zurich"

const parts = new Intl.DateTimeFormat("en-GB", {
  timeZone: ZONE,
  hourCycle: "h23",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
})

/** How far Zurich wall-clock time is ahead of UTC at a given instant, in ms. */
function zurichOffset(instant: number) {
  const p = Object.fromEntries(parts.formatToParts(new Date(instant)).map((x) => [x.type, x.value]))
  const asUtc = Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour, +p.minute)
  return asUtc - Math.floor(instant / 60_000) * 60_000
}

/** "2026-12-10" + "14:00" in Zurich -> "2026-12-10T13:00:00.000Z". */
export function zurichToUtcIso(date: string, time: string) {
  const [y, mo, d] = date.split("-").map(Number)
  const [h, mi] = time.split(":").map(Number)
  const wall = Date.UTC(y, mo - 1, d, h, mi)
  let instant = wall - zurichOffset(wall)
  instant = wall - zurichOffset(instant) // second pass: right offset around the DST switch
  return new Date(instant).toISOString()
}

/** Today's date in Zurich as "YYYY-MM-DD" (for <input type="date"> limits). */
export function zurichDate(offsetDays = 0) {
  const p = Object.fromEntries(
    parts.formatToParts(new Date(Date.now() + offsetDays * 86_400_000)).map((x) => [x.type, x.value]),
  )
  return `${p.year}-${p.month}-${p.day}`
}

const dayFormat = new Intl.DateTimeFormat("en-GB", {
  timeZone: ZONE,
  weekday: "long",
  day: "numeric",
  month: "long",
})
const timeFormat = new Intl.DateTimeFormat("en-GB", { timeZone: ZONE, hour: "2-digit", minute: "2-digit" })

/** "Thursday 10 December" */
export const formatDay = (iso: string) => dayFormat.format(new Date(iso))

/** "14:00–15:00" */
export function formatTimeRange(iso: string, minutes: number) {
  const start = new Date(iso)
  return `${timeFormat.format(start)}–${timeFormat.format(new Date(start.getTime() + minutes * 60_000))}`
}

/** Group items by their Zurich day, keeping the order. */
export function byDay<T extends { start: string }>(items: T[]) {
  const groups: { day: string; items: T[] }[] = []
  for (const item of items) {
    const day = formatDay(item.start)
    const last = groups[groups.length - 1]
    if (last?.day === day) last.items.push(item)
    else groups.push({ day, items: [item] })
  }
  return groups
}

/**
 * Whatever was typed, as a quarter hour, rounded up: "14" -> 14:00, "1407" -> 14:15,
 * "930" -> 09:30, "9.50" -> 10:00, "21:46" -> 22:00. Null if it is not a time.
 */
export function toQuarterHour(text: string): string | null {
  const t = text.trim()
  let hours: number
  let minutes: number
  if (/^\d{3,4}$/.test(t)) {
    hours = Number(t.slice(0, -2))
    minutes = Number(t.slice(-2))
  } else {
    const match = t.match(/^(\d{1,2})(?:\s*[:.hH]\s*|\s+)?(\d{1,2})?$/)
    if (!match) return null
    hours = Number(match[1])
    minutes = match[2] === undefined ? 0 : Number(match[2].padEnd(2, "0"))
  }
  if (hours > 23 || minutes > 59) return null
  minutes = Math.ceil(minutes / 15) * 15
  if (minutes === 60) {
    hours += 1
    minutes = 0
  }
  if (hours > 23) return "23:45"
  return `${String(hours).padStart(2, "0")}:${String(minutes).padStart(2, "0")}`
}
