/**
 * Times: the API speaks UTC (ISO strings with a zone). People see and type times in the time
 * zone of their own browser, so a student on exchange in Lisbon or Singapore reads local
 * time (summer time included). HSG is in St. Gallen; when the browser is elsewhere, the
 * St. Gallen time is shown next to it (review of PR #5 by CS 1).
 */
export const HOME_ZONE = "Europe/Zurich"

function detectZone() {
  // For testing only: localStorage "sankt-ready:time-zone" = "America/New_York" pretends to be abroad.
  try {
    const override = localStorage.getItem("sankt-ready:time-zone")
    if (override) {
      new Intl.DateTimeFormat("en-GB", { timeZone: override }) // throws for an unknown zone
      return override
    }
  } catch {
    // storage blocked or unknown zone: use the browser's
  }
  return Intl.DateTimeFormat().resolvedOptions().timeZone || HOME_ZONE
}

/** The viewer's time zone, e.g. "Europe/Zurich" or "Europe/Lisbon". */
export const VIEWER_ZONE = detectZone()
export const isAbroad = VIEWER_ZONE !== HOME_ZONE

const partsFormats = new Map<string, Intl.DateTimeFormat>()
function parts(zone: string, instant: number) {
  let format = partsFormats.get(zone)
  if (!format) {
    format = new Intl.DateTimeFormat("en-GB", {
      timeZone: zone,
      hourCycle: "h23",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    })
    partsFormats.set(zone, format)
  }
  return Object.fromEntries(format.formatToParts(new Date(instant)).map((x) => [x.type, x.value]))
}

/** How far the zone's wall-clock time is ahead of UTC at a given instant, in ms. */
function zoneOffset(zone: string, instant: number) {
  const p = parts(zone, instant)
  const asUtc = Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour, +p.minute)
  return asUtc - Math.floor(instant / 60_000) * 60_000
}

/** "2026-12-10" + "14:00" in a zone -> UTC ISO string ("2026-12-10T13:00:00.000Z" for Zurich). */
export function toUtcIso(date: string, time: string, zone = VIEWER_ZONE) {
  const [y, mo, d] = date.split("-").map(Number)
  const [h, mi] = time.split(":").map(Number)
  const wall = Date.UTC(y, mo - 1, d, h, mi)
  let instant = wall - zoneOffset(zone, wall)
  instant = wall - zoneOffset(zone, instant) // second pass: right offset around the DST switch
  return new Date(instant).toISOString()
}

/** A date in the zone as "YYYY-MM-DD", today or some days from now. */
export function localDate(offsetDays = 0, zone = VIEWER_ZONE) {
  const p = parts(zone, Date.now() + offsetDays * 86_400_000)
  return `${p.year}-${p.month}-${p.day}`
}

/** An instant as a form's day and time in the zone: { date: "2026-12-10", time: "14:00" }. */
export function toLocalParts(iso: string, zone = VIEWER_ZONE) {
  const p = parts(zone, Date.parse(iso))
  return { date: `${p.year}-${p.month}-${p.day}`, time: `${p.hour}:${p.minute}` }
}

/** Short name of a zone for labels: "Lisbon" from "Europe/Lisbon". */
export const zoneLabel = (zone = VIEWER_ZONE) => zone.split("/").pop()!.replaceAll("_", " ")

/** "Tue 15 Dec" in the zone: a day in a status chip, where the long form does not fit */
export const formatShortDate = (iso: string, zone = VIEWER_ZONE) =>
  new Intl.DateTimeFormat("en-GB", { timeZone: zone, weekday: "short", day: "numeric", month: "short" }).format(
    new Date(iso),
  )

/** { weekday: "Thu", day: "10", month: "Dec" } in the zone: the date tile of the next session */
export function dateTile(iso: string, zone = VIEWER_ZONE) {
  const get = (options: Intl.DateTimeFormatOptions) =>
    new Intl.DateTimeFormat("en-GB", { timeZone: zone, ...options }).format(new Date(iso))
  return { weekday: get({ weekday: "short" }), day: get({ day: "numeric" }), month: get({ month: "short" }) }
}

/** "Thursday 10 December" in the zone */
export const formatDay = (iso: string, zone = VIEWER_ZONE) =>
  new Intl.DateTimeFormat("en-GB", { timeZone: zone, weekday: "long", day: "numeric", month: "long" }).format(
    new Date(iso),
  )

/** "9 December 2026" in the zone: a day that may lie in an earlier year, like the start of a mail block */
export const formatDate = (iso: string, zone = VIEWER_ZONE) =>
  new Intl.DateTimeFormat("en-GB", { timeZone: zone, day: "numeric", month: "long", year: "numeric" }).format(
    new Date(iso),
  )

/** "Wed 9 Dec, 14:00" in the zone: a moment that is not a session, like the FR-12 deadline */
export const formatMoment = (iso: string, zone = VIEWER_ZONE) =>
  new Intl.DateTimeFormat("en-GB", {
    timeZone: zone,
    weekday: "short",
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(iso))

/** "14:00–15:00" in the zone */
export function formatTimeRange(iso: string, minutes: number, zone = VIEWER_ZONE) {
  const format = new Intl.DateTimeFormat("en-GB", { timeZone: zone, hour: "2-digit", minute: "2-digit" })
  const start = new Date(iso)
  return `${format.format(start)}–${format.format(new Date(start.getTime() + minutes * 60_000))}`
}

/** Group items by their day in the viewer's zone, keeping the order. */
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
