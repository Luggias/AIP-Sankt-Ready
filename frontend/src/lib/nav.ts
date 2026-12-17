import { CalendarPlus, CalendarSearch, House } from "lucide-react"

/** The main pages for logged-in students, in the header and in the footer. */
// The calendar is in the account menu since #50 (weekly of 2.12.2026): set up once, rarely opened.
// The icons show only on phones, in the bar at the bottom.
export const NAV = [
  { to: "/overview", label: "Overview", icon: House },
  { to: "/find", label: "Book a slot", icon: CalendarSearch },
  { to: "/slots", label: "Publish slots", icon: CalendarPlus },
]
