# ADR-0003: Verlaufsdaten werden nie hart gelöscht

- **Status:** beschlossen
- **Datum:** 2026-11-22
- **Verantwortlich:** CS 1 (Thierry)
- **Betrifft:** NFR-4, FR-4, FR-10, FR-26–FR-30

## Kontext

Bewertungen dürfen weder geändert noch gelöscht werden (NFR-4). Blacklist-Punkte entscheiden über
eine Sperre (FR-28). Im ersten Schema standen die Fremdschlüssel auf `ON DELETE CASCADE`: Ein hart
gelöschter Account oder Slot hätte Buchungen, Bewertungen und Punkte mitgelöscht, auch die der
anderen Person. Gefunden in der Review von PR #2 (Befund R2).

## Entscheid

- Fremdschlüssel von `slots`, `bookings`, `ratings` und `points` auf `users`, `slots` und `bookings`
  stehen auf **`ON DELETE RESTRICT`**. Die Datenbank verweigert das Löschen, solange Verlauf daran hängt.
- Slots werden weich gelöscht (`deleted_at`, FR-4), Buchungen storniert (`status = cancelled`).
- `CASCADE` bleibt nur bei Daten ohne Verlaufswert: Login-Sessions, Reset-Tokens, Profil,
  Setup und Zustimmungen einer Buchung.

## Betrachtete Alternativen

| Option | Vorteile | Nachteile |
|---|---|---|
| `CASCADE` (bisher) | Löschen ist einfach | Verlauf und Punkte gehen verloren; Sperre lässt sich umgehen |
| `SET NULL` | Account löschbar, Bewertungen bleiben | Spalten müssten nullable werden; Punkte ohne Person sind wertlos, die Sperre wäre trotzdem umgangen |
| **`RESTRICT`** + Soft Delete | Verlauf bleibt sicher, die DB erzwingt die Regel | Ein Account mit Verlauf lässt sich nicht einfach löschen |

## Folgen

- Es gibt in den Requirements keine Funktion «Account löschen». Kommt sie (z. B. wegen Datenschutz),
  wird der Account **anonymisiert** (E-Mail, Name, Passwort ersetzen) statt gelöscht. Das braucht
  dann einen eigenen ADR.
- Testdaten löscht man in der richtigen Reihenfolge oder setzt die ganze Datenbank zurück.
