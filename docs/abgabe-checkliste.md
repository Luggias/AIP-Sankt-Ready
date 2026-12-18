# Abgabe des Codes: Stand der zwei Checklisten

Stand: 14.12.2026, `main` auf `0f53383`; nachgeführt am 17.12.2026 (`main` nach #108) und 18.12.2026 (#118, #116). Zusammengestellt von Claude Code (Opus 5.5) für CS 1. Massstab sind
zwei Folien des Kurses: Lecture 07, Folie 44 («Test your project on multiple machines») und Lecture 08,
Folie 52 («Your Agentic Engineering Record»).

Legende: ✅ vorhanden · ⚠️ teilweise · ❌ fehlt

## Lecture 07, Folie 44: «Test your project on multiple machines»

| Punkt | Stand | Was es gibt | Was fehlt |
|---|---|---|---|
| **Pin:** Lock-Dateien | ✅ | `uv.lock` (CI mit `uv sync --locked`, Pre-commit-Hook mit `uv run --locked`) und `frontend/package-lock.json` (CI und Devcontainer mit `npm ci`) | Das README sagte `npm install`, jetzt `npm ci`. Die Python-Version steht seit 18.12. in `.python-version` (3.13, D-11). Nicht gepinnt: die Basis-Images nur per Tag (`python:3.13-slim`, `node:24-slim`, `postgres:16-alpine`), Mailpit sogar als `latest`; die GitHub Actions per Major-Tag (`@v4`). |
| **Pin:** Modell mit Name und Grösse | ✅ | **In der App:** Claude Sonnet 4.6 über Amazon Bedrock, Profil `eu.anthropic.claude-sonnet-4-6` in `eu-north-1`. Steht als Default in `app/config.py`, in `.env.example`, im Runbook («Konfiguration der Container App») und in ADR-0005 (Wahl, Preise). Höchstens 25 000 Tokens hinein, 1 500 heraus (`app/services/cv.py`). **Beim Bauen:** Claude Code mit Claude Opus 5.5 (Kopf von `docs/ai-log/thierry.md`, `AGENTS.md`, `PROMPTS.md`). | Die **Grösse** (Zahl der Parameter) veröffentlicht Anthropic nicht; das steht seit 18.12. in ADR-0005. Die Version von Claude Code ist nicht festgehalten. |
| **Pin:** Runbook | ✅ | Lokal, Codespaces und Container im `README.md`, Betrieb auf Azure in `docs/runbook.md`. | 8 Zeilen fehlten, sie stehen jetzt im README (Clean-Clone-Test unten). |
| **Tests bei jedem Push:** Workflow-File | ✅ | `.github/workflows/ci.yml` läuft bei jedem PR und jedem Push auf `main`. Job `backend`: ruff, `alembic upgrade head` und `alembic check`, pytest gegen Postgres mit Branch-Coverage ab 85 %. Job `frontend`: `npm ci`, Lint, die Seitentests (`npm test`, Vitest, seit #118), Build. Job `secrets`: gitleaks. Dazu lokal der Pre-commit-Hook mit ruff und allen Tests. | Ein Push auf einen Branch ohne PR startet keine CI, nur den lokalen Hook. Für unseren Ablauf mit PRs reicht das. |
| **Tests bei jedem Push:** Branch-Regel auf `main` | ✅ | Das Ruleset «main» ist aktiv seit 17.11.2026: PR mit 1 Approval, kein Force-Push, kein Löschen, nur Merge-Commits (`gh api repos/Luggias/AIP-Sankt-Ready/rules/branches/main`, 14.12.). Seit 18.12. sind `backend`, `frontend` und `secrets` Pflicht, und der Branch muss den aktuellen Stand von `main` enthalten. | Bis 18.12. war die Liste der Pflicht-Checks leer (Debt Ledger D-12); CS 2 hat sie eingetragen. |
| **Clean-Clone-Tausch** | ⚠️ | Am 14.12. vom Agent nachgestellt: frischer Klon von GitHub, leere Caches, nur das README (Protokoll unten). Nach den Ergänzungen im README läuft alles. Am 18.12. dasselbe mit dem ZIP für die Abgabe, ohne Git: Installation, Tests und Build laufen (vom Agent; gestartet hat er die App daraus nicht). | Der echte Tausch fehlt: Eine Person aus der Klasse klont das Repo auf ihrem Rechner und installiert es nur mit dem README. Vorschlag: mit einer anderen Gruppe tauschen und das Ergebnis hier eintragen. |
| **Debt Ledger** | ✅ | `docs/debt-ledger.md` mit 12 Zeilen (6 offen, 5 akzeptiert, 1 teilweise; D-3, D-11, D-12 und D-15 abgetragen); D-1 bis D-9 mit denselben Nummern wie im Report, D-9 und D-10 sind Comprehension Debt. | Nichts. CS 1 und CS 2 haben ihn vor der Abgabe geprüft. |

## Lecture 08, Folie 52: «Your Agentic Engineering Record» (mit KI erzeugen, dann selbst prüfen)

| Punkt | Stand | Was es gibt | Was fehlt |
|---|---|---|---|
| **`AGENTS.md`** | ✅ | 41 Regeln, jede mit Herkunft (Log und Datum, Review oder Präsentation): 39, die wir dem Agent wiederholen mussten, eine aus unserem Aufbau (Regel 40, nach drei Versuchen fragen) und ein Entscheid vom 18.12. (Regel 41, Trailer `Co-Authored-By` in jedem Commit mit Agent). Dazu 5 Regeln, die einmal kamen, aber wichtig sind. `CLAUDE.md` enthält nur `@AGENTS.md`, damit Claude Code die Regeln lädt. | CS 1 und CS 2 haben die Datei vor der Abgabe geprüft. Die zwei offenen Entscheide sind gefallen (18.12.): Trailer immer, `CLAUDE.md` mit `@AGENTS.md`. |
| **`PROMPTS.md`** | ✅ | 8 Muster, die sich bewährt haben; 18 Prompts mit Ergebnis und Korrektur; wo der Agent danebenlag; der Prompt des CV-Uploads im Produkt. Verweist auf die rund 200 Einträge in `docs/ai-log/`. | CS 1 und CS 2 haben die Datei vor der Abgabe geprüft. Ob die BWL-Rollen ihre eigenen Zeilen kontrolliert haben, ist nicht festgehalten. |
| **Tests aus den Anforderungen bei jedem Push** | ✅ | Die Anforderungen im Wortlaut der gebauten App: `docs/requirements.md` (45 FR, 8 NFR). `docs/test-plan.md`, Abschnitt «Abdeckung nach FR/NFR» (43 Zeilen). 40 von 58 Testdateien nennen FR- oder NFR-Nummern. 1593 Tests und 7 Seitentests im Frontend (18.12., nach #118) laufen bei jedem PR und Push auf `main`. NFR-7 und NFR-8 sind am 17.12. auf Azure gemessen und bestanden (`docs/reviews/nfr7-nfr8-systemtest.md`). | Seit 18.12. hält eine rote CI den Merge auf (D-12). |
| **Klassen- und Sequenzdiagramm regeneriert und mit dem Design verglichen** | ✅ | `docs/architecture.md` (seit #112, 18.12.2026) mit Komponenten-, Klassen-, Activity- und Use-Case-Diagramm, aus dem Code abgeleitet, und der Liste der Abweichungen zum Entwurf in `docs/plan-cs1.md` (Abschnitt 3.4). Das Sequenzdiagramm `docs/cv-upload-sequence.md` ist von Hand gezeichnet. | Nichts. Das Sequenzdiagramm war seit 1.12. veraltet (D-15); CS 2 hat es mit #115 nachgeführt (18.12.2026). |

## Clean-Clone-Test vom 14.12.2026

**Aufbau:** Frischer Klon von GitHub (`main`, `0f53383`) im Scratch-Verzeichnis, mit eigenen, leeren Caches für
uv und npm: Alle Pakete kamen neu aus dem Netz. Mac mit Docker 28.5.1, uv 0.8.17, Node 24.22.3. Anders als
ein fremder Rechner: gleiche Maschine, Docker und uv waren schon installiert.

| # | Schritt nach README | Ergebnis |
|---|---|---|
| 1 | `cp .env.example .env` | ✅ |
| 2 | `docker compose up -d` | ✅ nach 40 s, mit dem Download der Images |
| 3 | `uv sync` | ✅ 7 s. uv nahm Python 3.12.11 vom System; Produktion läuft auf 3.13, die CI auf 3.14.4 |
| 4 | `uv run alembic upgrade head` | ✅ alle Migrationen |
| 5 | `uv run uvicorn app.main:app` | ✅ `/api/health`, `/api/health/db` und `/api/docs` antworten mit 200 |
| 6 | `npm --prefix frontend install` | ✅ 46 s. Warnung zu den Install-Skripten von `fsevents`; `package-lock.json` blieb unverändert |
| 7 | `npm --prefix frontend run dev` | ✅ Seite 200, `/api/health` über den Proxy von Vite 200 |
| 8 | `uv run pytest` | ✅ 1531 passed, 49 skipped (2:03). Übersprungen wurden alle Postgres-Tests, weil `TEST_DATABASE_URL` fehlt |
| 9 | Postgres-Tests auf einer neuen, leeren Datenbank | ❌ 18 failed, 31 errors: `relation "users" does not exist`. Die Tests brauchen das migrierte Schema, wie in der CI |
| 10 | Dieselbe Datenbank erst migriert, dann alle Tests | ✅ 1580 passed, 0 skipped (2:20) |
| 11 | `npm --prefix frontend run build` und `run lint` | ✅ zwei Warnungen `only-export-components`, wie in der CI |
| 12 | Registrieren, Mail in Mailpit, bestätigen, einloggen, `/api/me` | ✅ |
| 13 | Container wie in Produktion: `docker build`, `docker run` (README) | ✅ `/api/health/db` und SPA antworten mit 200; die Migrationen laufen beim Start |
| 14 | Neu im README: `npm --prefix frontend ci`, `docker compose up -d --wait` | ✅ Build und Dev-Server laufen; `--wait` wartet, bis Postgres und Mailpit «healthy» sind |

**Nicht getestet:** Variante 1 (Codespaces, Devcontainer), Windows und Linux, der Videocall (braucht
Zoom-Schlüssel), der CV-Upload (braucht einen Bedrock-Token). Danach alles abgeräumt: Server gestoppt,
`docker compose down -v`, Image gelöscht.

### Zeilen, die im Runbook fehlten (jetzt im README)

1. **Python-Version:** Das README nannte keine. Ergänzt: «Python ab 3.12 holt uv selbst; Produktion läuft
   auf 3.13». Den Pin `.python-version` mit `3.13` gibt es seit 18.12. (D-11).
2. **`docker compose up -d --wait`** statt `up -d`: Ohne `--wait` kehrt der Befehl zurück, bevor Postgres
   bereit ist. Hier nicht passiert, weil der Download der Images 40 s dauerte. Liegen die Images schon im
   Cache, kann `alembic upgrade head` vor Postgres starten.
3. **`uv sync --locked`** statt `uv sync`, wie in der CI und im Hook.
4. **`npm --prefix frontend ci`** statt `install`: genau die Lock-Datei, wie in der CI und im Devcontainer.
5. **Erstes Konto:** wie man lokal ein Konto anlegt (beliebige Adresse auf `@student.unisg.ch`, Link in
   Mailpit).
6. **Warnung von npm zu `fsevents`:** kann man ignorieren.
7. **Aufräumen:** `docker compose down`, mit `-v` samt Datenbank.
8. **Tests gegen Postgres:** neuer Abschnitt mit eigener, migrierter Testdatenbank. Ohne ihn fehlen lokal 49
   Tests (NFR-3, Migrationen, Schema). Die Zeile in `docs/test-plan.md` ist angeglichen.

## Bis zur Abgabe, nach Wichtigkeit (Stand 18.12.2026)

1. ~~`AGENTS.md`, `PROMPTS.md` und `docs/debt-ledger.md` lesen und freigeben (CS 1 und CS 2). Die Folie verlangt «selbst prüfen».~~
   Erledigt (18.12.2026).
2. ~~Pflicht-Checks `backend`, `frontend` und `secrets` im Ruleset «main» eintragen (Lukas als Admin, D-12).~~
   Erledigt (18.12.2026).
3. Clean-Clone-Tausch mit einer Person aus der Klasse, nur mit dem README; das Ergebnis hier eintragen.
4. ~~Sequenzdiagramm des CV-Uploads nachführen (CS 2, D-15).~~ Erledigt mit #115 (18.12.2026).
5. ~~Entscheiden: Trailer `Co-Authored-By`, `CLAUDE.md` mit `@AGENTS.md`, `.python-version` mit `3.13` (D-11).~~
   Entschieden am 18.12.: Trailer immer (Regel 41), `CLAUDE.md` und `.python-version` sind im Repo.
6. ~~Die Grösse des Modells in ADR-0005 nennen.~~ Erledigt (18.12.2026): nicht veröffentlicht.
7. Wenn gewünscht: ein Tag für den abgegebenen Stand (z. B. `v1.0`). Bisher gibt es keine Tags und keinen
   CHANGELOG.
