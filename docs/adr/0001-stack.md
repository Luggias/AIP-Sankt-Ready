# ADR-0001: Python-Backend mit React-SPA in einem Container

- **Status:** beschlossen
- **Datum:** 2026-11-22
- **Verantwortlich:** CS 1
- **Betrifft:** NFR-1, NFR-3, NFR-5, NFR-7; alle FRs

## Kontext

Die Fachlogik wird von drei BWL-Personen als reine Python-Funktionen gebaut (`domain/`), die ohne
Datenbank und Web-Framework testbar sein müssen. Das Frontend soll mit shadcn/ui gestaltet werden.
Das Team hat zwei CS-Personen, Deployment und Betrieb müssen einfach bleiben.

## Entscheid

- **Backend:** FastAPI, SQLAlchemy 2, Alembic, Postgres. Die Domain-Module werden direkt importiert;
  Repositories übersetzen zwischen ORM-Zeilen und den frozen dataclasses aus `domain/types.py`.
- **Frontend:** Vite, React, TypeScript, Tailwind v4, shadcn/ui als Single-Page-App.
- **Auslieferung:** Ein Docker-Image. FastAPI liefert unter `/api` JSON und sonst das gebaute Frontend aus.
- **Zeit:** Alle Zeitpunkte sind aware UTC (`timestamptz`); erst Frontend und E-Mails rechnen auf Europe/Zurich um.
- **Login:** eigene Sessions mit httpOnly-Cookie statt JWT (Paket B).

## Betrachtete Alternativen

| Option | Vorteile | Nachteile |
|---|---|---|
| Next.js (TypeScript) Full-Stack | ein Sprach-Stack, shadcn nativ | Domain-Module wären nicht Python; BWL-Teil müsste umgeschrieben werden |
| Django mit Templates | Admin und Auth eingebaut | shadcn/ui nicht nutzbar, schwerer mit React-Komponenten (libraries.dev) |
| Getrennte Deployments für API und Frontend | unabhängig skalierbar | CORS, Cookies über Domains hinweg, zwei Deployments |

## Folgen

- Gleiche Origin für API und Frontend: kein CORS, `SameSite=Lax`-Cookies genügen.
- NFR-3 wird in der Datenbank erzwungen (Partial Unique Index auf aktive Buchungen pro Slot).
- Zwei Sprachen im Repo; die BWL-Personen brauchen nur Python (Codespaces).
