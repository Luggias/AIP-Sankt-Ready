import type { ComponentProps, ReactNode } from "react"
import { useId } from "react"

import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { cn } from "@/lib/utils"

/** A labelled input with an optional hint and error, wired up for screen readers. */
export function Field({
  label,
  hint,
  error,
  className,
  ...props
}: ComponentProps<typeof Input> & { label: string; hint?: ReactNode; error?: string }) {
  const id = useId()
  const describedBy = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(" ")
  return (
    <div className={cn("grid gap-2", className)}>
      <Label htmlFor={id}>{label}</Label>
      <Input
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy || undefined}
        {...props}
      />
      {hint && (
        <p id={`${id}-hint`} className="text-sm text-muted-foreground">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}-error`} className="text-sm text-destructive">
          {error}
        </p>
      )}
    </div>
  )
}

/** Error from the server, announced to screen readers. */
export function FormError({ children }: { children?: ReactNode }) {
  if (!children) return null
  return (
    <p role="alert" className="rounded-xl bg-destructive/8 px-4 py-3 text-sm text-destructive">
      {children}
    </p>
  )
}

/**
 * Pill-shaped choices (multi or single select). Native checkboxes/radios underneath, so
 * keyboard and screen readers work without extra code. `keepOne`: the last chosen one of a
 * multi select cannot be taken away (#49, the languages of a slot).
 */
export function Choices<T extends string>({
  legend,
  hint,
  options,
  value,
  onChange,
  multiple = true,
  keepOne = false,
  error,
}: {
  legend: string
  hint?: string
  options: { value: T; label: string }[]
  value: T[]
  onChange: (value: T[]) => void
  multiple?: boolean
  keepOne?: boolean
  error?: string
}) {
  const name = useId()
  return (
    <fieldset className="grid gap-3">
      <legend className="text-sm font-medium">{legend}</legend>
      {hint && <p className="-mt-1 text-sm text-muted-foreground">{hint}</p>}
      <div className="flex flex-wrap gap-2">
        {options.map((option) => {
          const checked = value.includes(option.value)
          const kept = keepOne && multiple && checked && value.length === 1
          return (
            <label
              key={option.value}
              className={cn(
                "rounded-full border px-4 py-2 text-sm transition-colors select-none has-focus-visible:ring-3 has-focus-visible:ring-ring/50",
                kept ? "cursor-default" : "cursor-pointer",
                checked
                  ? "border-primary bg-primary text-primary-foreground"
                  : "bg-background hover:bg-muted",
              )}
            >
              <input
                type={multiple ? "checkbox" : "radio"}
                name={name}
                className="sr-only"
                checked={checked}
                disabled={kept}
                onChange={() => {
                  if (!multiple) onChange([option.value])
                  else onChange(checked ? value.filter((v) => v !== option.value) : [...value, option.value])
                }}
              />
              {option.label}
            </label>
          )
        })}
      </div>
      {error && <p className="text-sm text-destructive">{error}</p>}
    </fieldset>
  )
}
