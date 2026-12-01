# Review PR #24: Kalender-Extras (Ideen von CS 2 aus #14)

- **PR:** [Luggias/AIP-Sankt-Ready#24](https://github.com/Luggias/AIP-Sankt-Ready/pull/24), Branch `cs1/calendar-extras`, Basis zuerst `cs1/calendar`, nach dem Merge von #14 `main`
- **Autor:** Thierry (CS 1)
- **Datum:** 29.11.2026
- **Reviewer:** Lukas (CS 2), Review mit Claude Code; `busy.sync` selbst nachgesehen
- **Ablauf:**
  1. Review von CS 2 auf `a612cb6`: freigegeben, mit einem Textvorschlag.
  2. Umsetzung `62bb220`.
  3. Danach nur noch Merges von `cs1/calendar`, um den Stand von #14 nachzuziehen.

Inhalt: drei der Feature-Ideen aus Runde 1 von #14: Erinnerung im Eintrag (`VALARM`, 30 min vorher), Hinweis
beim Buchen, wenn der eigene Kalender belegt ist (`calendar_busy`), und Hinweis in der Übersicht, wenn der
Kalender 24 h nicht gelesen werden konnte (`failing`).

## Befunde (Lukas)

Geprüft und ohne Befund: `VALARM` nur in bestätigten Einträgen, nicht in der Absage, Name über `icalendar`
escaped; `calendar_busy` nutzt dieselbe Regel wie FR-34 und FR-38, einmal pro Suche, verrät nichts über die
andere Person; `failing` braucht keine neue Spalte, weil `source_synced_at` beim letzten Erfolg stehen bleibt;
SMTP mit Name und `Reply-To`, beide Fälle getestet.

| # | Befund | Lösung |
|---|---|---|
| L1 | «Your calendar could not be read since …» klingt im Englischen schief. | «Your calendar has not been read since …». `62bb220` |
| L2 | Hinweis: Ein Kalender, der fehlschlägt, wird wegen des alten `source_synced_at` in jedem Tick wieder gelesen und kostet bei «takes too long to read» jedes Mal die ganze Rechenzeit. | Kein Fix hier nötig; erledigt sich mit dem RRULE-Fix in #14. |

Absprache: Die Mail «Kalender seit 24 h nicht lesbar» baut CS 2 in Paket H auf `failing` auf (umgesetzt in PR #33).

## Ergebnis

Freigegeben von Lukas (CS 2) am 29.11.2026 («kann gemergt werden, nach #14»). Gemergt am 30.11.2026, kurz nach #14.
