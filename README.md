# Sankt Ready

Mock-Interviews unter Studierenden von HSG, ETH, UZH und weiteren Schweizer Universitäten: Partner finden, Termin buchen, gegenseitig Feedback geben.
Gruppenprojekt im Kurs «AI for Programming», Universität St. Gallen, HS 2026.

**Live:** https://sanktready.ch (Azure, Region Poland Central; Betrieb: `docs/runbook.md`)

| Teil | Technik | Ordner |
|---|---|---|
| Fachlogik (BWL 1–3) | reines Python, nur Standardbibliothek | `domain/` |
| Backend | FastAPI, SQLAlchemy 2, Alembic, Postgres | `app/`, `migrations/` |
| Frontend | Vite, React, TypeScript, Tailwind v4, shadcn/ui | `frontend/` |
| Tests | pytest; Seiten im Frontend mit Vitest | `tests/`, `frontend/src/**/*.test.tsx` |
| Deployment | Docker-Image, Azure Container Apps, GitHub Actions | `Dockerfile`, `infra/`, `.github/workflows/` |
| Doku | Anforderungen (`docs/requirements.md`), Plan, Architekturentscheide (ADR), Runbook, Reviews, KI-Logs, Debt Ledger | `docs/` |
| Arbeit mit dem Agent | Hausregeln, wichtige Prompts | `AGENTS.md`, `PROMPTS.md` |

## Schnellstart

### Variante 1: GitHub Codespaces oder Devcontainer (empfohlen für BWL)

Im Repo auf GitHub **Code → Codespaces → Create codespace** klicken. Python, Node, Postgres und
Mailpit werden automatisch eingerichtet. Danach im Terminal:

```bash
uv run pytest
```

### Variante 2: lokal

Voraussetzungen: [uv](https://docs.astral.sh/uv/), Node 24, Docker. Python 3.13 (aus `.python-version`)
holt uv bei Bedarf selbst; Produktion läuft auf derselben Version.

```bash
cp .env.example .env
docker compose up -d --wait   # Postgres auf Port 5433, Mailpit auf http://localhost:8025; wartet, bis beide bereit sind
uv sync --locked              # Python-Abhängigkeiten, genau wie in uv.lock
uv run alembic upgrade head   # Datenbanktabellen anlegen
uv run uvicorn app.main:app --reload            # API auf http://localhost:8000/api/docs
npm --prefix frontend ci                        # genau die Versionen aus package-lock.json, wie die CI
npm --prefix frontend run dev                   # Frontend auf http://localhost:5173
```

- `.env` ist Pflicht: Ohne `SECRET_KEY` und `TICK_SECRET` startet die App nicht (absichtlich, damit
  auf Azure kein Secret unbemerkt fehlt). Die Werte aus `.env.example` reichen lokal.
- Erstes Konto: unter http://localhost:5173 mit einer beliebigen Adresse einer Universität der
  Liste (`domain/universities.py`), z. B. `@student.unisg.ch`, registrieren. Der Bestätigungslink kommt in Mailpit an, lokal geht keine Mail nach draussen.
- Die Warnung von npm zu den Install-Skripten von `fsevents` kann man ignorieren: Build und Dev-Server
  laufen ohne sie.
- Aufräumen: `docker compose down` stoppt Postgres und Mailpit, die Daten bleiben. `docker compose down -v`
  löscht auch die Datenbank.
- Der Videocall in der App (ADR-0006) ist lokal aus. Zum Testen `ZOOM_SDK_KEY` und `ZOOM_SDK_SECRET`
  eines Zoom-Video-SDK-Kontos in die `.env` eintragen (Runbook, Abschnitt «Videocall»). Achtung: Dasselbe
  Konto wie live, also im Zoom-Konto nur Deutschland und Niederlande aktiviert lassen.
- Alle Mails (Bestätigung, Passwort-Reset) landen lokal in Mailpit: http://localhost:8025.
  Mit `MAIL_BACKEND=console` stehen sie stattdessen im Log der API.

### Als Container (wie in Produktion)

```bash
docker build -t sankt-ready .
docker run --env-file .env -e DATABASE_URL=postgresql+psycopg://sanktready:sanktready@host.docker.internal:5433/sanktready -p 8001:8000 sankt-ready
```

Der Container führt beim Start die Migrationen aus und liefert API und Frontend auf http://localhost:8001 aus.

## Deployment und Betrieb

- Nach jedem Merge auf `main` mit grüner CI baut `.github/workflows/deploy.yml` das Image, legt es in
  GHCR ab und rollt es auf Azure aus (Login per OIDC, keine gespeicherten Passwörter).
- Die Azure-Ressourcen sind mit `infra/azure-setup.sh` angelegt, persönliche Zugangsdaten mit
  `infra/set-secrets.sh`.
- Alles Weitere (Kosten, Logs, Rollback, Datenbank, Domain): `docs/runbook.md`.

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
- **Regressionstests vor jedem Commit:** einmal pro Klon `git config core.hooksPath .githooks`.
  Danach laufen ruff und alle Tests bei jedem `git commit` und jedem `git merge`, und zwar auf genau dem gestagten Stand
  (eine temporäre Kopie; ungestagte Änderungen zählen nicht). Bei Dateien unter `frontend/` kommen
  oxlint, der TypeScript-Check und die Seitentests (Vitest) dazu. Schlägt etwas fehl, wird nicht
  committet. Fehlt `uv` (oder bei Frontend-Dateien `node` oder `frontend/node_modules`), bricht der Hook ebenfalls ab, statt still zu
  überspringen; im Notfall einmal `git commit --no-verify` (die CI prüft trotzdem alles). Bei einem Merge
  zählen nur die eigenen Frontend-Dateien, nicht die von `main`: Wer nur im Backend arbeitet, braucht für
  einen Merge von `main` kein `npm ci`.
  Testplan und Coverage-Regeln: `docs/test-plan.md`.

## Tests gegen Postgres

`uv run pytest` überspringt ohne `TEST_DATABASE_URL` die 50 Tests, die Postgres brauchen: NFR-3
(Doppelbuchung), Migrationen und Schema. Die CI lässt sie immer laufen. Lokal laufen sie in einer eigenen,
migrierten Datenbank (auf einer leeren schlagen sie fehl, und die Entwicklungsdaten bleiben so unberührt):

```bash
docker compose exec db createdb -U sanktready sanktready_test
DATABASE_URL=postgresql+psycopg://sanktready:sanktready@localhost:5433/sanktready_test uv run alembic upgrade head
TEST_DATABASE_URL=postgresql+psycopg://sanktready:sanktready@localhost:5433/sanktready_test uv run pytest
```

## Nützliche Befehle

```bash
uv run ruff check . && uv run ruff format .     # Python linten und formatieren
uv run alembic revision --autogenerate -m "…"   # Migration nach Modelländerung
npm --prefix frontend run lint                  # Frontend linten
npm --prefix frontend test                      # Seitentests im Frontend (Vitest)
npx --prefix frontend shadcn@latest add dialog  # shadcn-Komponente hinzufügen (in frontend/)
```
