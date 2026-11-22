# KI-Log: Thierry (CS 1)

Vorlage: `_template.md`. Werkzeug in allen Einträgen bisher: Claude Code (Desktop-App), Modell Claude Opus 5.5.

---

## 2026-11-21/22: Plan für CS 1 bis Session 2

**Prompt (gekürzt):**
> Aufteilungsentwurf und alle Requirements eingefügt. «Meine Rolle ist CS1 … ich möchte jetzt mit meinen
> Tasks bis zur Session 2 beginnen. Frontend: von duna.com inspirieren, shadcn und Plugin frontend-design;
> für den Assistenten libraries.dev. Schreib erstmal einen Plan, umsetzen dann auf separatem Branch.»

**Was zurückkam:** `docs/plan-cs1.md` mit Stack, Repo-Struktur, Datenmodell, Paketen A–E, Design-Analyse
von duna.com (Schrift, Farben per Browser ausgelesen) und libraries.dev (npm-Pakete, kein shadcn-Registry).

**Was ich korrigiert oder entschieden habe:**
- Hosting: Der Agent sprach von «Render Free»; ich habe eingewendet, dass es jetzt «Render Hobby» heisst.
  Nachrecherche: Hobby ist der Workspace-Plan (0 $), Free der Instanztyp; Datenvolumen seit 2026 nur 5 GB/Monat.
- Entscheid für Azure for Students statt Render; Mail über Brevo statt Azure, um Guthaben zu schonen;
  eigene Domain `sanktready.tsuhner.com`.
- Zeitzonen: Vorschlag «alles aware UTC» übernommen (die Beispiele im Aufteilungsentwurf nutzten naive
  Datetimes, was beim Vergleich mit DB-Zeiten einen `TypeError` geworfen hätte).

**Fehler / Debugging:** Der Agent hatte zuerst geschrieben, CNAME (App) und TXT (Brevo) könnten auf
demselben Namen liegen. Beim Nachprüfen selbst korrigiert: Ein CNAME duldet keine anderen Einträge,
darum A-Eintrag für die App.

**Gelernt:** Gratis-Kontingente ändern sich schnell; Blog-Vergleiche widersprechen sich teilweise.

---

## 2026-11-22: Paket A, Grundgerüst (Branch `cs1/skeleton`)

**Prompt:** «ok, starte mit Paket A»

**Was zurückkam (Commits):**
- `bbf30f8` Domain-Typen, Stubs für BWL 1–3, `domain/testing.py` (`utc()`, `zurich()`)
- `c019065` FastAPI, alle Tabellen, erste Alembic-Migration
- `4c5062a` docker-compose (Postgres, Mailpit), Devcontainer, CI
- `6e6639a` Frontend (Vite, Tailwind v4, shadcn), Design-Tokens, Landing-Page
- Doku: README, ADR-0001 (Stack), ADR-0002 (Hosting), diese Log-Datei

**Fehler / Debugging (vom Agent gefunden und behoben):**
- `ModuleNotFoundError: No module named 'domain'` beim ersten `pytest` → `pythonpath = ["."]` in `pyproject.toml`.
- ruff `B008` (Funktionsaufruf `Depends(get_db)` als Default-Argument) → `DbSession = Annotated[Session, Depends(get_db)]`.
- `shadcn init` blieb bei einer interaktiven Preset-Frage hängen → mit `-p nova` nicht-interaktiv.
- Lokal läuft bereits ein Postgres auf 5432 → Docker-Postgres auf Port 5433.
- Hero-Bild: Die Säntis-Antenne sah wie ein Kirchenkreuz aus, und auf dem Handy lag der Gipfel hinter
  dem Text. Lösung: Turm statt Querbalken; auf dem Handy deckt das Panorama nur die untere Hälfte ab.
- Migration gegen Postgres hin und zurück getestet (`upgrade`, `downgrade`, `upgrade`); `alembic check` meldet keine Abweichung.

**Was ich geprüft oder korrigiert habe:** (Details im Review-Protokoll `docs/reviews/2026-11-22-pr2-skeleton.md`)
- Statt alle 10 787 Zeilen zu lesen, nach Risiko priorisiert: Gelesen habe ich die rund 500 Zeilen,
  auf denen alles andere aufbaut (`domain/types.py`, die Models, den Schema-Test, CI und Konfiguration).
  Die Lock-Dateien und das generierte Gerüst habe ich übersprungen, das Frontend im Browser geprüft.
- Die 10 Befunde der automatischen Review selbst nachvollzogen, bevor etwas geändert wurde. Bei R2
  (`CASCADE` löscht Punkte und Bewertungen mit) den ganzen Pfad `users` → `slots` → `bookings` →
  `points`/`ratings` verfolgt. Entscheid: `RESTRICT` statt `SET NULL`, festgehalten in ADR-0003.
- Drei eigene Befunde, die die automatische Review nicht hatte:
  - `major` passt nicht zu Master-Programmen; umbenannt in `programme`.
  - Ein Feld für die Firmen, auf die man sich vorbereitet, fehlte. Von den drei vorgeschlagenen
    Varianten keine unverändert übernommen: mehrere Firmen, ohne Runde und Datum, normalisiert
    gespeichert (`target_firms`).
  - Die Postgres-Passwörter in `ci.yml` und `docker-compose.yml` hinterfragt. Es sind Wegwerf-Werte,
    aber dabei kam heraus, dass Docker die lokale Datenbank im ganzen WLAN geöffnet hatte; jetzt nur
    noch auf `127.0.0.1`.
- Bei R5 (Sperrdauer auf der Landing-Page) die Requirements nachgelesen: FR-28 sagt «one semester
  (four months)», also kein Widerspruch, nur ungenau. Text auf «four months» geändert.
- Verlangt, dass auch die kleinen Befunde (R5, R8, R10) noch vor der Review durch CS 2 behoben werden.

---

## 2026-11-22: Oberfläche auf Englisch

**Prompt:** «mach die oberfläche auf englisch (entschieden)»

**Was zurückkam:** Alle Texte der Landing-Page, Kopfzeile, Fusszeile und Platzhalterseiten übersetzt,
`lang="en"`, Bildbeschreibung (aria-label) übersetzt. Im Browser auf Desktop und Handy geprüft.

**Fehler / Debugging:** Das Ersetzungsskript des Agents brach ab, weil `str.replace` beide Vorkommen
von «Zur Startseite» schon beim ersten Durchgang ersetzt hatte und die zweite Prüfung fehlschlug.
Restliche Dateien im zweiten Durchgang übersetzt; danach per `grep` geprüft, dass keine deutschen Texte übrig sind.

---

## 2026-11-22: Erster CI-Lauf auf GitHub (PR #2) schlägt fehl

**Fehler / Debugging:**
- `frontend`: `npm ci` brach ab mit «package.json and package-lock.json … are in sync … Missing: @emnapi/core@2.0.0-beta.2».
  Ursache: Die Lock-Datei war auf dem Mac entstanden; npm hatte die Abhängigkeiten eines nur unter
  anderen Plattformen genutzten Pakets (`@rolldown/binding-wasm32-wasi`) nicht eingetragen. Lösung:
  `node_modules` und `package-lock.json` gelöscht, neu installiert; danach `npm ci`, Lint und Build in
  einem Linux-Container (`node:24`) geprüft, bevor gepusht wurde.
- `secrets`: gitleaks-Action bekam `403 Resource not accessible by integration` beim Lesen der PR-Commits.
  Ursache: Der `GITHUB_TOKEN` hat im Repo nur minimale Rechte. Lösung: im Workflow
  `permissions: contents: read, pull-requests: read` gesetzt.

**Gelernt:** Lokal grün heisst nicht CI grün: Unterschiede bei Plattform (macOS vs. Linux) und Token-Rechten.

---

## 2026-11-22: Review von PR #2 und Fixes

**Prompt (gekürzt):**
> «was soll ich am besten alles reviewen? kann schlecht knapp 11k zeilen code anschauen»
> Danach: automatische Review gestartet, Befunde erst selbst angeschaut, dann:
> «Fix die Punkte 1-4 und implementiere mein zusätzliches feedback: major → programme; neues Feld,
> worauf man sich vorbereitet (filterbar, optional, im Onboarding); wieso stehen die Postgres-Credentials
> im Klartext in ci.yml und docker-compose?»

**Was zurückkam:**
- Priorisierte Leseliste: rund 500 von 10 787 Zeilen sind wirklich zu lesen, der Rest ist generiert.
- Automatische Review (`/code-review`): 10 Befunde, 4 davon wichtig.
- Für das neue Feld drei Varianten (Freitext, Firma + Runde, eigene Tabelle).
- Fixes, zweite Migration, `domain/firms.py`, ADR-0003, Review-Protokoll in `docs/reviews/2026-11-22-pr2-skeleton.md`.

**Was ich geprüft oder korrigiert habe:**
- Eigene Befunde zum Datenmodell, die die automatische Review nicht gesehen hat: `major` passt nicht für
  Master-Programme; es fehlt ein Feld für die Firmen, auf die man sich vorbereitet.
- Bei den Varianten keine der drei unverändert übernommen: mehrere Firmen ja, aber ohne Runde und
  Datum, als normalisierte Liste im Profil.
- Nachgefragt, warum Passwörter im Klartext in CI und Compose stehen. Ergebnis: Wegwerf-Werte, aber die
  lokalen Ports waren im ganzen WLAN offen; jetzt an `127.0.0.1` gebunden.

**Fehler / Debugging:**
- Downgrade der Migration schlug fehl (`constraint "ck_users_ck_users_email_lower_case" does not exist`):
  Die Naming Convention hat das Präfix doppelt gesetzt. Lösung: `op.f(...)`.
- Der Test «Account mit Verlauf lässt sich nicht löschen» hätte auf SQLite auch ohne Fix bestanden,
  weil SQLite Fremdschlüssel nur mit `PRAGMA foreign_keys=ON` prüft. Pragma im Test-Fixture eingeschaltet.

**Gelernt:** Die automatische Review findet technische Fallen, die eigene Review die fachlichen.
Beides zusammen ist deutlich stärker als jedes für sich.
