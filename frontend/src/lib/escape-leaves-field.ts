/*
 * Escape leaves a text field (input or textarea), so the keyboard is back on the page (design
 * decision of Lukas, 10.12.2026: "ESC does nothing in our text fields"). A field that uses Escape
 * itself (an open list of the combobox, the time field, an empty comment of the rating sheet) calls
 * preventDefault and keeps it; in a dialog or popover Escape closes that, as Radix does.
 */

const NOT_TEXT = new Set(["button", "checkbox", "color", "file", "hidden", "image", "radio", "range", "reset", "submit"])

function isTextField(target: EventTarget | null): target is HTMLInputElement | HTMLTextAreaElement {
  if (target instanceof HTMLTextAreaElement) return true
  return target instanceof HTMLInputElement && !NOT_TEXT.has(target.type)
}

/** Listens on the document, after React's handlers on the root, so their preventDefault counts. */
export function escapeLeavesTextFields(): void {
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || event.defaultPrevented || event.isComposing) return
    const target = event.target
    if (!isTextField(target) || target.closest('[role="dialog"], [role="alertdialog"]')) return
    target.blur()
  })
}
