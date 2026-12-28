import { CalendarPlus, CalendarSearch, House, MessagesSquare } from "lucide-react"

import type { Me } from "@/lib/auth"

/** The main pages for logged-in students, in the header and in the footer. */
// The calendar is in the account menu since #50 (weekly of 2.12.2026): set up once, rarely opened.
// The icons show only on phones, in the bar at the bottom.
export const NAV = [
  { to: "/overview", label: "Overview", icon: House },
  { to: "/find", label: "Book a slot", icon: CalendarSearch },
  { to: "/slots", label: "Publish slots", icon: CalendarPlus },
  { to: "/partners", label: "Partners", icon: MessagesSquare }, // #91, with the unread messages
]

/**
 * The main button of the start page and the footer: a student goes on where they left, not to a
 * second profile (design review of CS 2), and nobody ends at the login. `me` as useMe gives it.
 */
export function nextStep(me: Me | null | undefined): [to: string, label: string] {
  if (me?.profile) return ["/overview", "Go to your overview"]
  if (me) return ["/onboarding", "Finish your profile"]
  return ["/onboarding", "Create profile"]
}
