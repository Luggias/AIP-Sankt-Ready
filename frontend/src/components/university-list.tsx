import { CONTACT_EMAIL, type University } from "@/lib/universities"

/** #120: who can join, and how to ask for another university. Opens by itself when the address
 *  typed belongs to none of them. */
export function UniversityList({ universities, open }: { universities: University[]; open: boolean }) {
  if (!universities.length) return null
  return (
    <details open={open} className="text-sm text-muted-foreground">
      <summary className="cursor-pointer text-foreground">Which universities can join?</summary>
      <ul className="mt-3 grid gap-x-6 gap-y-2 sm:grid-cols-2">
        {universities.map((u) => (
          <li key={u.name}>
            {u.name}
            <span className="block text-xs">{u.domains.map((d) => `@${d}`).join(", ")}</span>
          </li>
        ))}
      </ul>
      <p className="mt-3">
        Your university or address is missing? Write to{" "}
        <a href={`mailto:${CONTACT_EMAIL}`} className="text-foreground underline underline-offset-4">
          {CONTACT_EMAIL}
        </a>{" "}
        from your university address. Alumni addresses do not count.
      </p>
    </details>
  )
}
