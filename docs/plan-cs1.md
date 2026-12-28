# Sankt Ready: Plan CS 1 bis Session 2

Stand: 23.11.2026 · Rolle: CS 1 (Grundgerüst, Datenbank, Login, Deployment, später Kalender)
FRs: FR-1, 2, 4, 7, 11, 17, 23, 24, 31–38 · NFRs: NFR-1, 5, 7

Umsetzung auf eigenen Branches, je ein PR pro Arbeitspaket, Review durch CS 2.

Session 2 ist am **Dienstag, 24.11.2026**. Alle Pakete A–E sind eingeplant und machbar; sie werden nicht wegen des Datums gekürzt. Was am 24.11. noch nicht gemergt ist, zeige ich als offenen PR.

**Beschlossen:**
- `domain/types.py` gilt so, wie im Aufteilungsentwurf beschlossen, mit zwei Änderungen aus der Review von PR #2: `major` heisst jetzt `programme`, neu ist das optionale Feld `target_firms` (siehe `docs/reviews/2026-11-22-pr2-skeleton.md`). **In Session 2 der Gruppe vorstellen.**
- Zeitzonen: In der Domain sind alle `datetime` aware und in UTC, siehe Abschnitt 2.
- Hosting: **Variante B, Azure for Students** (Abschnitt 6).
- Region: **Poland Central** statt Switzerland North, weil Azure dort keinen Postgres-Server für das Studenten-Abo anlegt (ADR-0004, 22.11.2026). NFR-5 («Schweiz oder EU») bleibt erfüllt.
- Mail: **Brevo**, nicht Azure, um das Guthaben zu schonen. Absender auf der eigenen Domain `sanktready.tsuhner.com` (Abschnitt 7).
- Sprache der Oberfläche: **Englisch** (britische Schreibweise, z. B. «practise», «programme»), weil der Kurs auf Englisch ist und alle HSG-Studierenden das Tool nutzen können sollen, auch wer nicht Deutsch spricht. Doku und Commits im Team bleiben wie bisher.
- Repo liegt auf einem persönlichen GitHub-Konto: Die gitleaks-Action in der CI braucht keine Lizenz.

---

## 1. Stack

| Ebene | Wahl | Begründung |
|---|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic | Die BWL-Module sind reines Python und werden direkt aufgerufen. |
| Datenbank | Postgres (lokal per Docker), SQLite nur für schnelle Unit-Tests | Partial Unique Index und echtes Locking gegen Doppelbuchungen (NFR-3). |
| Frontend | Vite, React, TypeScript, Tailwind v4, shadcn/ui, TanStack Query, React Router | shadcn wie gewünscht; eine SPA reicht, da das Backend Python ist. |
| Auslieferung | Ein Docker-Container: FastAPI liefert auch das gebaute Frontend aus | Gleiche Origin, kein CORS, einfaches Cookie-Login, ein Deployment. Läuft unverändert auf beiden Hosting-Varianten (Abschnitt 6). |
| Auth | Eigenes Login: E-Mail + Passwort (argon2), serverseitige Sessions im httpOnly-Cookie (SameSite=Lax) | Deckt FR-1, 2, 23, 24 genau ab und ist für NFR-1 gut testbar. |
| Hintergrundjobs | Route `POST /internal/tick` (mit Secret geschützt), alle 10 min von einem Azure Container Apps Job aufgerufen | Kein Scheduler im Prozess: Er würde bei mehreren Replicas doppelt laufen und bei Scale-to-zero gar nicht. Deckt FR-9, FR-12, FR-23 und FR-30 ab. |
| Dev-Umgebung | `.devcontainer` (Python, Node, Postgres, Mailpit) + `docker-compose.yml` | BWL-Personen starten `pytest` direkt in Codespaces. |
| CI | GitHub Actions: ruff, pytest (mit Postgres-Service), Frontend-Build, gitleaks | Coverage und Regressionstests baut CS 2 darauf aus. |

## 2. Repo-Struktur

```
domain/               types.py, firms.py, programmes.py (CS 1) + Stubs: matching.py, booking_rules.py, ratings_blacklist.py
app/
  main.py config.py db.py
  models/             SQLAlchemy-Tabellen
  repositories/       ORM -> frozen dataclasses aus domain/types.py
  api/                auth, onboarding, slots, search, bookings, me, internal (tick)
  services/           security, email (Interface; dev: Mailpit), jobs
migrations/           Alembic
tests/domain/         BWL-Tests
tests/api/            CS-Tests (u. a. NFR-1, NFR-3-Aufbau)
frontend/             Vite + shadcn
docs/                 adr/, runbook.md, reviews/, onboarding-cv-autofill.md, ai-log/<name>.md
infra/                azure-setup.sh, set-secrets.sh (Azure, Paket C)
docker/               start.sh (Migrationen, dann uvicorn)
.devcontainer/  .github/workflows/ (ci, deploy)  docker-compose.yml  Dockerfile  pyproject.toml
```

**Zeitzonen-Konvention (beschlossen):**
- Alle `datetime`-Werte in `domain/` sind timezone-aware und in UTC. Naive Datetimes kommen nicht vor.
- Die DB speichert `timestamptz`. Die Repositories liefern UTC an die Domain.
- Erst das Frontend und die E-Mails rechnen in `Europe/Zurich` um.
- In BWL-Tests: `datetime(2026, 12, 10, 13, 0, tzinfo=UTC)` mit `from datetime import UTC`. Achtung: 14:00 Zürich im Dezember entspricht 13:00 UTC.
- Das steht als Kommentar oben in `types.py` und im README. Ein Test-Helper `domain/testing.py` mit `utc(…)` erspart Tipparbeit.

**Stubs:** Die drei BWL-Module lege ich mit Signatur, Docstring und `raise NotImplementedError` an, genau wie im Aufteilungsentwurf. Die BWL-Personen füllen nur die Funktionsinhalte, so gibt es kaum Merge-Konflikte. Bis ein Modul fertig ist, greift im Service-Layer eine einfache Ersatzlogik, damit die Seiten trotzdem laufen.

## 3. Datenmodell (Entwurf)

| Tabelle | Inhalt | FR/NFR |
|---|---|---|
| `users` | E-Mail (unique, in Kleinbuchstaben per CHECK, endet auf `@student.unisg.ch`), Passwort-Hash. Entsteht erst nach dem Klick auf den Bestätigungslink. | FR-1, 2, 23 |
| `pending_registrations` | E-Mail, Passwort-Hash, Profil als JSON, Token-Hash, `expires_at` = +24 h; der Tick-Job löscht abgelaufene Einträge | FR-18, 23 |
| `profiles` | Name, Programm (`programme`, Bachelor oder Master), Semester (wie eingegeben, mit dem HSG-Semester dazu in `semester_term`; zählt jeden Februar und August weiter, #18), GPA-Kategorie, Praktika pro Tier; Tracks, Formate, Sprachen und Zielfirmen (`target_firms`, optional, normalisiert über `domain/firms.py`) als JSON | FR-3, 3a, 3b |
| `auth_sessions`, `password_reset_tokens` | Login-Sessions, Reset-Links (1 h gültig) | FR-24 |
| `slots` | `owner_id`, `start`, `duration`, `online`, Soft-Delete | FR-4 |
| `bookings` | Status `active`/`cancelled`, `cancelled_by`, `cancelled_at`. **Partial Unique Index auf `slot_id WHERE status='active'`** | FR-7, 10, NFR-3 |
| `booking_setup`, `setup_agreements` | Fokus, Format, Vorbereitung; ändert sich das Setup, werden die Zustimmungen zurückgesetzt | FR-11, 12 |
| `ratings`, `points` | Nur das Schema; kein Update- oder Delete-Pfad (NFR-4). Die Logik machen CS 2 und BWL 3. | FR-13–15, 26–30 |
| Kalender-Tabellen | erst nach Session 2 | FR-31–38 |

`Slot.booked` aus `types.py` wird im Repository abgeleitet: Ein Slot ist gebucht, wenn es eine aktive Buchung gibt.

Verlaufsdaten (Slots, Buchungen, Bewertungen, Punkte) werden nie hart gelöscht: Fremdschlüssel mit `ON DELETE RESTRICT`, siehe ADR-0003.

## 4. Arbeitspakete (Reihenfolge = kritischer Pfad)

Commits mit FR-Nummer, z. B. `FR-24: login with HSG address`. Kleine Commits, damit ich jeden Diff selbst lese (für Abschnitt 4 des Reports).

### A: Grundgerüst · Branch `cs1/skeleton` · erledigt (PR offen, Review-Fixes eingebaut)
- [x] `domain/types.py` wie beschlossen, mit Kommentar zur UTC-Konvention; dazu die drei Stubs und `domain/testing.py`
- [x] FastAPI, DB-Anbindung, Alembic, erste Migration mit allen Tabellen aus Abschnitt 3
- [x] `docker-compose.yml` (Postgres, Mailpit), `.devcontainer`
- [x] CI: ruff, pytest, Frontend-Build, gitleaks
- [x] Frontend: Vite, Tailwind, shadcn, Design-Tokens (Abschnitt 5), Layout und Landing-Page
- [x] `docs/ai-log/thierry.md`, ADR-Vorlage, ADR-001 Stack, ADR-002 Hosting
- [x] Review von PR #2 dokumentiert (`docs/reviews/2026-11-22-pr2-skeleton.md`), 4 wichtige Befunde und 3 eigene Punkte behoben, ADR-003

### B: Login und Onboarding-Abschluss · Branch `cs1/auth` (kritischer Pfad) · erledigt (PR offen)
- [x] FR-1: Registrierung nur mit `@student.unisg.ch` (Gross- und Kleinschreibung egal); seit #120 Adressen aller Universitäten der Liste
- [x] FR-2, FR-23: Bestätigungslink, danach Account samt Profil anlegen; nach 24 h löschen (`app/services/jobs.py`, `POST /internal/tick`)
- [x] FR-24: Passwort mit mindestens 10 Zeichen, Login, Logout, Passwort zurücksetzen
- [x] NFR-1: Alle Routen sind standardmässig geschützt (globale Dependency), öffentlich nur, was mit `@public` markiert ist. Ein Test geht alle Router durch und erwartet bei jeder geschützten Route 401.
- [x] FR-18: Onboarding mit Stepper (Fortschritt als Alpstein-Grat). Der CV-Schritt bleibt ein Platzhalter für CS 2, der letzte Schritt ist E-Mail und Passwort.
- [x] FR-25: Nach dem Anlegen des Accounts direkt zu „Publish your first slots“
- [x] `EmailSender`-Interface (console, SMTP/Mailpit, Brevo-API), dazu Bestätigungs-, Hinweis- und Reset-Mail (Texte kann CS 2 ersetzen)
- [x] Login-Rate-Limit (5 Fehlversuche pro Adresse / 30 pro IP in 15 min), Mail-Limit, Origin-Check bei POST, Sicherheits-Header
- [x] Nach eigener Review: `Full name`, Programm aus HSG-Liste (`domain/programmes.py`), weitere Sprachen, Zielfirmen und Praktika als Suchfeld mit Pills; Tiers werden aus den Praktikumsfirmen berechnet (`internship_firms`). Übergabe an CS 2: `docs/onboarding-cv-autofill.md`
- [x] Befunde der automatischen Review von Paket B behoben (`docs/reviews/2026-11-22-pr3-auth.md`): Rate-Limits mit echter Client-IP und ohne Sperre durch Fremde, Mailfehler als 503, Races, sichere Defaults

### C: Deployment auf Azure · Branch `cs1/deploy` · live unter https://sanktready.tsuhner.com
- [x] Azure for Students aktivieren (CS 1) und Region prüfen. Switzerland North war erlaubt, Container Apps laufen dort, aber **Postgres liess sich dort nicht anlegen** (siehe unten).
- [x] Im Portal geprüft: Das Gratis-Kontingent für Postgres B1ms greift (bis zu 750 h und 32 GB pro Monat frei; Listenpreis wäre 20.81 $/Monat)
- [x] Dockerfile (mehrstufig: Frontend bauen, Python-Abhängigkeiten mit uv, schlankes Image ohne root), Image nach GHCR
- [x] **Region Poland Central** (ADR-0004): Azure lehnte Postgres in Switzerland North für das Studenten-Abo ab (`SkuNotAvailable` für B1ms und B2s, per CLI und im Portal), Germany West Central und France Central ebenso. In `rg-sanktready`, alles in `polandcentral`: Log Analytics, Container Apps Environment `cae-sanktready-plc` (Modus WorkloadProfiles, nur Consumption), Container App `ca-sanktready`, Postgres B1ms `psql-sanktready`
- [x] Secrets als Container-App-Secrets: `DATABASE_URL`, `SECRET_KEY`, `TICK_SECRET` (erzeugt, nie angezeigt), `BREVO_API_KEY` und GHCR-Token (von CS 1 mit `infra/set-secrets.sh`)
- [x] Datenbankmigration (`alembic upgrade head`) beim Start jedes Containers, abgesichert mit einem Postgres-Advisory-Lock
- [x] Container Apps Job mit Cron `*/10 * * * *` ruft `/internal/tick` auf (getestet)
- [x] Eigene Domain `sanktready.tsuhner.com`: A-Eintrag auf `74.153.32.133` + TXT `asuid` (Cloudflare, Proxy aus: «DNS only»), verwaltetes Zertifikat von Azure (gültig bis Mai 2027, erneuert sich selbst), `APP_BASE_URL` umgestellt
- [x] GitHub Actions: nach grüner CI auf `main` Image bauen, nach GHCR pushen und deployen (`.github/workflows/deploy.yml`, OIDC über Managed Identity `id-sanktready-deploy`, keine gespeicherten Zugangsdaten). Läuft erstmals nach dem Merge auf `main`.
- [x] Kostenwarnung: Budget 50 $, E-Mail bei 20 $ und 50 $
- [x] **Kostenregeln, damit es bei 0 $ bleibt** (im Runbook):
  - nur **ein** B1ms-Server: Die 750 Gratis-Stunden gelten für alle Server zusammen
  - Speicher fix bei 32 GiB, **Storage autogrowth aus**
  - kein High Availability, kein geo-redundantes Backup
  - alle Ressourcen in `polandcentral`, weil Datenverkehr zwischen Regionen extra kostet
  - Log Analytics höchstens 0.1 GB pro Tag
- [x] Review von PR #4 (`docs/reviews/2026-11-23-pr4-deploy.md`): Bestätigung per Knopf (Outlook-Link-Scanner), eigener DB-User für die App, Deploy nur für Pushes auf `main`, Secrets nicht auf der Kommandozeile
- [x] CS 2 (Lukas) hat die Rolle Contributor auf `rg-sanktready` (23.11.2026; schon im HSG-Tenant, keine Gast-Einladung nötig)
- [x] Runbook mit Region (NFR-5) und Deployment-Diagramm: `docs/runbook.md`

### D: Slots, Buchung, Übersicht · Branch `cs1/slots-booking` · erledigt (PR #5, Review `docs/reviews/2026-11-23-pr5-slots.md`)
- [x] FR-4: Slots veröffentlichen und löschen, solange sie frei sind (Soft Delete). Regeln [Annahme CS 1]: Start in der Zukunft (auch kurz davor) und höchstens 90 Tage voraus, auf die Viertelstunde, Dauer 30/45/60/90 min, keine Überschneidung mit eigenen Slots oder gebuchten Sessions, höchstens 30 offene Slots pro Person
- [x] FR-7: Buchung atomar: Der Partial Unique Index entscheidet, die zweite Buchung bekommt 409. Davor prüft `can_book` (BWL 2); bis das Modul fertig ist, greift eine Ersatzlogik mit derselben Bedeutung (`app/services/rules.py`)
- [x] FR-17: Übersicht mit kommenden Buchungen und vergangenen Sessions, als Buchende und als Besitzerin des Slots
- [x] Testaufbau für NFR-3 (`tests/db/test_nfr3_concurrency.py`): 20 gleichzeitige Requests gegen Postgres, ergibt genau eine Buchung. Fixtures `scenario` und `book_simultaneously` für die Testfälle von BWL 2
- [x] Zwischenlösung bis zur Suche (E): Seite «Book a slot» mit allen offenen Slots anderer, gesperrte Personen ausgeblendet (FR-29, Ersatzlogik: noch niemand gesperrt)
- [x] Zeiten im Frontend in der Zeitzone des Browsers (für Austauschsemester), daneben die St. Galler Zeit, an die API in UTC (`frontend/src/lib/time.ts`)
- [x] Review PR #5: niemand hat zwei Sessions gleichzeitig, Zeilensperren gegen Löschen/Buchen und Doppelklick, einheitliche Personenanzeige, Fehlermeldungen bleiben sichtbar
- [x] Nach eigenem Test (CS 1): Kalender im Stil der App, Zeitfeld zum Tippen mit Aufrunden auf die Viertelstunde, Hinweis «Länge gilt für beide zusammen», «In person» statt «On campus», in der Übersicht wofür sich die andere Person vorbereitet statt des Studiengangs
- [x] FR-10 Stornieren (Branch `cs1/cancel`, 25.11.2026): `POST /api/bookings/{id}/cancel` für beide, nur vor dem Beginn (danach 409; Entscheid CS 1, Review PR #11). Weniger als 24 h vorher bekommt, wer storniert, einen Punkt (`cancellation_points` von BWL 2, bis dahin Ersatzlogik); genau 24 h vorher ist gratis. Storniert die buchende Person, ist der Slot wieder frei; storniert die Besitzerin, wird er mit zurückgezogen (Entscheid CS 1, 25.11.2026). Die andere Person bekommt eine Mail, mit eigenen Limits (5 pro Postfach, 10 pro stornierender Person und Tag), damit Buchen und Stornieren weder Postfächer flutet noch die Limits der Reset-Mails aufbraucht. Seite der Session: Stornieren über einen Pop-up zur Bestätigung, mit Hinweis, bis wann es gratis ist; danach ein roter Hinweis in der Übersicht, der nur einmal erscheint. Die Punkte sperren erst, wenn `status` von BWL 3 (PR #12) eingebaut ist
- Setup (FR-11): in Paket E
- **Absprache mit CS 2 (Review PR #5):** Die Bestätigungsmail nach einer Buchung (NFR-8, Paket H) geht direkt in `book()` nach dem `commit()` raus. Die Stelle nicht umbauen, ohne CS 2 Bescheid zu geben
- ~~Buchungen kurz vor Beginn vs. FR-12~~: in Session 2 entschieden, siehe `docs/session-2-decisions.md`

### E: Suche, Setup, Kalender-Spike · Branch `cs1/search-setup`
- [x] Suchseite (FR-5, FR-6) an `find_partners` angebunden (PR #8, Review `docs/reviews/2026-11-23-pr8-search.md`): `GET /api/search` (Track, Format und mindestens eine Sprache Pflicht; Studiengänge, Semester, GPA, Tier, Zielfirma optional; mehrere Sprachen oder Studiengänge: einer muss passen), Seite «Book a slot» mit Filtern in der URL (ungültige Werte werden ignoriert), vorbelegt mit dem eigenen Profil, pro Person die freien Slots zum direkten Buchen. Höchstens 3000 Kandidaten-Slots und 50 Personen pro Suche, mit Hinweis, wenn mehr passen. Bis BWL 1 fertig ist, greift eine Ersatzlogik in `app/services/rules.py` mit den Regeln aus dem Draft von BWL 1 (PR #1): Semester «dieses oder höher», GPA «diese Kategorie oder besser» (ohne GPA fällt man raus), Tier «mindestens ein Praktikum», Firma über `firm_key`, sortiert nach dem frühesten freien Slot. Die Zwischenliste `GET /api/slots/open` aus D ist weg
- [x] Setup-Seite (FR-11) `/sessions/:id`, erreichbar aus der Übersicht: Online (Meeting-Link, nur `https://`) oder vor Ort (Ort), Fokus, Vorbereitung. Wer speichert, schlägt vor und stimmt damit zu (sobald ein Link oder Ort drinsteht); die andere Person stimmt genau der gesehenen Version zu (sonst 409). Jede Änderung setzt die Zustimmungen zurück (FR-12). Änderungen bis zum Beginn. Die Übersicht zeigt pro Session, wer handeln muss
- [x] **Mit CS 2 (Paket H):** Mail an die andere Person, wenn ein Setup vorgeschlagen oder geändert wird (Review PR #8). Stelle in `save_setup` markiert; wichtig, sobald FR-12 Buchungen ohne Zustimmung storniert **Erledigt im Kalender-PR #14** (`setup_changed_mail`, zusammen mit dem Update des Kalendereintrags): erster Vorschlag «proposed», danach «changed», mit der Frist nach FR-12, solange sie gilt; ein Entwurf ohne Link oder Ort bittet ums Ergänzen statt ums Zustimmen (29.11.2026). CS 2 darf den Text umformulieren.
- [x] FR-12 Frist im Tick-Job (`app/services/jobs.py`, `setup_deadlines`): 48 h vor Beginn eine Erinnerung an beide (einmal, `bookings.setup_reminded_at`), 24 h vor Beginn Storno ohne Punkte (`setup_timeout`) und Mail an beide, wenn nicht beide zugestimmt haben. Bei Buchungen weniger als 24 h vor Beginn gilt die Frist nicht (Session 2). Entscheidet über `setup_status` von BWL 2, bis dahin Ersatzlogik in `app/services/rules.py`; `domain.types.Booking` hat dafür neu `booked_at`. Die Mails sind schlichte Vorlagen in `app/services/email.py`, CS 2 darf sie in Paket H umschreiben. Storniert wird nur, wenn die Erinnerung vorher rausging (Review PR #8: sonst nach einem Ausfall des Jobs Storno ohne Vorwarnung). Übersicht und Setup-Seite zeigen die Frist («Agree by …», `agree_by` im API); `rules.setup_deadline` muss zu `setup_status` passen
- [x] Format pro Slot (Session 2): `Slot.format`, genau ein Format pro Slot; Case Study genau 90 min, Technical 60 oder 90, Personal Fit 30–90 (`domain.types.DURATIONS`). Seit 10.12.2026 Case Study und Technical auch 120 min, in allen Tracks. `Profile.formats` ist weg (Onboarding, Profil, Datenbank). Die Suche zeigt nur Slots des gesuchten Formats (Pflichtfilter, startet mit Case Study). Migration `b7c2e19d4a31` gibt bestehenden Slots ein passendes Format
- [x] `find_partners` mit `scores` (FR-15, Session 2), Signatur wie im Draft von BWL 1; die App übergibt leere Scores, bis BWL 3 und die Bewertungsseiten von CS 2 da sind
- [x] Meeting-Link (Branch `cs1/teams-link`, 25.11.2026): Link «Create a Teams meeting» beim Feld. Er öffnet in Teams das Formular für ein neues Meeting mit Titel, Zeit und der Adresse der anderen Person; wer dort speichert, lädt sie ein und kopiert den Link ins Setup. Dafür zeigt die Setup-Seite den beiden Teilnehmenden die Adresse der anderen Person (`partner_email`), sonst nirgends. Teams-Meetings direkt über Graph anzulegen, geht nicht ohne Freigabe der HSG-IT (Spike unten). Ein eingebetteter Videocall mit dem Zoom Video SDK ist als Vorschlag für die Gruppe in Arbeit (Branch `cs1/zoom-plan`)
- [x] **Videocall in der App (Branch `cs1/zoom-plan`, 28.11.2026, ADR-0006):** Erweiterung von FR-11 mit dem Zoom Video SDK. Im Setup unter «Online» die Wahl «Video call in Sankt Ready» oder «Meeting link»; ab 15 Minuten vor Beginn (seit #76, vorher 10) «Join the call» auf der Session-Seite, eigene Seite `call.html` mit dem UI Toolkit. Token von `POST /api/bookings/{id}/call-token`: nur die zwei Teilnehmenden einer aktiven Buchung, nicht gesperrt, im Zeitfenster; Host ist die Besitzerin des Slots; `DE,NL`. Hinweis zu Zoom einmal pro Person (NFR-5). Der Teams-Knopf und eigene Links bleiben; ohne Zoom-Keys ist die Option aus.
- [x] **Spike Kalender (25.11.2026):** Ergebnis: nein. Das Azure-Abo liegt im Tenant «Universitaet St.Gallen»; dort lesend abgefragt (`policies/authorizationPolicy`):
  - Studierende dürfen keine Apps registrieren (`allowedToCreateApps: false`); unsere App läge also in einem fremden Tenant, ohne verifizierten Herausgeber.
  - Zustimmen dürfen Studierende nur Apps verifizierter Herausgeber, und nur für Rechte, die die HSG als «low impact» eingestuft hat (`microsoft-user-default-low`): `email`, `openid`, `offline_access`.
  - `Calendars.Read`, `Calendars.ReadWrite` und Teams-Meetings über Graph brauchen darum eine Admin-Freigabe der HSG-IT. Microsoft verlangt das seit Ende 2025 ohnehin standardmässig für Exchange- und Teams-Daten (MC1163922).
  - «Publish a calendar» mit «Can view when I'm busy» ist im Outlook der HSG möglich (getestet von CS 1).
  - **Entscheid CS 1:** Kalender ohne Anmeldung, als Kombination aus drei Teilen: Einladungen per Mail (FR-36/37), ein eigener Feed pro Person zum Abonnieren, und das Lesen der belegten Zeiten über den veröffentlichten Kalender-Feed (FR-31–34, FR-38). FR-35 gibt es nicht mehr. Der Wortlaut von FR-31, FR-36 und FR-37 («connect», «create an event in the connected calendar») ist im Report anzupassen; Vorschlag in `docs/calendar.md` (PR #14).

### F: Aus dem Weekly vom 2.12.2026 (Issues #49 bis #58)
- [x] **#49, Publish slots** (Branch `cs1/publish-slots`): «My slots» heisst «Publish slots». Ein Slot ist für genau einen Track des Profils und für einige seiner Sprachen (`slots.track`, `slots.languages`, Migration `3d3aa480ce63`); der Server prüft beides gegen das Profil. Ohne Track nimmt er den einzigen des Profils, bei mehreren gibt es 422. Die Suche vergleicht Track und Sprachen des Slots statt des Profils; das macht BWL 1 in `find_partners` (#56, PR #65). Slots von vorher (Track `NULL` bei mehreren Tracks im Profil) gelten wie bisher über das Profil. Die Vorschläge aus dem Kalender (FR-33) sind von der Kalenderseite hierher gezogen, die Zeitauswahl zeigt alle Viertelstunden, und Track und Sprachen stehen bei jedem Slot und jeder Session
- [x] `to_domain_slot` gibt Track und Sprachen an `find_partners` weiter (`Slot.track` als `Track`, `Slot.languages` als `frozenset`; die zwei Felder in `domain/types.py` gleich wie in #65, damit beide PRs in jeder Reihenfolge sauber mergen). Review von #65, 03.12.2026. Entschieden (CS 1): Ab #56 entscheidet allein der Slot, auch wenn sein Track oder seine Sprache später aus dem Profil genommen wird
- [x] **Nach #56:** Filter in `app/api/search.py` und `rules.slot_fits` entfernt, seit `find_partners` den Slot selbst vergleicht (#65 auf `main`, 03.12.2026); die Suche hängt nur noch an der Zuordnung in `to_domain_slot`. Neuer Test: Ein Slot bleibt auffindbar, wenn sein Track und seine Sprache aus dem Profil genommen werden
- [x] **Review CS 2 zu #59 (05.12.2026):** Die Bewertung wählt den Track der Session vor, solange er unter den Tracks der anderen Person ist; «Published N slots» bleibt stehen, auch wenn danach kein Vorschlag mehr übrig ist; der Migrationstest prüft gelöschte und gebuchte Slots und den Downgrade; die Migration läuft in `batch_alter_table` (die ganze Kette läuft auf SQLite trotzdem nicht, `9989342a7e1f` bricht vorher ab); Hinweis «At least one» bei den Sprachen, ein Satz zu einem Track pro Zeit in der Einleitung (nur bei mehreren Tracks), Notiz zu `MAX_CANDIDATE_SLOTS` im Docstring der Suche
- [x] **Wunsch CS 2:** im Issue #49 vermerken, dass ein Slot ohne Track bei nur einem Track im Profil diesen bekommt (Abweichung vom Issue, von CS 2 gutgeheissen): vermerkt am 05.12.2026, die Antwort auf die Review steht in #59
- [x] **#50, bis zu 3 Kalender** (Branch `cs1/calendar-sources`): Jede Person verbindet bis zu 3 Kalender für belegte Zeiten, je mit einem Namen nach Wahl (leer: der Host des Links); ein vierter und derselbe Link ein zweites Mal geben 409. Belegt in einem Kalender heisst belegt. Tabelle `calendar_sources`, `busy_times.source_id` mit `ON DELETE CASCADE`, Migration `3e5fadf1234b` (der Link von vorher wird der erste Kalender). API `POST /api/calendar/sources`, `DELETE /api/calendar/sources/{id}`, die Liste in `GET /api/calendar`; die alten Routen sind weg. Der Tick ersetzt die belegten Zeiten pro Kalender, Fehler, Hinweis in der Übersicht und Mail gelten pro Kalender. «Calendar» steht im Kontomenü zwischen «Profile» und «Blacklist». Tick auf 0,25 vCPU gemessen: rund 100 kleine Kalender pro Tick, `SYNC_BUDGET` bleibt vorerst 60 s (`docs/calendar.md`)
- [x] **Review CS 2 zu #60 (07.12.2026), alle Punkte im PR:** derselbe Link mit Schema oder Host in anderer Schreibweise oder mit `:443` gibt 409 (gespeichert in dieser Form, auch alte Links so verglichen); Name mit geschütztem Leerzeichen und Emoji erlaubt, Länge nach den Leerzeichen gezählt, Steuer- und Formatzeichen abgelehnt; «Cancel» leert das Formular samt Fehler; eine gesammelte Mail pro Person statt einer pro Kalender; der Tick liest zuerst den ersten Kalender jeder Person, dann die zweiten (`docs/threat-model.md`); Tests für denselben Link oder Namen während des Lesens und dafür, dass kein Link in der Mail steht; zwei Kalender dürfen nicht gleich heissen (Name oder Host), Umbenennen über `PATCH /api/calendar/sources/{id}`, Entfernen fragt nach; entfernte Kalender zählen im Tick nicht mehr als gelesen
- [x] **Re-Review CS 2 zu #60 (07.12.2026, Approval), auch die Kleinigkeiten im PR:** Umbenennen sperrt die Zeile (404 statt 500, wenn ein anderer Tab entfernt); Namen ohne Hangul-Füller und Braille-Leerzeichen, mit etwas Sichtbarem, verglichen ohne Verbinder und Selektoren, ein Tab wird ein Leerzeichen; Links ohne Punkt am Host, als Punycode, ohne Fragment; die Mail nennt alle Kalender, die gerade nicht lesbar sind; `PATCH` braucht den Namen; das Namensfeld zählt nicht mehr selbst (80 statt 40, der Server zählt)
- [x] **#54, Session verschieben, gemeinsam absagen, früher beenden** (Branch `cs1/session-proposals`): Auf der Session-Seite schlägt eine der zwei Personen eine neue Zeit (gleiche Dauer und gleiches Format) oder eine Absage vor; die andere sieht den Vorschlag auf der Seite und per Mail und nimmt an oder lehnt ab. Ein offener Vorschlag pro Session (Tabelle `session_proposals`, ein neuer ersetzt den alten), er verfällt beim früheren der zwei Beginne. Angenommen: `slots.start` wandert, Einladungen und Feed bekommen die neue Zeit, die Frist von FR-12 und die Erinnerungen zählen ab dem neuen Beginn. Eine Absage im Einvernehmen gibt keinen Punkt, auch unter 24 h (`CancelReason.AGREED`); BWL 2 kann das mit `agreed_by_both` in `cancellation_points` und mit `can_move` im eigenen Modul regeln, bis dahin gelten Platzhalter in `app/services/rules.py` (BWL 2s Regeln kamen mit #63, die Platzhalter gingen mit #72). «End session for both» im Call und auf der Session-Seite setzt `bookings.ended_at`; danach gibt der Call kein Token mehr, beide kommen zum Bewerten, Kalender und Slot bleiben (endet die Session vor 15 Minuten nach Beginn, kann niemand einen No-Show melden, ausser beim Videocall gegen die beendende Person, wenn nur die andere ein Token hat, siehe A12 unten). Migration `5b8e2c7d9f14`, API in `app/api/session_changes.py` (`docs/calendar.md`, Threat Model)
- [x] **Review CS 2 zu #61 (07.12.2026), alle Punkte im PR:** Übersicht ohne «Join the call» nach dem Ende (Fenster schliesst mit dem Ende); FR-9 und FR-12 prüfen den Beginn unter der Sperre mit neu gelesenem Slot, FR-12 gibt sonst zurück, und eine verschobene Session bekommt keine zweite Erinnerungsmail mit der alten Zeit; eine Session auf einem Slot mit früheren Buchungen zieht auf eine eigene Slot-Zeile; Test der Rückgabe prüft die Stunde; Teams-Satz in der Mail zur neuen Zeit; `ProposalAnswerIn` mit `extra="forbid"`, `always` beim Absagen begründet; Punkte in Vorschlag, Mails und Seite aus der Regel von BWL 2; Vorschlags- und Absagemails umbrochen, Frist auch beim Absage-Vorschlag; «Propose new time» erst nach einer Änderung; die Seite sagt, wer beendet hat (`bookings.ended_by`, in der Migration von #54)
- [x] **Approval CS 2 zu #61 (07.12.2026), auch die Kleinigkeiten im PR:** `active_session(lock=True)` sperrt nur die Buchung und liest den Slot danach (aus #62 übernommen, dort gleich), ebenso `jobs.suspension_cancellations` (FR-29); die Punkte einer Absage im Einvernehmen gelten für den Moment des Vorschlags (`ProposalOut.points`, Mail, Seite und Absage gleich); der Downgrade der geänderten Migration `5b8e2c7d9f14` geht auch von ihrer ersten Version aus (`IF EXISTS`), der Hinweis dazu gehört in die PR-Beschreibung; `ChangeSession` nimmt nach einer Verschiebung schon die neue Zeit (`key={data.start}` seit #54), keine Änderung
- [x] **A12, Setup nach der Frist einfrieren, Call-Beitritte speichern** (Branch `cs1/setup-freeze`, der offene Punkt aus dem Threat Model, «eigener PR mit CS 1» in `docs/plan-cs2.md`): Haben beide zugestimmt und beginnt die Session in weniger als 24 h (Frist von FR-12), wird eine Änderung am Setup zum Vorschlag (Tabelle `setup_proposals`); das vereinbarte Setup gilt weiter, bis die andere Person annimmt, und verfällt sonst beim Beginn. So entgeht niemand mit einer Änderung kurz vorher einer No-Show-Meldung, und der Tick storniert keine eingefrorene Session als `SETUP_TIMEOUT`. Das erste Token für den Videocall pro Person wird gespeichert (Tabelle `call_joins`): Wer es vor 15 Minuten nach Beginn bekam, kann nicht als No-Show gemeldet werden, und eine Session, die vorher beendet wurde (#54), hat keinen No-Show. Übersicht und Bewertungsseite zeigen den Grund (`no_show_refusal`). Migration `8c4f1a7e2d63`, Tests in `tests/api/test_setup_freeze.py` (Threat Model A12, `docs/calendar.md`)
- [x] **Review CS 2 zu #62 (07.12.2026), alle Punkte im PR:** Wer die Session vor 15 Minuten nach Beginn beendet, kann keinen No-Show melden, die andere Person gegen sie schon (`ended_by`); eine Verschiebung löscht die Beitritte und verwirft eine offene Änderung am Setup (die Mail sagt es), eine Änderung ohne Videocall löscht die Beitritte; die Bewertung sperrt die Buchung wie das Token, und `active_session` liest den Slot nach der Sperre neu; die Blacklist ist nur «vorläufig», solange gegen die Person selbst gemeldet werden kann; dieselbe Änderung wie die offene der anderen Person nimmt sie an; die Mail zur Änderung sagt, was sich ändert (ohne neuen Link oder Ort), dass sie bis zum Beginn offen ist, und ist bei 72 umbrochen; Betreff «You accepted the change to the setup»; «Token = beigetreten» in A12 mit dem Beispiel 14:59 geschärft; Test der Verschiebung über den Weg der App statt eines rohen `UPDATE`
- [x] **Re-Review CS 2 zu #62 (07.12.2026), alle Punkte im PR:** Wird die Session vor 15 Minuten nach Beginn beendet, kann niemand einen No-Show melden; einzige Ausnahme ist der Videocall, bei dem nur die andere Person ein Token hat (Entscheid CS 2; die Fassung der ersten Runde traf die ehrliche Person vor Ort oder mit eigenem Link), Dialog «Ending now means neither of you can report a no-show»; die Mail zu einer Änderung zitiert Fokus und Vorbereitung nicht mehr (ein Link darin wäre klickbar gewesen) und sagt, wenn sie die offene Änderung der anderen Person ersetzt; die Vorschau des Calls holt kein Token mehr (`call-check`), erst «Join»; kein Deadlock mehr zwischen Token und angenommener Verschiebung (Token sperrt zuerst die Person, `lock_student` mit `FOR NO KEY UPDATE`); das Formular zeigt «Accept this change», wenn es genau die offene Änderung der anderen Person enthält
- [x] **Approval CS 2 zu #62 (07.12.2026), auch die Kleinigkeiten im PR:** Ablehnen oder Zurückziehen einer Änderung, die nicht mehr offen ist (angenommen, zurückgezogen, verfallen), gibt 409 `CHANGE_GONE` wie das Annehmen; die Seite sagt dann, warum die Karte verschwand (`onGone`, das galt auch fürs Annehmen); Migration `8c4f1a7e2d63` hängt nach #68 an `c5f2a9e7d3b1`
- [x] **#57 nach #63, `moved_at`** (Branch `cs1/moved-at`, #72): Die App speichert beim Annehmen einer neuen Zeit `bookings.moved_at` (Migration `f872c9fc5616`, nach #71 an `d8b2e6f4a1c9`) und gibt es an BWL 2s Regeln weiter (Tick, Bewertung, `can_move`); die Frist der Seiten (`rules.setup_deadline`) rechnet wie BWL 2 ab dem späteren von Buchung und Verschiebung. Die Platzhalter für BWL 2s vier Regeln in `app/services/rules.py` sind entfernt, die 24 h von FR-10 sind BWL 2s Konstante. Die Frage an CS 2, ob FR-9 auch ab `moved_at` rechnen soll, ist in der Review beantwortet: nein. Die Erinnerung bringt Ort, Link und Text der anderen Person, die der Mail zur neuen Zeit fehlen.
- [x] **Aus #54, Verschiebungen kurz vor Beginn** (erledigt, nachgeführt 09.12.2026): Die Frage in #57 beantwortete BWL 2 am 03.12.2026: Eine Session, die auf weniger als 24 h vor dem neuen Beginn verschoben wird, hat wie eine kurzfristige Buchung keine Frist von FR-12. Gebaut in #63 (`setup_status` ab `moved_at`) und #72 (die App speichert `moved_at`). In der App kommt schon unter 36 h vor dem neuen Beginn keine Erinnerung und keine Frist mehr, wie bei einer Buchung in dieser Zeit (`docs/calendar.md`, Mail-Limits)
- [x] **#54, Feedback von Lukas** (#77, PR von CS 2, Review und Entscheide CS 1, 09.12.2026): Die Übersicht zeigt den offenen Vorschlag beiden, mit Chip; eine Ablehnung schickt der vorschlagenden Person eine Mail, mit eigenem Limit pro Paar (`decline_mails_by_pair`, gezählt bei der vorschlagenden Person), damit sie keine Kalender-Mails verdrängt; derselbe Vorschlag nochmals ändert nichts (keine Mail, keine neue Version). Dazu die Kalender-Seite mit Status-Karten und Wochenansicht
- [x] **#76, Call 15 statt 10 Minuten vor Beginn** (Branch `cs1/call-opens-15`, PR #78, 09.12.2026): `video_call.OPENS_MINUTES`; Meldung 409 und Erinnerung von FR-9 nehmen die Zahl von dort, Grenztest bei genau 15 Minuten und 1 s davor. Die No-Show-Regel bleibt
- [x] **Durchgang nach dem Merge von #75, #77 und #78** (09.12.2026, lokal mit den Testkonten aus `scripts/seed_local.py`, danach live): Partnerkarte nur bei kommenden Sessions, beim Bewerten nur der Name; Profil gesperrt mit Fokus nach «Edit profile»; Dialog beim Slot und beim Kalender mit Fokus zurück; Vorschlag zum Absagen in Übersicht und Session-Seite, Ablehnung mit Mail; Wochenansicht und «Not read for a day»; «Join» ab 15 Minuten vorher. Live: Seite, `/api/health` und `/api/health/db` ok, Revision `28d59a4` ohne Fehler im Log. Keine Befunde

## 5. Design: angelehnt an duna.com

Was auf duna.com zu sehen ist:
- Gemaltes, pastelliges Landschaftsbild als Hero
- Grosse, dünne Grotesk-Titel (GT America, Gewicht 400, 36–44 px) mit engem Buchstabenabstand (etwa −0.04em)
- Schwarze Pill-Buttons (`#160F0C`), Glas-Chips mit `rgba(255,255,255,.1)` und weichzeichnendem Hintergrund
- Viel Weissraum, Karten und Tabs in hellem Grau `#F7F7F5`, Text in Fast-Schwarz `#222221`, Akzent in dunklem Pflaume `#1B0624`

Übertragung auf Sankt Ready:
- Hero: gemaltes Bild vom Alpstein bzw. Säntis in der Abenddämmerung, generiert, ohne HSG-Logo
- Schrift: eine freie Grotesk als Ersatz für GT America, z. B. Hanken Grotesk oder Geist. Die endgültige Wahl treffe ich beim Bauen mit dem Plugin `frontend-design`.
- shadcn-Tokens überschreiben statt das Standard-Theme zu übernehmen: Buttons mit Radius `full`, warmes Off-White, Pflaume als Primärfarbe
- Hell und dunkel über CSS-Variablen

KI-Assistent (Teil von CS 2), mit [libraries.dev](https://libraries.dev/):
- Das sind npm-Pakete für React, kein shadcn-Registry. Laut FAQ MIT-lizenziert; bei `voice-glow` ist die Lizenz noch zu prüfen.
- `thinking-orbs`: `<ThinkingOrb state="searching" />`, während das LLM den CV ausliest
- `voice-glow`: `VoiceBeam` und `useMicrophone` für einen späteren Voice-Assistenten
- CS 1 hält dafür nur Platz im Onboarding-Layout frei.

Landing und rechtliche Seiten (Branch `cs1/landing-legal`, 9.12.2026, Feedback CS 1):
- [x] Das Logo im Header führt immer auf die Startseite, auch eingeloggt (vorher auf die Übersicht)
- [x] Hero: Die gemalten Hügel reichen über den Rand des Bildes hinaus, so wackelt nur noch ihre obere Kante; unten
  zeigten sich vorher dunkle, ausgefranste Streifen
- [x] «Trusted by» unter dem Hero mit den Logos von esprit St. Gallen und HIC (Dateien und Zustimmung beider
  Organisationen über CS 1), einfarbig gedämpft
- [x] Impressum (`/imprint`) und Datenschutzerklärung (`/privacy`), englisch wie die App, verantwortlich CS 1 und
  CS 2, Postadresse c/o Universität St. Gallen, Dufourstrasse 50 (Entscheid CS 1); Fakten aus Runbook (NFR-5), Threat Model und ADRs. Die Fusszeile mit den Links steht jetzt auf jeder
  Seite ausser dem Call; die Registrierung verlinkt die Datenschutzerklärung
- [x] «Trusted by» auf Wunsch von CS 1 doch farbig und auf dem unteren Teil des Hero, auf Glas wie der Chip darüber
- [x] Kontaktadresse `hello@sanktready.ch` bei Forward Email eingerichtet (eigener, verschlüsselter TXT, Runbook
  «Eigene Domain», 9.12.2026): Testmail kam bei CS 1 und CS 2 an
- [x] Bestätigt (abgeklärt, CS 1, 9.12.2026): `hello@` über Forward Email (USA) in zwei Postfächer (Threat Model,
  Restrisiken)
- [x] **Review von CS 2 zu #79** (9.12.2026): Datenschutzerklärung Satz für Satz gegen den Code korrigiert und
  ergänzt: Videocall (erster Beitritt, Vorname an Zoom), früheres Ende, erhaltene Bewertungen beim Löschen nur
  geleert, Hash der Adresse auch 7 Tage nach der letzten Session, Punkt beim Löschen, kleinere Karte nach der
  Session, HSG-Adresse für den Partner, GPA und Semester für alle, Anzahl Bewertungen, «Other», offene
  Registrierung, Reset-Links, Cookie 14 Tage, Kalender (Name, Fehler, Wochenfenster, eigener Feed), Verfall der
  Punkte, No-Show-Meldungen, Mail bei Sperre, Rate-Limits. Dazu der Dialog zum Löschen, der Satz zu Zoom im
  Runbook und ein Link auf die Datenschutzerklärung beim CV-Upload
- [x] **Re-Review von CS 2 zu #79** (Approval, 9.12.2026): die zwei Kleinigkeiten im PR (Totals pro Stunde statt pro
  Tag; Punkte auch nach dem Ende einer Sperre auf 0; Verweis im Runbook in Klammern); Dialog zum Löschen mit dem
  lokalen Testkonto angesehen. Dazu die Logos verlinkt: esprit auf `espritsg.ch`, HIC auf `investment-club.ch`,
  neuer Tab (Wunsch CS 1)

## 6. Hosting

**Entscheid: Variante B, Azure for Students.** Mail läuft nicht über Azure, sondern über Brevo (Abschnitt 7). Variante A bleibt als Rückfalloption dokumentiert, falls das Studenten-Abo die nötigen Dienste oder Regionen nicht erlaubt.

Die App ist in beiden Fällen dieselbe: ein Docker-Image, Konfiguration über Umgebungsvariablen (`DATABASE_URL`, `SECRET_KEY`, `TICK_SECRET`, `MAIL_*`) und `/internal/tick` für die Hintergrundjobs. Ein Wechsel der Variante kostet darum wenig.

### Variante A (Rückfalloption): Render Hobby + Neon + Brevo (alles gratis)

| Baustein | Dienst | Gratis-Umfang | Haken |
|---|---|---|---|
| App | **Render**: Workspace-Plan **Hobby** (0 $), Instanztyp **Free**, Region Frankfurt | 512 MB RAM, 0.1 CPU, 750 h/Monat (reicht für 24/7), 5 GB Datenvolumen pro Monat, keine Kreditkarte | Schläft nach 15 min ohne Traffic ein, Aufwachen dauert etwa 1 min. Wird das Datenvolumen überschritten, werden die Dienste ohne hinterlegte Karte gesperrt, mit Karte kostet jedes weitere GB 0.15 $. Ob die Free-Instanz in Frankfurt wählbar ist, in der Regionsauswahl prüfen. |
| Datenbank | **Neon Free**, Region AWS Frankfurt | 1 GB Speicher, 100 Compute-Stunden pro Monat, kein Pausieren wegen Inaktivität | Region beim Anlegen prüfen. Laut einer Quelle wird ein Projekt nach 90 Tagen Inaktivität gelöscht; bis Ende Dezember irrelevant. **Nicht** die Render-Postgres nehmen, die läuft nach 30 Tagen ab. |
| Jobs | **cron-job.org** oder ein geplanter GitHub-Actions-Workflow ruft alle 10 min `/internal/tick` auf | gratis | Die Pings halten die Render-Instanz nebenbei wach, dadurch kein Kaltstart in der Demo. GitHub-Actions-Cron kann sich verzögern, cron-job.org ist pünktlicher. |
| Mail | **Brevo Free** | 300 Mails/Tag, ohne Ablauf, Daten in der EU | Braucht für gute Zustellung eine eigene Domain (siehe Abschnitt 7) |

**Vorteile:** keine Kreditkarte, schnell eingerichtet, Deploy direkt aus GitHub.
**Nachteile:** 0.1 CPU macht NFR-7 (50 User, p95 unter 2 s) knapp. Entweder messen wir ehrlich und schreiben das Resultat in den Report, oder wir stellen nur für den Lasttest kurz auf Starter (7 $/Monat) um. Die Daten liegen in Deutschland, also in der EU, nicht in der Schweiz; NFR-5 ist damit erfüllt.

### Variante B (gewählt): Azure for Students

| Baustein | Dienst | Kosten | Haken |
|---|---|---|---|
| Konto | **Azure for Students**, aktiviert mit der HSG-Adresse | 100 $ Guthaben für 12 Monate, keine Kreditkarte. Ist das Guthaben aufgebraucht, stoppen die Dienste statt zu verrechnen. | Läuft auf eine Person, die anderen brauchen Zugriff über RBAC (Gast-Einladung). |
| Region | ~~Switzerland North~~ → **Poland Central** (`polandcentral`), siehe ADR-0004 | – | Eine Azure Policy auf dem Studenten-Abo («Allowed resource deployment regions») erlaubt nur `polandcentral`, `francecentral`, `switzerlandnorth`, `belgiumcentral`, `germanywestcentral`. Container Apps (`managedEnvironments`) gibt es in Switzerland North. **Alle Ressourcen** (Ressourcengruppe, Container Apps Environment, Log Analytics Workspace, Postgres) müssen in `switzerlandnorth` liegen, sonst blockiert die Policy das Deployment. |
| App | **Azure Container Apps** (Consumption), Image aus GitHub Container Registry (GHCR, gratis) | Monatliches Gratis-Kontingent; darüber geschätzt höchstens etwa 15 $/Monat bei Dauerbetrieb, aus dem Guthaben | Bei `minReplicas: 0` ein Kaltstart von wenigen Sekunden, bei `minReplicas: 1` keiner. Alternative: App Service B1 (etwa 13 $/Monat, aus dem Guthaben). Den Gratis-Plan F1 nicht nehmen, er erlaubt nur 60 CPU-Minuten pro Tag. |
| Datenbank | **Azure Database for PostgreSQL Flexible Server**, Burstable `Standard_B1ms` | **Gratis**: bis zu 750 h und 32 GB pro Monat, im Portal bestätigt (Listenpreis 20.81 $/Monat). Ein Server läuft damit durchgehend gratis. | In `switzerlandnorth` für das Studenten-Abo **nicht** anlegbar (`SkuNotAvailable`), darum Poland Central (ADR-0004). Die 750 h gelten für alle Server zusammen: nur ein Server, 32 GiB fix, kein Autogrowth, kein HA, kein Geo-Backup (Kostenregeln in Paket C). |
| Jobs | **Container Apps Job** mit Cron-Zeitplan, ruft alle 10 min `/internal/tick` auf | fast gratis | Ein externer Dienst ist nicht nötig. |
| Mail | **Brevo Free** (nicht Azure Communication Services, um das Guthaben zu schonen) | gratis | siehe Abschnitt 7 |
| Domain | `sanktready.tsuhner.com` (vorhanden) als eigene Domain der Container App | gratis, verwaltetes Zertifikat | **A-Eintrag** auf die statische IP des Environments + TXT `asuid.sanktready.tsuhner.com`. Kein CNAME, weil auf demselben Namen der TXT von Brevo liegt (Abschnitt 7). |

**Vorteile:** Die Daten können in der Schweiz liegen, das ist für NFR-5 die stärkste Aussage. Kein Einschlafen, mehr CPU (besser für NFR-7), Cron eingebaut, alles in einem Portal.
**Nachteile:** Deutlich mehr Einrichtungsaufwand (Ressourcengruppe, Registry-Zugriff, Netzwerk, Secrets). Hängt am Konto einer Person.

### Vorgehen

1. Region: geplant war Switzerland North; umgesetzt ist **Poland Central** (ADR-0004). Für NFR-5 heisst das: Alle Daten liegen in der EU (Polen), der Mailversand über Brevo ebenfalls in der EU.
2. Erlaubt das Abo Container Apps oder Postgres B1MS nicht, auf Variante A ausweichen. Der Umzug ist ein neues Deployment desselben Images, dazu `pg_dump` und `pg_restore`.
3. Guthaben schonen: Container App mit `minReplicas: 0` ausserhalb von Demo und Lasttest, nur 0.25 vCPU / 0.5 GiB; Budget-Alerts setzen; Kostenregeln für Postgres aus Paket C einhalten. Für den Lasttest (NFR-7) und die Demo kurz auf `minReplicas: 1` stellen.

## 7. Mail-Provider

| Provider | Gratis | EU-Datenhaltung | Bewertung |
|---|---|---|---|
| **Brevo** (FR) | 300/Tag, ohne Ablauf | Daten in der EU, Support und Subunternehmer teils ausserhalb | **Gewählt** |
| Mailjet (FR) | etwa 200/Tag (Angaben schwanken) | wie Brevo | Alternative |
| Scaleway TEM (FR) | 300/Monat | Alles in der EU, klarste Zusage | Für NFR-5 am saubersten; eigene Domain nötig |
| Azure Communication Services | aus dem Guthaben | Datenstandort Europa oder Schweiz wählbar | nicht gewählt, um das Guthaben zu schonen |
| Mailgun | 100/Tag | EU-Region laut einer Quelle nur in bezahlten Plänen | eher nicht |
| Resend | 3000/Monat, 100/Tag | `eu-west-1` regelt nur, von wo versendet wird; die Kontodaten bleiben in den USA | bequem, aber schlecht für NFR-5 |

**Entscheid:** Brevo Free mit der eigenen Domain `sanktready.tsuhner.com`.

Einrichtung:
- [x] Brevo-Konto angelegt (22.11.2026). Den Auftragsverarbeitungsvertrag (DPA) von Brevo für den Runbook-Eintrag zu NFR-5 ablegen: erledigt (9.12.2026, Branch `cs1/dpa`; Anhang 3 der Terms, Version 1.10.2025). Danach in Brevo das Pixel ausgeschaltet, Logs 1 Monat, keine Vorschau (9.12.2026)
- [x] Domain `sanktready.tsuhner.com` in Brevo hinzufügen und die DNS-Einträge setzen, die Brevo vorgibt: Verifizierungs-TXT, DKIM und DMARC (`_dmarc.sanktready.tsuhner.com`, zu Beginn `p=none`)
- [x] Absender `noreply@sanktready.tsuhner.com`. Antwortadresse über `MAIL_REPLY_TO` (Postfach, das jemand liest), im Code vorbereitet; in Produktion bewusst leer (5.12.2026, Review CS 2 zu #48; Runbook und Threat Model, Abschnitt 6)
- [x] ~~**DNS-Falle:** Ein CNAME darf nicht neben anderen Einträgen auf demselben Namen stehen. Weil der Verifizierungs-TXT von Brevo direkt auf `sanktready.tsuhner.com` liegt, bekommt die App dort einen **A-Eintrag** (statische IP des Container Apps Environment), keinen CNAME. A und TXT vertragen sich. DKIM (`…._domainkey.sanktready…`), DMARC (`_dmarc.sanktready…`) und `asuid.sanktready…` liegen auf eigenen Namen.~~ Hinfällig: Die App läuft seit 28.11.2026 unter `sanktready.ch`, die alte Adresse ist abgeschaltet; die DNS-Einträge stehen im Runbook, Abschnitt «Eigene Domain» (29.11.2026).
- [x] Versand über die Brevo-API (HTTP) statt SMTP (`BrevoSender`, API-Key erstellt); der Schlüssel liegt nur als Secret in Azure und lokal in `.env` (nicht im Repo, NFR-5)
- [x] Abmelden-Link von Brevo abgefangen (Branch `cs1/mail-block`, 9.12.2026): Der Tick liest alle 10 Minuten die Sperrliste von Brevo und merkt sich pro Konto nur, seit wann die Adresse gesperrt ist (`users.mail_blocked_at`). Die Übersicht sagt es der Person, und «Receive e-mails again» gibt bei Brevo nur die eigene Adresse frei. Nur mit `MAIL_BACKEND=brevo` (Runbook, NFR-5, «Abmelden-Link»)
- [x] Testmail an ein echtes `@student.unisg.ch`-Postfach geschickt (22.11.2026): kam im Posteingang von HSG-Outlook an, nicht im Junk. Befehl: `uv run python -m app.services.email vorname.nachname@student.unisg.ch` (mit `MAIL_BACKEND=brevo` und Key in `.env`)

Zu beachten:
- **Absender:** Wir können nicht als `@student.unisg.ch` senden. Mit der eigenen Domain und DKIM/DMARC ist die Zustellung an HSG-Outlook deutlich besser als mit einer verifizierten Einzeladresse (z. B. Gmail).
- **HSG-Spamfilter:** geprüft am 22.11.2026, die Testmail landete im Posteingang.
- **Lokal:** alles über Mailpit, es geht nichts nach draussen.
- **Zuständigkeit:** Die E-Mails gehören zum Teil von CS 2, den Provider wählen wir gemeinsam. CS 1 baut nur das `EmailSender`-Interface und die Bestätigungs- und Reset-Mails.

## 8. Offene Punkte

Erledigt:
- ~~`types.py` aus Session 1~~: beschlossen; seit der Review von PR #2 mit `programme` statt `major` und dem neuen Feld `target_firms` (in Session 2 vorstellen)
- ~~Zeitzonen~~: aware UTC (Abschnitt 2). **An die BWL-Personen weitergeben**, bevor sie ihre Tests schreiben. Die Beispiele im Aufteilungsentwurf nutzen naive `datetime` und müssen auf UTC umgestellt werden.
- ~~Datum Session 2~~: Dienstag, 24.11.2026; die Pakete hängen nicht davon ab

- ~~Hosting~~: Variante B, Azure for Students, aktiviert durch CS 1
- ~~Mail~~: Brevo mit `sanktready.tsuhner.com`. **CS 2 informieren**, weil die E-Mails zu ihrem Teil gehören; sie bauen auf dem `EmailSender`-Interface auf.
- ~~Region~~: Poland Central statt Switzerland North (ADR-0004); die Azure Policy erlaubt nur fünf Regionen
- ~~Gratis-Kontingent Postgres B1ms~~: greift, im Portal bestätigt; Kostenregeln in Paket C

Beschlossen in Session 2 (24.11.2026, Protokoll `docs/session-2-decisions.md`):
- ~~`types.py` und `Criteria`~~: übernommen (`programme`, `target_firms`, mehrere `languages` und `programmes`, Filter `firm`); `find_partners` bekommt `scores` (FR-15). BWL 1 passt PR #1 an
- ~~FR-12 vs. Buchen kurz vor Beginn~~: Bei Buchungen weniger als 24 h vor Beginn gilt die Frist nicht, kein automatisches Storno
- ~~Regeln für Slots~~: bleiben wie in Paket D; Dauer neu je Format
- ~~Format pro Slot~~: beschlossen, genau ein Format pro Slot; Case Study genau 90 min, Technical mindestens 60, Personal Fit mindestens 30; das Profil verliert `formats` ganz
- ~~CV-Upload (#7)~~: `anthropic` ja, Claude über Amazon Bedrock in einer EU-Region (NFR-5), Budget 100 $; CS 2 richtet Bedrock ein
- ~~Sperrdauer~~: 120 Tage
- ~~Bachelor-Abkürzungen~~: bestätigt

Offen (Stand 25.11.2026, nachgeführt 09.12.2026):
- ~~**Sperre in der App**~~ (erledigt; die Mail «Sperre aufgehoben» gibt es, `tests/api/test_suspension_lifted.py`) (FR-28 bis FR-30, Branch `cs1/suspension`, 29.11.2026): `rules.suspended_students(db, now)` rechnet mit `status()` aus #12 auf den gespeicherten Punkten; gesperrte Personen können nicht buchen, nicht veröffentlichen und werden nicht gefunden. Gegenseitige No-Shows nach Option D, sobald Paket G Bewertungen speichert. **FR-29:** Der Tick-Job storniert die künftigen Buchungen einer gesperrten Person (`CancelReason.SUSPENSION`, keine Punkte), zieht ihre Slots zurück und schreibt beiden: der gesperrten Person mit dem Enddatum, der anderen ohne Grund («can no longer take part»). Die Absage im Kalender kommt mit #14 dazu (29.11.2026). **Offen:** die Mail «Sperre aufgehoben» macht CS 2 in Paket G.
- ~~**Tier-Einteilung der Firmen** (`domain/firms.py`): BWL 1 prüft noch (Stand 09.12.2026: im Code weiter als Annahme markiert).~~ Entscheid CS 1 (10.12.2026): Für den Launch gilt die Einteilung im Code als Annahme, im Code weiter so markiert; korrigiert BWL 1 sie später, ändert sich nur `domain/firms.py`.
- [ ] **Semester zählt von selbst weiter** (Branch `cs1/semester-term`, CS 1, 10.12.2026): Vorschlag von CS 2 auf #18, von CS 1 am 29.11.2026 angenommen und jetzt von CS 1 gebaut. Das Profil speichert das Semester wie eingegeben und das HSG-Semester dazu (`semester_term`, `domain/semester.py`); die App rechnet beim Lesen eins mehr pro Februar und August, 1 bis 20. Bestehende Profile zählen ab dem Tag der Migration, eine Registrierung ab ihrem Zeitpunkt, nicht ab der Bestätigung. Die Profilseite schickt das Semester nur, wenn es geändert wurde (Review CS 2 zu #88).
- ~~**Format pro Slot und FR-12-Frist:**~~ (erledigt mit #7, #1 und #11, gemergt 25. und 29.11.2026) in PR #8 gebaut (24.11.2026). BWL 1 passt die Tests in PR #1 an (`Slot.format`, kein `Profile.formats`, `scores`); BWL 2 baut die Regel für kurzfristige Buchungen in `setup_status` ein (`Booking.booked_at`); CS 2 nimmt `formats` aus dem CV-Upload (#7).
- ~~**Bedrock-Zugang als Secret in Azure** (CS 1), sobald CS 2 ihn hat.~~ Erledigt: Secret `aws-bedrock-token` in der Container App (`AWS_BEARER_TOKEN_BEDROCK`).
- ~~**Brevo-DPA** für den Runbook-Eintrag zu NFR-5 ablegen.~~ Erledigt (9.12.2026, Runbook unter NFR-5). Einwilligung pro Kontakt eingestellt (CS 1, 9.12.2026): Brevo anonymisiert Öffnungen damit, das Pixel bleibt (Punkt «Brevo-Statistik» unten); Klicks zählte Brevo nie. Logs 1 Monat und «Never store previews» eingestellt (CS 1, 9.12.2026), Datenschutzerklärung angepasst.
- ~~**Abmelden-Link nach dem Deploy prüfen** (Branch `cs1/mail-block`, CS 1): mit einer eigenen Adresse in einer Mail der App «Abmelden» klicken, nach höchstens 10 Minuten die Meldung in der Übersicht sehen, «Receive e-mails again» drücken, dann muss eine neue Mail ankommen (Runbook, NFR-5, «Abmelden-Link»).~~ Erledigt (CS 1, 11.12.2026): Meldung erschienen, nach der Freigabe keine Sperre mehr in der App und bei Brevo, die neue Mail kam an.
- **Videocall (ADR-0006):** ~~Zooms DPA ablegen und die Zertifizierung unter dem Data Privacy Framework prüfen~~ (erledigt 9.12.2026: DPA Version November 2024, Swiss-U.S. DPF aktiv bis zur Rezertifizierung am 19.12.2026; das DPA gilt laut Zooms DSGVO-Seite für alle Kunden über die Nutzungsbedingungen, auch für Entwickler); ~~Zählung der Minuten im Zoom-Dashboard nachsehen~~ (pro Person, laut Doku von Zoom; 9.12.2026); ~~nach dem Deploy ein Call länger als 30 Minuten auf `sanktready.ch`~~ (erledigt 11.12.2026: 36 Minuten mit zwei Personen, über den Ablauf des Tokens hinaus verbunden; ADR-0006).
- [x] **Brevo-Statistik ab 10.12.2026** (CS 1, Review CS 2 zu #81): `GET /v3/smtp/statistics/aggregatedReport` mit
  `startDate=2026-12-10` lesen. Die Öffnungen müssen 0 bleiben, solange zugestellt wird; sonst zählt Brevo trotz
  ausgeschaltetem Pixel (Runbook unter NFR-5, «Tracking»). **Gelesen am 10.12.2026: 1 zugestellte Mail, 1
  Öffnung.** Das passt zur API-Doku von Brevo: Ohne Einwilligung anonymisiert Brevo Öffnungen, zählt sie aber
  weiter in der Gesamtstatistik, und das Pixel bleibt in jeder Mail (weglassen nur im Enterprise-Plan). Die
  Datenschutzerklärung nennt das seit 10.12.2026 (Branch `cs1/brevo-opens`).
- [ ] **Zoom: Rezertifizierung unter dem DPF am 19.12.2026** (CS 1, Review CS 2 zu #81): danach auf
  `dataprivacyframework.gov` nachsehen, ob Zoom noch aktiv ist. Wenn nicht: Runbook (Videocall), ADR-0006 und
  Datenschutzerklärung anpassen.
- [x] **QR-Code mit Zähl-Link** (Branch `cs1/qr-count`, CS 1, 10.12.2026): Der QR-Code für die Infoscreens zeigt
  auf `/s/screen`, die App zählt die Aufrufe pro Tag (Runbook, «Betrieb»). Nach dem Deploy den QR-Code einmal
  scannen, dann muss die Zahl für den Tag 1 sein; erst danach das Bild an die Uni schicken. **Geprüft 11.12.2026:**
  nach einem Scan 1 für den Tag; Bild und PDF können an die Uni.
- [x] **Book a slot nach Person oder nach Zeit** (#101, Branch `cs1/find-by-time`, CS 1, 11.12.2026; gemergt mit #103 am 11.12.2026): Vorschlag
  von CS 2. Oben in den Ergebnissen «By person» / «By time»; nach Zeit alle passenden Slots nach Tag, mit der Person
  dazu. Die Wahl steht in der URL (`?view=time`), Standard bleibt «By person» wie bisher.
- [ ] **Offen aus #101: Standardansicht und Test mit 3 bis 5 Studierenden** (Review CS 2 zu #103, 11.12.2026): Ob
  «By person» oder «By time» Standard sein soll, und ob wir das vorher mit 3 bis 5 Studierenden testen. #103 baut nur
  den Umschalter und schliesst #101 darum nicht. Den Standard zu ändern ist eine Zeile in `find.tsx` (`view`).
- [x] **Navigation auf dem Handy unten** (Branch `cs1/mobile-tab-bar`, CS 1, 14.12.2026): Unter 640 px stehen
  Overview, Book a slot und Publish slots nicht mehr unter dem Logo, sondern in einer schwebenden Leiste unten, mit
  Icons und auf Glas wie «Trusted by». Toast, Speicher-Leiste im Profil und der Hero der Startseite bleiben darüber.
  Auf dem Laptop bleibt alles wie bisher. Solange ein Feld mit Tastatur den Fokus hat, ist die Leiste weg (Review CS 2
  zu #105: Chrome auf Android schob sie sonst über die Tastatur). Seit 17.12.2026 ohne Schatten (Branch
  `cs1/tab-bar-no-shadow`).
- [ ] **App für alle Universitäten öffnen** (#120, CS 1, ab 28.12.2026), in drei PRs:
  1. Branch `cs1/all-universities`: Registrierung mit den Adressen der Liste, Universität aus der Adresse, Stufe,
     Studiengang als Freitext mit Vorschlägen von HSG, ETH und UZH, Migration, Texte, Datenschutzerklärung.
  2. Suche: Filter nach Universität und Stufe, Text im Studiengang. Bis dahin filtert «Programmes» nur nach den
     Vorschlägen, ein getippter Studiengang lässt sich nicht filtern.
  3. CV-Upload und Antworten auf Einladungen für andere Universitäten. Bis dahin schlägt der CV nur Studiengänge der
     HSG vor, und ein «Abgelehnt» von einer anderen Universität wertet die App nicht aus.
- ~~**Merge-Reihenfolge auf `main`**~~ (Stand 25.11.2026; erledigt, alle gemergt, Stand 1.12.2026): erledigt #2, #3, #4 (über #9), #10, #6, #5. Danach, in dieser Reihenfolge:
  1. ~~#8 (Paket E mit Format pro Slot und FR-12)~~: gemergt (25.11.2026).
  2. #11 (BWL 2, `booking_rules`), **gemergt 29.11.2026**: von CS 1 freigegeben, aber vor Session 2 geschrieben. Nach #8 hat sie einen Konflikt in `domain/booking_rules.py` (Probe-Merge 25.11.2026) und braucht `Slot.format` und `Booking.booked_at` in den Tests sowie die Regel «keine Frist bei Buchungen weniger als 24 h vorher» in `setup_status`. Danach sollte sie die Ersatzlogik in `app/services/rules.py` ersetzen: `rules.setup_status` ruft seit dem Merge `booking_rules.setup_status` auf, die Ersatzlogik darunter läuft nicht mehr. Die Fristen kamen erst in #45 aus dem Modul statt aus einer Kopie (B4 im Protokoll). Eigen bleibt nur `REMIND_AT_LEAST` aus den Reviews von #14, im Tick (`jobs.py`) und auf der Seite des Setups (`api/setup.py`); Review von #45 durch CS 2.
  3. #7 (CV-Upload, CS 2), **gemergt 25.11.2026**: nach der Umstellung auf Bedrock und ohne `formats`.
  4. #1 (BWL 1, `matching`) und #12 (BWL 3, `ratings_blacklist`, damals noch Entwurf), **beide gemergt 29.11.2026**: beide mit Konflikten zu `main`, nach ihren Anpassungen an `domain/types.py`.
     - #1: Review 25.11.2026 (`docs/reviews/2026-11-25-pr1-matching.md`), Kommentar an BWL 1. Damals offen, umgesetzt: Format über `Slot.format`, `Criteria` von `main`, eigene `types.py` und `pytest.ini` raus, KI-Logs nicht mehr ignorieren.
     - #12: Review 25.11.2026 (`docs/reviews/2026-11-25-pr12-ratings.md`), Kommentar an BWL 3. Damals offen, umgesetzt: 120 Tage statt 4 Monate, eigene `types.py`, `.gitignore` und persönliche `CLAUDE.md` raus. Entschieden (CS 1): Bewerten ab Beginn der Session; der No-show-Punkt gilt ab Beginn des Slots, `point_from_rating(rating, booking)`.

## 9. Quellen

- Render: [Deploy for Free](https://render.com/docs/free) · [Regions](https://render.com/regions) · [Changelog: Updated workspace plans](https://render.com/changelog/updated-plans-for-render-workspaces) · [agentdeals: Render 2026](https://agentdeals.dev/vendor/render) · [bex.co: Bandbreiten-Kürzung April 2026](https://bex.co/blog/2026/07/09/render-april-2026-repricing-egress-cut-self-hosting-cost)
- Neon/Supabase: [Neon FAQ: pausiert Neon inaktive Projekte?](https://neon.com/faqs/does-neon-pause-inactive-projects) · [Neon vs. Supabase Free](https://neon.com/guides/neon-vs-supabase-free-plan) · [agentdeals: Neon 2026](https://agentdeals.dev/vendor/neon)
- Weitere Anbieter: [Snapdeploy: State of Free Hosting 2026](https://snapdeploy.dev/state-of-free-hosting)
- Azure: [Azure for Students 2026](https://creditforstartups.com/students/azure-for-students) · [Azure Free Tier 2026](https://agentdeals.dev/azure-free-tier-2026)
- Mail: [AhaSend: europäische Mail-Provider 2026](https://ahasend.com/blog/best-european-transactional-email-providers-2026-9-esps-compared) · [Resend: Regionen](https://resend.com/docs/dashboard/domains/regions) · [Resend: DSGVO](https://resend.com/security/gdpr)
- Design: [duna.com](https://duna.com/) · [libraries.dev](https://libraries.dev/)

Hinweis: Viele Angaben zu Gratis-Kontingenten stammen aus Vergleichsblogs von 2026. Vor der Einrichtung die offiziellen Preisseiten prüfen. Region, Verfügbarkeit von Container Apps und Postgres B1ms sowie dessen Gratis-Kontingent sind direkt im Abo geprüft; die Angaben zu Communication Services nicht.
