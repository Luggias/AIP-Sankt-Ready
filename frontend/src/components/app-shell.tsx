import type { ReactNode } from "react"

import { SiteHeader } from "@/components/site-header"
import { label, type Person } from "@/lib/slots"

/** Frame of the pages for logged-in students. */
export function AppShell({ title, intro, children }: { title: string; intro?: ReactNode; children: ReactNode }) {
  return (
    <div className="min-h-svh">
      <SiteHeader />
      <main className="mx-auto max-w-[1200px] px-4 pt-10 pb-24 sm:px-6 sm:pt-14">
        <h1 className="max-w-3xl text-title font-normal text-balance">{title}</h1>
        {intro && <p className="mt-4 max-w-2xl leading-relaxed text-muted-foreground">{intro}</p>}
        <div className="mt-10">{children}</div>
      </main>
    </div>
  )
}

export function EmptyState({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="self-start rounded-[1.5rem] border border-dashed px-6 py-10">
      <p className="font-medium">{title}</p>
      <p className="mt-2 max-w-md text-sm leading-relaxed text-muted-foreground">{children}</p>
    </div>
  )
}

/** "Booked by Ben Beispiel · MA Banking and Finance" style line, without the middle dot. */
export function PersonLine({ prefix, person }: { prefix?: string; person: Person }) {
  return (
    <p className="mt-1 text-sm text-muted-foreground">
      {prefix && `${prefix} `}
      <span className="font-medium text-foreground">{person.name}</span>
      {person.programme && <span>, {person.programme}</span>}
    </p>
  )
}

/** Tracks, formats and languages as quiet chips. */
export function PersonTags({ person }: { person: Person }) {
  const names = new Intl.DisplayNames(["en"], { type: "language" })
  const tags = [
    ...person.tracks.map(label),
    ...person.formats.map(label),
    ...person.languages.map((l) => names.of(l) ?? l),
  ]
  return (
    <ul className="mt-2 flex flex-wrap gap-1.5" aria-label={`${person.name}: tracks, formats and languages`}>
      {tags.map((tag) => (
        <li key={tag} className="rounded-full bg-muted px-2.5 py-0.5 text-xs text-muted-foreground">
          {tag}
        </li>
      ))}
    </ul>
  )
}
