import type { LucideIcon } from "lucide-react"
import { Briefcase, Calculator, MessageCircle } from "lucide-react"

import type { Format } from "@/lib/auth"

/**
 * One icon per thing, used the same on every page (design proposal of CS 2, 8.12.2026). The rest of
 * the set comes straight from lucide-react where it is used: Video and MapPin for online and in person,
 * Languages, Clock for deadlines, Paperclip for files, Star for ratings.
 */
export const FORMAT_ICON: Record<Format, LucideIcon> = {
  case_study: Briefcase,
  technical: Calculator,
  personal_fit: MessageCircle,
}
