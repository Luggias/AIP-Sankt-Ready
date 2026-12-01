# Review PR #30: Sequenzdiagramm CV-Upload (Bericht, Abschnitt 3)

- **PR:** [Luggias/AIP-Sankt-Ready#30](https://github.com/Luggias/AIP-Sankt-Ready/pull/30), Branch `cs2/cv-sequence`, Basis `main`
- **Autor:** Lukas (CS 2)
- **Datum:** 30.11.2026
- **Reviewer:** Lukas vor dem PR mit unabhängigen Instanzen von Claude Code mit `/code-review` (Stufe high) und
  `/security-review`, in zwei Runden; Mermaid mit dem Parser geprüft. Thierry (CS 1) hat jede Aussage gegen `main` geprüft.
- **Ablauf:**
  1. Erste Runde unabhängiger Reviews, Umsetzung `e155ce5`.
  2. Zweite Runde, Umsetzung `3fa17ae`.
  3. Review von CS 1: freigegeben, sobald ein Konflikt gelöst ist.

## Unabhängige Reviews vor dem PR (Lukas)

| # | Befund | Lösung |
|---|---|---|
| R1-1 | Die erste Fassung behauptete, die Rechnung pro Tag sei gedeckelt, obwohl die Zähler nach einem Neustart bei null beginnen. | Restrisiko wie im Threat Model: erst das Spend Limit stoppt. `e155ce5` |
| R1-2 | Speichern an der falschen Route und im falschen Schritt; 429 nach der verbindlichen Zählung fehlte; «Anfrage abbrechen» klang, als stoppe es den Modell-Aufruf; NFR-7 falsch zitiert. | Korrigiert. `e155ce5` |
| R2-1 | Der CV geht nicht «einmal» an Claude, sondern zum Zählen und zum Lesen (plus mögliche Wiederholung); «sicher stoppt» überzeichnete das Spend Limit. | Korrigiert. `3fa17ae` |
| R2-2 | Die Registrierung ist ab «Create account» 24 h offen; das Semester kommt ohne Studienbeginn doch vom Modell; auf der Profilseite fehlte der Schritt «Take over». | Im Code nachgesehen (`auth.py`, `cv.py`) und korrigiert. `3fa17ae` |

## Review von CS 1 (30.11.2026, auf `3fa17ae`)

Route, Status-Codes, Limits, Browser, Registrierung und Profilseite stimmen mit `main`.

| # | Schwere | Befund | Lösung |
|---|---|---|---|
| T1 | – | Konflikt mit `main` in `docs/ai-log/lukas.md`. | Beide Einträge behalten. `737eef7` |
| T2 | klein | Der erste Block `alt kein PDF oder über 5 MB` hat keinen zweiten Zweig; `opt` wäre passender. | Erst in PR #37 umgesetzt (beim Schreiben dieser Protokolle aufgefallen). |

## Ergebnis

Freigegeben von Thierry (CS 1) am 30.11.2026, gemergt am selben Tag nach dem Lösen des Konflikts.

## Was wir daraus gelernt haben

- Ein Diagramm aus dem Code ist eine Behauptung über den Code; jedes Wort wie «einmal» oder «sicher» braucht eine
  Stelle im Code.
