import { Check } from "lucide-react"
import type * as React from "react"
import { Checkbox as CheckboxPrimitive } from "radix-ui"
import { cn } from "cn"

/*
 * #51: the one checkbox of the app, in our colours and with the focus ring of the buttons. Native
 * checkboxes look different in every browser; tests/test_frontend_checkboxes.py makes sure none
 * comes back. Radix renders a button with role="checkbox": it works inside a <label>, with Space,
 * and with screen readers like a native one.
 */
function Checkbox({
  className,
  onCheckedChange,
  ...props
}: Omit<React.ComponentProps<typeof CheckboxPrimitive.Root>, "onCheckedChange"> & {
  onCheckedChange?: (checked: boolean) => void
}) {
  return (
    <CheckboxPrimitive.Root
      data-slot="checkbox"
      onCheckedChange={(checked) => onCheckedChange?.(checked === true)}
      className={cn(
        "peer inline-flex size-4 shrink-0 items-center justify-center rounded-[5px] border border-input bg-background shadow-xs transition-colors outline-none",
        "focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50",
        "data-[state=checked]:border-primary data-[state=checked]:bg-primary data-[state=checked]:text-primary-foreground",
        "disabled:cursor-not-allowed disabled:opacity-50 aria-invalid:border-destructive",
        className,
      )}
      {...props}
    >
      <CheckboxPrimitive.Indicator data-slot="checkbox-indicator" className="grid place-content-center">
        <Check className="size-3" strokeWidth={3} aria-hidden />
      </CheckboxPrimitive.Indicator>
    </CheckboxPrimitive.Root>
  )
}

export { Checkbox }
