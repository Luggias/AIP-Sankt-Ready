# Sankt Ready

Mock-Interviews unter HSG-Studierenden: Partner finden, Termin buchen, gegenseitig Feedback geben.
Gruppenprojekt im Kurs «AI for Programming», Universität St. Gallen, HS 2026.

| Teil | Technik | Ordner |
|---|---|---|
| Fachlogik (BWL 1–3) | reines Python, nur Standardbibliothek | `domain/` |
| Backend | FastAPI, SQLAlchemy 2, Alembic, Postgres | `app/`, `migrations/` |
| Frontend | Vite, React, TypeScript, Tailwind v4, shadcn/ui | `frontend/` |
| Tests | pytest | `tests/` |
| Doku | Plan, Architekturentscheide (ADR), KI-Logs | `docs/` |

## Schnellstart

### Variante 1: GitHub Codespaces oder Devcontainer (empfohlen für BWL)

Im Repo auf GitHub **Code → Codespaces → Create codespace** klicken. Python, Node, Postgres und
Mailpit werden automatisch eingerichtet. Danach im Terminal:

```bash
uv run pytest
```

### Variante 2: lokal

Voraussetzungen: [uv](https://docs.astral.sh/uv/), Node 24, Docker.

```bash
cp .env.example .env
docker compose up -d          # Postgres auf Port 5433, Mailpit auf http://localhost:8025
uv sync                       # Python-Abhängigkeiten
uv run alembic upgrade head   # Datenbanktabellen anlegen
uv run uvicorn app.main:app --reload            # API auf http://localhost:8000/api/docs
npm --prefix frontend install
npm --prefix frontend run dev                   # Frontend auf http://localhost:5173
```

- `.env` ist Pflicht: Ohne `SECRET_KEY` und `TICK_SECRET` startet die App nicht (absichtlich, damit
  auf Azure kein Secret unbemerkt fehlt). Die Werte aus `.env.example` reichen lokal.
- Alle Mails (Bestätigung, Passwort-Reset) landen lokal in Mailpit: http://localhost:8025.
  Mit `MAIL_BACKEND=console` stehen sie stattdessen im Log der API.

## Für die Fachlogik-Module (BWL 1–3)

- Euer Modul liegt in `domain/` (`matching.py`, `booking_rules.py`, `ratings_blacklist.py`).
  Die Signaturen sind beschlossen; ihr füllt nur die Funktionsinhalte.
- Erlaubt sind nur `domain/types.py` und die Standardbibliothek. Ein Test
  (`tests/domain/test_types.py`) prüft das automatisch.
- **Alle Zeiten sind timezone-aware in UTC.** Verwendet in Tests die Helfer:

  ```python
  from domain.testing import utc, zurich

  start = zurich(2026, 12, 10, 14)  # 10.12. 14:00 in St. Gallen = 13:00 UTC
  ```

- Tests zuerst: `tests/domain/test_<modul>.py` schreiben, dann das Modul mit dem Agent bauen.
- Nur eure Tests laufen lassen: `uv run pytest tests/domain/test_booking_rules.py -v`

## Arbeitsweise

- Ein Branch pro Feature, Pull Request, Review vor dem Merge (siehe `docs/plan-cs1.md`).
- Commit-Messages mit FR-Nummer, z. B. `FR-10: late cancellation points`.
- KI-Log pro Person in `docs/ai-log/<name>.md` (Vorlage: `docs/ai-log/_template.md`).
- Keine echten Studierendendaten, Passwörter oder Schlüssel im Repo (NFR-5). Die CI prüft das mit gitleaks.

## Nützliche Befehle

```bash
uv run ruff check . && uv run ruff format .     # Python linten und formatieren
uv run alembic revision --autogenerate -m "…"   # Migration nach Modelländerung
npm --prefix frontend run lint                  # Frontend linten
npx --prefix frontend shadcn@latest add dialog  # shadcn-Komponente hinzufügen (in frontend/)
```
