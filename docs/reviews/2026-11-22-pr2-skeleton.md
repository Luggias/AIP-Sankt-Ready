# Review PR #2: Grundgerüst (Paket A)

- **PR:** [Luggias/AIP-Sankt-Ready#2](https://github.com/Luggias/AIP-Sankt-Ready/pull/2), Branch `cs1/skeleton`
- **Datum:** 22.11.2026
- **Reviewer:** Thierry (CS 1) selbst und eine automatische Review mit Claude Code (`/code-review`, Stufe medium)
- **Umfang:** 62 Dateien, 10 787 Zeilen. Davon rund 8 000 Zeilen generierte Lock-Dateien
  (`package-lock.json`, `uv.lock`) und Gerüst (`alembic.ini`, shadcn-Komponenten, tsconfig).
  Von Hand gelesen wurden die rund 500 Zeilen, auf denen alles andere aufbaut: `domain/types.py`,
  die Models, der Schema-Test, CI und Konfiguration.

## Vorgehen

1. **Priorisieren statt alles lesen.** Erst `git diff --stat main...HEAD`, dann nach Risiko sortiert:
   Was später schwer zu ändern ist (Datenmodell, gemeinsame Typen) oder Sicherheit betrifft, wird
   genau gelesen. Generiertes wird übersprungen, das Frontend im Browser statt im Code geprüft.
2. **Automatische Review** über den ganzen Branch. Sie lieferte 10 Befunde mit konkretem
   Fehlerszenario: 4 wichtige, 6 kleinere.
3. **Eigene Review** der wichtigen Befunde an den genannten Stellen und eigene Punkte zum Datenmodell.
4. Fixes auf demselben Branch, jeder mit Test.

## Eigene Befunde (Thierry)

| # | Befund | Entscheid und Umsetzung |
|---|---|---|
| T1 | Das Profilfeld heisst `major`. Das passt nur zum Bachelor; Master-Studierende haben ein Programm, kein Major. | Umbenannt in **`programme`** (britische Schreibweise wie die Oberfläche) in `domain/types.py`, `matching.Criteria`, Model und Migration. Die Migration benennt die Spalte um, statt sie zu löschen und neu anzulegen, damit bestehende Daten erhalten bleiben. |
| T2 | Es fehlt ein Feld dafür, worauf man sich gerade vorbereitet. Es soll optional sein, im Onboarding ausfüllbar und filterbar. | Drei Varianten verglichen (Freitext, Firma + Runde, eigene Tabelle mit mehreren Zielen). **Entscheid:** eine Liste **`target_firms`** im Profil, mehrere Firmen möglich; Interview-Datum und Runde sind nicht nötig. Gespeichert wird **normalisiert** (`domain/firms.py`): Bekannte Firmen bekommen ihre kanonische Schreibweise (`"McK"`, `"mckinsey & company"` → `"McKinsey"`), unbekannte behalten die eigene Schreibweise. Verglichen wird über `firm_key()`, das Gross- und Kleinschreibung, Akzente, Satzzeichen und Rechtsform ignoriert. Filter für BWL 1: `Criteria.firm`. |
| T3 | Warum stehen die Postgres-Zugangsdaten im Klartext in `ci.yml` und `docker-compose.yml`? | Siehe unten. Kurz: Es sind Wegwerf-Werte für Datenbanken, die nur lokal bzw. nur während eines CI-Jobs existieren. Produktion nutzt ausschliesslich Azure-Secrets. Eine echte Lücke gab es trotzdem: Docker hat die Ports auf allen Netzwerkschnittstellen geöffnet. |

### Zu T3: Zugangsdaten in `ci.yml` und `docker-compose.yml`

- **CI:** Der Postgres-Service-Container existiert nur während eines Jobs auf dem GitHub-Runner und
  ist von aussen nicht erreichbar. Danach wird er gelöscht. Ein geheimes Passwort würde hier nichts schützen.
- **Lokal:** Gleiches gilt für die Datenbank in Docker auf dem eigenen Laptop. Sie enthält nur Testdaten (NFR-5).
- **Produktion:** Die Azure-Datenbank bekommt ein eigenes, zufälliges Passwort. Es steht nur als
  Container-App-Secret `DATABASE_URL` in Azure (Paket C), nie im Repo.
- **Gefundene Lücke:** `ports: "5433:5432"` öffnet den Port auf **allen** Netzwerkschnittstellen. Im
  selben WLAN (z. B. an der HSG) hätte jemand mit dem öffentlich bekannten Passwort auf die lokale
  Datenbank zugreifen können. **Fix:** Postgres und Mailpit sind jetzt an `127.0.0.1` gebunden.
- **Warum gitleaks nicht anschlägt:** Die Werte sind kurz und bewusst nicht zufällig (`sanktready`,
  `ci-only-not-a-real-secret`). gitleaks sucht nach echten Schlüsselformaten und Zeichenketten mit hoher Entropie.

## Befunde der automatischen Review

| # | Schwere | Befund | Status |
|---|---|---|---|
| R1 | wichtig | `secret_key` und `tick_secret` hatten den Default `"dev-only-not-secret"`. Fehlt auf Azure ein Secret, startet die App trotzdem, und jeder, der das öffentliche Repo kennt, kann `/internal/tick` auslösen. | **behoben** |
| R2 | wichtig | `ondelete="CASCADE"` auf Slots, Buchungen, Bewertungen und Punkten: Ein hart gelöschter Account oder Slot reisst Bewertungen (Widerspruch zu NFR-4) und Blacklist-Punkte mit. Wer Punkte hat, könnte den Account löschen und neu anfangen. | **behoben** |
| R3 | wichtig | `api.ts` setzte bei jedem Body `Content-Type: application/json`, auch bei `FormData`. Der CV-Upload (FR-19) wäre mit 422 gescheitert. Ausserdem gingen Header verloren, wenn ein `Headers`-Objekt übergeben wurde. | **behoben** |
| R4 | wichtig | `email` war nur als exakter String eindeutig. `Max@…` und `max@…` wären zwei Accounts geworden, ein Weg um die Blacklist herum. | **behoben** |
| R5 | klein | Landing-Page: «suspended for one semester», die Domain-Regel sagt 4 Monate (FR-28). | **behoben** |
| R6 | klein | SPA-Fallback: `POST /api/unbekannt` gibt 405 statt 404, `/api` ohne Schrägstrich liefert HTML. | **behoben** in Paket B (`cs1/auth`): eigene Route `/api/{path}` für alle Methoden, Test mit gebautem Frontend |
| R7 | klein | Absturz beim Start, wenn `static/index.html` existiert, `static/assets` aber nicht. | **behoben** in Paket B (`cs1/auth`): `/assets` wird nur eingehängt, wenn der Ordner existiert |
| R8 | klein | Der NFR-3-Test läuft nur auf SQLite, nicht auf Postgres. | **behoben** (der Lasttest mit 20 gleichzeitigen Buchungen folgt in Paket D) |
| R9 | klein | Devcontainer wartet nicht auf den Healthcheck von Postgres; `alembic upgrade` kann zu früh laufen. | **behoben** |
| R10 | klein | `created_at`/`updated_at` haben nur einen Python-Default, keinen `server_default`. | **behoben** |

### Wie die wichtigen Befunde behoben wurden

**R1: Secrets sind Pflicht.**
- `app/config.py`: `secret_key` und `tick_secret` ohne Default, Mindestlänge 16 Zeichen. Fehlt einer, bricht die App beim Start mit einer klaren Fehlermeldung ab.
- CI, Devcontainer und Tests (`tests/conftest.py`) setzen eigene Wegwerf-Werte.
- Test: `tests/test_config.py`.

**R2: Verlauf lässt sich nicht hart löschen.**
- Fremdschlüssel von Slots, Buchungen, Bewertungen und Punkten stehen jetzt auf `RESTRICT`. Die Datenbank verweigert das Löschen eines Accounts oder Slots, an dem Verlauf hängt.
- `CASCADE` bleibt nur dort, wo nichts Wichtiges verloren geht: Login-Sessions, Reset-Tokens, Profil, Setup einer Buchung.
- Slots werden ohnehin weich gelöscht (`deleted_at`, FR-4).
- Begründung in [ADR-0003](../adr/0003-no-hard-delete-of-history.md).
- Test: `test_user_with_history_cannot_be_hard_deleted`. In SQLite musste dafür `PRAGMA foreign_keys=ON` eingeschaltet werden, sonst prüft SQLite Fremdschlüssel gar nicht und der Test wäre grundlos grün gewesen.

**R3: API-Client.**
- Header werden über `new Headers(init.headers)` zusammengeführt.
- `Content-Type: application/json` wird nur bei String-Bodies gesetzt. Bei `FormData` setzt der Browser den Multipart-Typ samt Boundary selbst.

**R4: E-Mail in Kleinbuchstaben.**
- CHECK-Constraint `email = lower(email)` auf `users` und `pending_registrations`. Die Datenbank lehnt Grossbuchstaben ab, auch wenn der Code einmal das `.lower()` vergisst.
- Die Registrierung (Paket B) normalisiert die Adresse vor dem Speichern.
- Test: `test_email_must_be_stored_lower_case`.

**Migration:**
- `20261122_9989342a7e1f`: von Alembic erzeugt, dann von Hand angepasst.
  - Autogenerate hätte `major` gelöscht und `programme` leer neu angelegt; bestehende Daten wären verloren gegangen.
  - CHECK-Constraints erkennt Autogenerate nicht.
- Gegen Postgres geprüft: `upgrade`, `downgrade`, `upgrade`, dann `alembic check`.

**Debugging bei der Migration:** Das erste `downgrade` schlug fehl mit
`constraint "ck_users_ck_users_email_lower_case" does not exist`. Ursache: Die Naming Convention in
`app/db.py` setzt das Präfix `ck_<tabelle>_` automatisch, und beim Löschen wurde der schon vollständige
Name ein zweites Mal ergänzt. Lösung: Namen in `op.f(...)` einpacken, das markiert sie als endgültig.

### Wie die kleineren Befunde behoben wurden

**R5: Sperrdauer auf der Landing-Page.**
- Bei der Prüfung zeigte sich: Es war kein echter Widerspruch. FR-28 sagt «one semester (four months)».
  «One semester» war nur ungenau, weil ein Semester je nach Zeitpunkt unterschiedlich lang ist.
- Die Seite nennt jetzt die genaue Dauer: «suspended for four months».
- Offen bleibt für BWL 3 die Frage aus dem Aufteilungsentwurf: vier Kalendermonate oder 120 Tage?

**R8: Schema-Tests auch auf Postgres.**
- Jeder Test in `tests/db/test_schema.py` läuft zweimal: auf SQLite und auf dem Postgres-Schema, das
  die Alembic-Migrationen in der CI aufgebaut haben (`TEST_DATABASE_URL`).
- Damit prüfen die Tests den Partial Unique Index (NFR-3), die CHECKs und die Fremdschlüssel so,
  wie sie in Produktion existieren, nicht nur so, wie SQLAlchemy sie für SQLite nachbaut.
- Jeder Postgres-Test läuft in einer Transaktion, die am Ende zurückgerollt wird. Die Datenbank
  bleibt leer, auch wenn mehrere Tests sie nacheinander nutzen.
- Lokal geht das mit `TEST_DATABASE_URL=postgresql+psycopg://sanktready:sanktready@localhost:5433/sanktready uv run pytest tests/db`.

**R10: Standardwerte für Zeitstempel in der Datenbank.**
- `created_at`, `updated_at` und `agreed_at` bekommen in Postgres den Default `now()`
  (Migration `20261122_9a83627a515c`). Ein Seed-Skript mit reinem SQL funktioniert jetzt.
- In `migrations/env.py` ist `compare_server_default` eingeschaltet. `alembic check` in der CI meldet
  damit auch, wenn ein Default im Model und in der Migration auseinanderlaufen.
- Geprüft mit `upgrade`, `downgrade`, `upgrade`, `alembic check` und einem `INSERT` per `psql`.

## Folgen für das Team

- **`domain/types.py` hat sich geändert** (`major` → `programme`, neues Feld `target_firms`). Laut
  Kopfkommentar braucht das die Zustimmung der Gruppe. **In Session 2 vorstellen.**
  - `target_firms` hat einen Default. Bestehender Code, der `Profile(...)` ohne das Feld baut, läuft weiter.
  - BWL 1 bekommt mit `Criteria.firm` einen zusätzlichen, optionalen Filter.
- FR-3 nennt «major at HSG». Vorschlag für die Requirements: «programme at HSG (bachelor or master)»
  und ein neues optionales Feld «firms the student is preparing for».
- Wer lokal arbeitet, braucht jetzt `SECRET_KEY` und `TICK_SECRET` in `.env`
  (`cp .env.example .env` reicht).

## Review durch CS 2 (Lukas, 23.11.2026)

Gelesen: `domain/types.py`, die Models, `app/config.py`, die CI; das Frontend grob.

- Gut gelöst: Secrets ohne Default, `ON DELETE RESTRICT` (ADR-0003), Partial Unique Index für NFR-3,
  Schema-Tests auf SQLite und Postgres.
- Keine blockierenden Befunde. Approve, sobald die Gruppe die Änderungen an `domain/types.py` in Session 2
  bestätigt hat (`major` → `programme`, `target_firms`, Filter `firm` in `Criteria`).
- Folge für BWL 1: PR #1 baut noch auf `major` und einer eigenen Kopie von `types.py` auf und muss nach
  dem Merge auf `main` rebased werden.

## Gelernt

- Eine automatische Review findet viel, aber **sie kennt das Fachliche nicht**. Die beiden
  Datenmodell-Punkte (T1, T2) kamen nur aus der eigenen Review.
- Viele Befunde waren keine Fehler im heutigen Code, sondern **Fallen für später** (R3 erst beim
  CV-Upload, R2 erst beim Löschen eines Accounts). Gerade die lohnen sich früh, weil sie dann noch billig sind.
- Ein Test gegen SQLite kann grün sein, obwohl die Regel gar nicht geprüft wird (Fremdschlüssel ohne `PRAGMA`).
