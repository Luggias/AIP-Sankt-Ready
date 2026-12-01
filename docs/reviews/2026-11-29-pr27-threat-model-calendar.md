# Review PR #27: Threat Model, Kalender-Link, SSRF und RRULE (Nachtrag zu #19)

- **PR:** [Luggias/AIP-Sankt-Ready#27](https://github.com/Luggias/AIP-Sankt-Ready/pull/27), Branch `cs2/threat-model-calendar`, Basis `main`
- **Autor:** Lukas (CS 2)
- **Datum:** 29.11.2026
- **Reviewer:** Lukas vor dem PR mit `/code-review` (Stufe high); Thierry (CS 1) mit Claude Code (Abgleich mit dem Code
  und den Merges), von Thierry ausgewählt.
- **Ablauf:**
  1. Eigenes `/code-review` vor dem PR: 6 Befunde, alle behoben (u. a. eine zu weitgehende Angabe zur Methode im KI-Log).
  2. Review von CS 1: 3 Punkte, zwei davon durch das Timing veraltet.
  3. Umsetzung `5591bf6`, Freigabe.

## Review von CS 1 (29.11.2026)

Geprüft ohne Befund: Asset «Kalender-Links» stimmt mit dem Code (Klartext in Postgres, nie an den Browser, nicht im
Log, eigener Feed-Link nur als Hash), ebenso die SSRF-Zeile. Nur Doku, CI grün.

| # | Schwere | Befund | Lösung |
|---|---|---|---|
| T1 | – | «Rechenzeit beim Lesen eines Kalenders» ist nicht mehr offen: Der Fix kam in #14 (`f69d4a6`) 40 Minuten vor diesem Commit. | Status «behoben in PR #14, sobald gemergt», Text mit der Schätzung vor dem Ausrechnen. `5591bf6` |
| T2 | – | #25 und #26 sind inzwischen gemergt. | Plan nachgeführt. `5591bf6` |
| T3 | klein | «Lesezugriff auf alle Termine» gilt nur für Google; Outlook «Can view when I'm busy» zeigt nur belegt/frei. | Asset je nach Anbieter beschrieben. `5591bf6` |

## Ergebnis

Freigegeben von Thierry (CS 1) am 29.11.2026, gemergt am selben Tag.
