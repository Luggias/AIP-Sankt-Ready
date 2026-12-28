import { useQuery } from "@tanstack/react-query"

import type { Option } from "@/components/combobox"
import { api } from "@/lib/api"
import type { Level } from "@/lib/auth"

export interface Firm {
  name: string
  aliases: string[]
  tier: 1 | 2 | 3
}

export interface Programme {
  label: string
  abbreviation: string // "" if none is in use
  aliases: string[]
  level: Level // #120
  universities: string[] // #120: short names, e.g. ["ETH", "UZH"]
}

const SUFFIXES = new Set(["ag", "gmbh", "sa", "llp", "llc", "inc", "ltd", "plc", "co", "company", "and", "und"])

/** Same comparison key as domain/firms.py firm_key: "McKinsey & Company" equals "mckinsey". */
export function firmKey(name: string) {
  const text = name.normalize("NFKD").replace(/\p{Diacritic}/gu, "").toLowerCase().replaceAll("&", " and ")
  const words = text.match(/[a-z0-9]+/g) ?? []
  while (words.length > 1 && SUFFIXES.has(words[words.length - 1])) words.pop()
  return words.join("")
}

export function useFirms() {
  return useQuery({ queryKey: ["firms"], queryFn: () => api<Firm[]>("/firms"), staleTime: Infinity })
}

export function useProgrammes() {
  return useQuery({ queryKey: ["programmes"], queryFn: () => api<Programme[]>("/programmes"), staleTime: Infinity })
}

/** Programmes as suggestions, with the universities that offer them on the right (#120). */
export function programmeOptions(programmes: Programme[] = []): Option[] {
  return programmes.map((p) => ({
    value: p.label,
    label: p.label,
    keywords: [p.abbreviation, ...p.aliases].filter(Boolean),
    hint: p.universities.join(", "),
  }))
}

export function firmOptions(firms: Firm[] = [], withTier = false): Option[] {
  return firms.map((f) => ({
    value: f.name,
    label: f.name,
    keywords: f.aliases,
    hint: withTier ? `Tier ${f.tier}` : undefined,
  }))
}

/** FR-3b preview; the server computes the same with domain.firms.count_tiers. */
export function countTiers(names: string[], firms: Firm[] = []) {
  const tierByKey = new Map<string, number>()
  for (const f of firms) for (const n of [f.name, ...f.aliases]) tierByKey.set(firmKey(n), f.tier)
  const counts = { 1: 0, 2: 0, 3: 0 } as Record<1 | 2 | 3, number>
  const seen = new Set<string>()
  for (const name of names) {
    const key = firmKey(name)
    if (!key || seen.has(key)) continue
    seen.add(key)
    counts[(tierByKey.get(key) ?? 3) as 1 | 2 | 3] += 1
  }
  return counts
}

/** "Tier 1 (1), Tier 3 (2)": only tiers with at least one internship. */
export function formatTiers(counts: Record<1 | 2 | 3, number>) {
  return ([1, 2, 3] as const)
    .filter((t) => counts[t] > 0)
    .map((t) => `Tier ${t} (${counts[t]})`)
    .join(", ")
}
