# Review PR #11: Buchungsregeln (BWL 2)

- **Datum:** 2026-11-25
- **Review:** CS 1 (Thierry), automatische Review mit `/code-review` (Stufe medium)
- **Stand:** PR #11 wurde am 24.11.2026 vor Session 2 freigegeben. Nach dem Merge von #8 ist er nicht mehr mergebar
  (Probe-Merge 25.11.2026: Konflikt in `domain/booking_rules.py`).
- **Nachtrag 29.11.2026:** Protokoll der ersten Runde. CS 1 hat #11 am 28.11.2026 erneut freigegeben (CS 2 am 26.11.2026); gemergt am 29.11.2026. Weitere Runden stehen als Kommentare auf dem PR.

## Inhalt

`can_book` (FR-7, FR-29), `cancellation_points` (FR-10) und `setup_status` (FR-12) in `domain/booking_rules.py`,
15 Tests in `tests/domain/test_booking_rules.py`. Sobald gemergt, ersetzen die Funktionen die Ersatzlogik in
`app/services/rules.py`.

## Befunde der automatischen Review

| # | Schwere | Befund | Lösung |
|---|---|---|---|
| B1 | wichtig | `setup_status` beachtet `booked_at` nicht: Eine Buchung weniger als 24 h vor Beginn bekäme sofort CANCEL, entgegen Session 2. Der Tick-Job storniert sie zwar nicht (keine Erinnerung), die Regel im Modul widerspricht aber dem Entscheid. | BWL 2: `PENDING`, wenn `booked_at > start - SETUP_CANCEL`, mit Test. |
| B2 | wichtig | Die Tests bauen `Slot` ohne `format` und `Booking` ohne `booked_at`; nach #8 brechen alle mit `TypeError` ab. Dazu der Konflikt im Docstring. | BWL 2: `main` mergen, Docstring von `main` übernehmen, die zwei Felder ergänzen. |
| B3 | klein | Stornieren nach dem Beginn gibt 1 Punkt, ein No-show 2. Wer eine Session verpasst, könnte nachträglich stornieren. | Entscheid CS 1: Die API verbietet das Stornieren nach dem Beginn (beim Bau der Stornofunktion). BWL 2 ändert nichts. |
| B4 | klein | Die Fristen stehen doppelt: `SETUP_REMIND`/`SETUP_CANCEL` hier, `REMIND_BEFORE`/`CANCEL_BEFORE` in `app/services/rules.py`. | CS 1 nach dem Merge: `rules.py` nimmt die Konstanten aus `domain.booking_rules`. Erst in #45 erledigt (Review von CS 2 zu #45), mit Test. |

## Eigene Prüfung (CS 1)

Die fünf Stellen gelesen: `setup_status`, `cancellation_points`, `can_book`, die Konstanten und `docs/test-plan.md`.
Passt bis auf B1 und B2. Bestätigt: Wer genau 24 h vor Beginn storniert, bekommt 0 Punkte (FR-10 sagt «weniger als 24 h»).

Alles als ein Kommentar auf PR #11 an BWL 2 (25.11.2026), mit den beiden Entscheiden zu FR-10 ergänzt. Nach den Anpassungen prüft CS 1 den PR noch einmal und gibt ihn neu frei.
