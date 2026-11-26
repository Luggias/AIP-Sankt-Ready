/** Lower case without accents, so "bar" finds "Bär" and "mckinsey" finds "McKinsey". */
export function fold(text: string) {
  return text.normalize("NFKD").replace(/\p{Diacritic}/gu, "").toLowerCase().trim()
}
