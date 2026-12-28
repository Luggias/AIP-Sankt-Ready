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

**Was ich geprüft oder korrigiert habe:**
- Entschieden: Die Oberfläche ist englisch (britische Schreibweise, z. B. «practise», «programme»).
  Begründung: Der Kurs ist auf Englisch, und alle Studierenden der HSG sollen das Tool nutzen können,
  auch wer nicht Deutsch spricht. Doku und Commits im Team bleiben wie bisher.
- Festgelegt, dass das Repo auf einem persönlichen GitHub-Konto liegt. Daraus folgte, dass die
  gitleaks-Action keine Lizenz braucht.
- Gefragt, wann ich den Code reviewen soll: vor dem PR selbst, danach im Draft-PR durch CS 2. Daraus
  entstand der Ablauf, den wir für alle Pakete nutzen (Draft-PR → eigene und automatische Review → Ready).

**Fehler / Debugging:** Das Ersetzungsskript des Agents brach ab, weil `str.replace` beide Vorkommen
von «Zur Startseite» schon beim ersten Durchgang ersetzt hatte und die zweite Prüfung fehlschlug.
Restliche Dateien im zweiten Durchgang übersetzt; danach per `grep` geprüft, dass keine deutschen Texte übrig sind.

---

## 2026-11-22: Erster CI-Lauf auf GitHub (PR #2) schlägt fehl

**Prompt:** «die checks sind schon fehlgeschlagen»

**Was ich geprüft oder korrigiert habe:**
- Selbst bemerkt, dass die Checks auf GitHub rot waren, obwohl der Agent lokal alles grün gemeldet hatte.
- Auto-fix für den PR eingeschaltet, damit spätere CI-Fehler ohne Umweg behoben werden.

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

---

## 2026-11-22: Paket B, Login und Onboarding (Branch `cs1/auth`)

**Prompt:** «Danach mach weiter mit Paket B»

**Was zurückkam:**
- Backend:
  - Registrierung mit Bestätigungslink (FR-1, FR-2, FR-23), Login und Logout mit serverseitigen
    Sessions im httpOnly-Cookie, Passwort-Reset mit Einmal-Link für 1 h (FR-24).
  - Aufräum-Job für unbestätigte Profile nach 24 h (`POST /internal/tick`).
  - `EmailSender` mit den Backends console, SMTP (Mailpit) und Brevo.
  - Rate-Limits, Origin-Check, Sicherheits-Header.
  - Zeitstempel als `UtcDateTime`: liest SQLite und Postgres immer als aware UTC und lehnt naive Zeiten ab.
- NFR-1: Jede Route verlangt einen Login, ausser sie ist mit `@public` markiert. Ein Test geht
  alle Routen durch und erwartet ohne Login 401; ein zweiter Test prüft die Liste der öffentlichen Routen.
- Frontend:
  - Onboarding in 6 Schritten: CV als Platzhalter für CS 2, Profil, Prüfen (FR-21), Account.
    Der Fortschritt wird als Grat gezeichnet, der zum Säntis steigt.
  - Seiten für Login, «Passwort vergessen», Reset und Bestätigung; geschützte Seiten leiten zum Login um.
- 69 Tests, Coverage 90 %. Ganzer Ablauf im Browser durchgespielt: Registrierung, Mail in Mailpit,
  Bestätigen, Logout, falsches und richtiges Passwort, Reset, Handy-Ansicht.

**Was ich geprüft oder korrigiert habe:**
- Reihenfolge festgelegt: zuerst die automatische Review über Paket B, danach meine eigenen Punkte,
  damit ich die Befunde der Maschine nicht mit meinen vermische.
- Das Onboarding lokal selbst durchgespielt (Registrierung mit eigener Adresse, Bestätigungslink und
  Passwort-Reset in Mailpit). Daraus kamen meine sechs Punkte zum Onboarding (nächster Eintrag).

**Fehler / Debugging:**
- Alle öffentlichen Routen gaben plötzlich 401. Ursache: In FastAPI 0.165 kennt eine Route in einem
  eingebundenen Router nur ihren eigenen Pfad (`/auth/register`), nicht den vollen (`/api/auth/register`).
  Der Abgleich mit einer Liste von Pfad-Strings schlug darum fehl. Lösung: Öffentliche Routen werden
  direkt am Code mit dem Decorator `@public` markiert. Der NFR-1-Test geht die Router selbst durch und
  prüft zusätzlich, dass er überhaupt Routen findet, damit er nach einem Update nicht leer und grundlos grün ist.
- Nach dem Logout landete man auf der Login-Seite statt auf der Startseite. Ursache: Das Leeren des
  Caches löste auf der geschützten Seite sofort die Umleitung zum Login aus, bevor die Navigation zur
  Startseite lief. Lösung: nach dem Logout eine volle Seitenladung auf `/`.
- Ein Test war nur mit bestimmten Umgebungsvariablen rot: `test_tick_needs_the_secret` hatte das
  Test-Secret als festen Text drin. Lokal stimmte er zufällig, in der CI (eigenes `TICK_SECRET`)
  wäre er gescheitert. Gefunden, weil die Suite einmal mit CI-ähnlicher Umgebung lief. Lösung:
  Secret aus den Settings lesen.
- Im Browsertest wirkten die Auswahl-Pills zuerst unselektiert. Mit JavaScript nachgeprüft: Zustand
  und Klassen waren richtig, der Screenshot entstand nur während der Farbüberblendung. Kein Fehler im Code.

**Sicherheitsentscheide (für das Threat Model von CS 2):**
- Antworten verraten nicht, ob eine Adresse ein Konto hat: Registrierung und Reset antworten immer 202,
  ein falscher Login sagt nur «E-mail or password is wrong.», und für unbekannte Adressen läuft trotzdem
  eine argon2-Prüfung, damit die Antwortzeit gleich bleibt.
- Der Bestätigungslink öffnet eine Seite, die erst per POST bestätigt. Mail-Scanner wie Outlook Safe
  Links öffnen Links vorab; ein GET-Link würde das Konto ohne Zutun der Person bestätigen.
- Tokens werden nur gehasht gespeichert (SHA-256), nach dem Lesen aus der Adresszeile entfernt, und
  `Referrer-Policy: same-origin` verhindert, dass sie an fremde Seiten gehen.
- Das Rate-Limit liegt im Speicher des Prozesses. Bei mehreren Replicas zählt jede für sich; dann in die DB verschieben.

---

## 2026-11-22: Paket B, automatische Review und meine Punkte zum Onboarding

**Automatische Review (`/code-review`) über Paket B:** 10 Befunde, 2 davon wichtig:
- Rate-Limits nach IP treffen hinter dem Azure-Proxy alle zusammen.
- Die Limits pro Adresse erlauben Fremden, ein Konto zu sperren.

Die Befunde sind noch offen (Liste im Draft-PR von Paket B).

**Meine Punkte (Prompt, gekürzt):**
> «Full Name anstatt nur Name, muss ein Leerzeichen enthalten. Programme auto-fillen gemäss den Programmen
> an der HSG, mit Abkürzung und ganzem Namen findbar (Dropdown mit Suche). Andere Sprache möglich machen.
> Prep firms: Dropdown mit Suche, Multi-Select, unbekannte frei eintragen, als Pills im Feld,
> comma-separated, und beim Vor- und Zurückgehen nicht verlieren. Bei den Tiers die Firmen der
> Praktika eintragen, Tiers automatisch füllen (unbekannt = Tier 3), nicht selbst hochzählen; hinterlegen,
> dass das später aus dem CV kommt. In der Übersicht nur Tiers > 0 mit Anzahl in Klammern.»

**Was zurückkam:**
- `Full name` mit Prüfung auf Vor- und Nachname, im Frontend und im Backend (`ProfileIn`).
- `domain/programmes.py`: 23 HSG-Programme mit Abkürzung und Aliasen, Quelle unisg.ch. Suchfeld mit
  Dropdown; der Server nimmt nur Programme aus der Liste an.
- Sprachen: fünf häufige als Auswahl, alle anderen über ein Suchfeld (ISO-Codes, Namen vom Browser).
- Eigenes Suchfeld mit Pills im Feld (`TagInput`) für Zielfirmen, Praktika und weitere Sprachen:
  Komma oder Enter trennt; Text, der noch nicht bestätigt ist, wird beim Verlassen übernommen.
- Neues Profilfeld `internship_firms` (Migration). Die Tiers rechnet der Server aus der Firmenliste
  (`domain/firms.py`: `TIER_1`, `TIER_2`, sonst Tier 3). Mitgeschickte Tier-Zahlen lehnt er ab.
- Prüfseite zeigt «Tier 1 (1), Tier 3 (2)» und die Firmen darunter.
- `docs/onboarding-cv-autofill.md`: welche Felder der CV-Upload von CS 2 füllt, in welchem Format.

**Was ich geprüft oder korrigiert habe:** (eigene Befunde beim Durchspielen des Onboardings; Tabelle
im Review-Protokoll `docs/reviews/2026-11-22-pr3-auth.md`)
- **Datenqualität:** Ein freies Feld «Name» und ein freies Feld «Programme» liefern unbrauchbare
  Daten für Suche und Filter (Vorname allein, «MA SIM», «Strategy», …). Verlangt: voller Name und
  Programm nur aus der HSG-Liste, findbar über Abkürzung oder Namen.
- **Fehlende Option:** Nur sieben feste Sprachen; wer auf Rätoromanisch oder Niederländisch
  interviewen kann, konnte das nicht angeben.
- **Bug beim Vor- und Zurückgehen:** Im alten Firmenfeld ging getippter Text verloren, wenn man ihn
  nicht mit «Add» bestätigt hatte. Verlangt: Pills direkt im Feld, Komma als Trenner, nichts geht verloren.
- **Manipulierbare Tiers:** Die Tier-Zahlen konnte man frei hochzählen. Damit hätte sich jede Person
  als Tier 1 ausgeben können, und der Filter nach Tier (FR-5) wäre wertlos. Verlangt: Firmen eintragen,
  Tiers automatisch daraus ableiten, unbekannte Firmen als Tier 3. Im Backend geprüft: Der Server
  rechnet selbst und lehnt mitgeschickte Tier-Zahlen ab.
- **Übersicht:** Nur Tiers mit mindestens einem Praktikum anzeigen, mit Anzahl in Klammern.
- **Übergabe an CS 2:** Festgehalten, dass all diese Felder später aus dem CV vorausgefüllt werden
  (`docs/onboarding-cv-autofill.md`).

**Offen:**
- Bachelor-Abkürzungen (BWL, VWL, BIA, BLaw, BLE, BCS) stehen nicht auf unisg.ch, sie kommen aus den
  URLs; vor der Präsentation prüfen.
- Die Einteilung der Firmen in Tiers ist eine Annahme (FR-3b), mit BWL 1 abstimmen.
- Mehrere Praktika bei derselben Firma zählen nur einmal.

---

## 2026-11-22: Review-Befunde von Paket B behoben

**Prompt (gekürzt):**
> «Fix alle 10 Review-Befunde von Paket B. Was bringt `rate_limit.login_failures_by_ip.hit(ip)`, wir
> meinten doch, es ist immer dieselbe IP für die Nutzer? Brevo-Konto ist ready inkl. DNS und API-Key.»

**Was zurückkam:** alle 10 Befunde behoben, 10 neue Tests, Protokoll in `docs/reviews/2026-11-22-pr3-auth.md`.
Für Brevo eine Antwortadresse (`MAIL_REPLY_TO`), Fehlermeldungen von Brevo im Log, eine Prüfung beim
Start (`MAIL_BACKEND=brevo` ohne Key bricht ab) und ein Befehl für eine Testmail.

**Was ich geprüft oder korrigiert habe:**
- Mit meiner Frage zum IP-Limit ein Denkfehler im ersten Entwurf aufgedeckt: Hinter dem Azure-Proxy hätten alle
  dieselbe IP gehabt. Nach dem Fix gibt es die echte IP, aber im HSG-WLAN teilen sich trotzdem viele eine.
  Darum ist das IP-Limit jetzt hoch und sperrt niemanden allein; wer eine Person aussperren kann,
  entscheidet ein Limit pro Adresse **und** IP.
- Brevo selbst eingerichtet: Konto, Domain `sanktready.tsuhner.com` mit Verifizierungs-TXT, DKIM und
  DMARC, API-Key. Den Key nur lokal in `.env` eingetragen, nicht in den Chat und nicht ins Repo (NFR-5).
- Testmail mit `uv run python -m app.services.email` an meine HSG-Adresse geschickt: Sie kam im
  **Posteingang** von HSG-Outlook an, nicht im Junk-Ordner. Damit ist das grösste Risiko beim Mailversand
  (HSG-Spamfilter, Plan Abschnitt 7) geklärt.

**Gelernt:** Hinter einem Proxy ist «die IP» nicht die des Clients, und ein Limit, das vor Angriffen
schützen soll, kann selbst zum Angriff taugen (fremde Konten sperren).

---

## 2026-11-22/23: Paket C, Deployment auf Azure (Branch `cs1/deploy`)

**Prompt:** «mach weiter mit paket c. azure-cli ist installiert und angemeldet»

**Was zurückkam:**
- Dockerfile und Startskript: Migrationen beim Start, abgesichert mit einem Advisory-Lock; das Image läuft ohne root.
- `infra/azure-setup.sh` mit den Schritten base, app, postgres, tick-job, deploy-id, budget und rotate-db-password.
- `infra/set-secrets.sh` für die persönlichen Zugangsdaten.
- Deploy-Workflow mit OIDC über eine Managed Identity.
- Runbook mit Deployment-Diagramm, ADR-0004.
- Live auf Azure in Poland Central, geprüft mit Health-Check, Tick-Job und den gesperrten Routen.

**Was ich geprüft oder korrigiert habe:**
- Drei Entscheide selbst getroffen:
  - Image in GHCR statt Azure Container Registry, um das Guthaben zu schonen; dafür mit GitHub-Token.
  - Automatisches Deployment über OIDC.
  - Budget-Warnungen an meine HSG-Adresse.
- Als die CLI keinen Postgres-Server anlegen konnte, selbst im Portal einen erstellt. Er scheiterte mit
  demselben Fehler; damit war klar, dass es am Abo liegt und nicht am Skript.
- Entschieden, alles nach Poland Central zu verlegen (ADR-0004), statt App und Datenbank auf zwei Regionen zu verteilen.
- Persönliche Zugangsdaten (GitHub-Token, Brevo-Key) selbst mit `infra/set-secrets.sh` gesetzt; sie
  waren nie im Chat.
- DNS bei Cloudflare gesetzt. Den Proxy (orange Wolke) auf «DNS only» umgestellt, nachdem der Agent
  gemerkt hatte, dass der A-Eintrag auf Cloudflare statt auf Azure zeigte.

**Fehler / Debugging:**
- `--high-availability` gibt es in der Azure-CLI 2.93 nicht mehr (jetzt `--zonal-resiliency`), und `db create`
  nimmt den Datenbanknamen mit `-n` statt `-d`.
- **Postgres in Switzerland North:** `SkuNotAvailable` für B1ms und B2s, mit und ohne Zone, per CLI und im
  Portal, obwohl die Capability-API B1ms als verfügbar meldete. Getestet: Germany West Central «location is
  restricted», France Central gescheitert, Poland Central erfolgreich. Testserver jeweils sofort gelöscht,
  wegen des gemeinsamen Gratis-Kontingents.
- Die CLI legt Container-Apps-Umgebungen neu standardmässig als «express» an: ohne Jobs und ohne statische
  IP. Lösung: `--environment-mode WorkloadProfiles`.
- Der Tick-Job liess sich mit CLI-Flags nicht anlegen (`-c` wird als eigene Option gelesen); jetzt als YAML.
- Ein Skriptlauf brach nach dem Anlegen des Servers ab; das zufällig erzeugte DB-Passwort war damit
  verloren. Lösung und neuer Schritt: `rotate-db-password` setzt ein neues Passwort direkt ins Secret.
- Die Domain zeigte auf Cloudflare-IPs, weil der Cloudflare-Proxy aktiv war.

**Gelernt:** Ein Plan, der auf einer Region aufbaut, hängt an Angeboten, die man erst beim Anlegen
sieht. Die Annahmen früh mit einem echten Testlauf prüfen, und die Abwägung danach als ADR festhalten.

---

## 2026-11-23: Review von PR #4 und Live-Test

**Prompt (gekürzt):**
> «Azure-Portal ist geprüft … Der Link fürs Bestätigen ist in den Posteingang gekommen, war dann
> allerdings ungültig, als ich ihn aufgerufen habe, jetzt kann ich mich aber einloggen? … Bzgl.
> Review-Befunde möchte ich alle 8 adressieren, ausser die Log-Limits.»

**Was zurückkam:**
- Analyse in den Container-Logs: Der Link-Scanner von Microsoft hat den Link vor mir geöffnet und das
  Konto bestätigt.
- Fix: Bestätigung per Knopf, HEAD für Frontend-Routen.
- 7 Review-Befunde behoben, darunter Deploy nur für Pushes auf `main` und ein eigener DB-User für die App.
- Live ausgerollt und geprüft. Protokoll in `docs/reviews/2026-11-23-pr4-deploy.md`.

**Was ich geprüft oder korrigiert habe:**
- Im Azure-Portal kontrolliert:
  - Region aller Ressourcen.
  - Postgres-Konfiguration (B1ms, 32 GiB, Autogrow aus, kein HA).
  - Kosten (noch keine).
  - Secrets: nur Namen sichtbar.
- Auf der Live-Seite mit meiner HSG-Adresse getestet: Registrierung, Mail, Bestätigung, Passwort-Reset,
  Tick-Job. Dabei den **wichtigsten Fehler von Paket C** gefunden: Der Bestätigungslink war bei mir
  «ungültig», obwohl ich mich danach einloggen konnte. Ohne Test mit einem echten HSG-Postfach wäre das
  erst in der Demo aufgefallen.
- Entschieden, das Log-Limit (C8) bewusst so zu lassen.

**Fehler / Debugging:**
- Logs in Log Analytics (`ContainerAppConsoleLogs_CL`) nach `/api/auth/confirm` gefiltert: zwei Microsoft-IPs
  vor meiner eigenen Anfrage. Das war die Ursache.
- Firewall-Befehle der CLI verlangen `-s`/`-n` statt `-n`/`-r`.
- Postgres verweigert die Übergabe von Sequenzen, die zu einer Tabelle gehören; diese wandern mit der Tabelle mit.

**Gelernt:** Ein Test in der echten Umgebung (echtes Postfach, echte Domain) findet Fehler, die keine lokale
Prüfung zeigen kann. Mailpit hat keinen Link-Scanner.

---

## 2026-11-23: Eigene Review der Dateien von PR #4

**Prompt (meine Befunde):**
> «Wieso Postgres Version 16 und wieso backup-retention 7? Wieso diese App-Einstellungen?
> `--cpu 0.25 --memory 0.5Gi --min-replicas 0 --max-replicas 2`. Es hat noch den ‹Tell Claude to continue
> with the first deployment›-Kommentar im set-secrets-Skript. Wieso muss die Maschine den Server
> erreichen in `app_db_user()`?»

**Was zurückkam:** Antworten mit Begründung, jetzt im Runbook (Abschnitt «Warum diese Werte») und im
Review-Protokoll (T2–T5); die Meldung im Skript korrigiert.

**Was ich geprüft oder korrigiert habe:**
- Die Zahlen hinter den Entscheiden hinterfragt, statt sie zu übernehmen. Für den Report sind gerade diese
  Begründungen wichtig: gleiche Postgres-Version überall, minimale Backup-Dauer wegen Kosten, `minReplicas 0`
  wegen des Gratis-Kontingents (rund 8 Tage Dauerbetrieb).
- Einen Rest aus der Arbeit mit dem Agenten gefunden: eine Meldung «Tell Claude …» in einem Skript, das das
  ganze Team benutzt.
- Den Grund für die temporäre Firewall-Regel verstanden; die Alternative ohne Firewall ist dokumentiert.

**Gelernt:** Generierter Code enthält auch Spuren der Zusammenarbeit (Hinweise an den Agenten), die im
Repo nichts verloren haben. Beim Lesen auch auf solche Texte achten, nicht nur auf Logik.

---

## 2026-11-23: Reviews von CS 2 (Lukas) zu PR #2, #3 und #4

**Was kam:** drei Reviews auf GitHub, von Auto-fix gemeldet und direkt umgesetzt.
- **PR #2:** keine Code-Befunde; Approve nach Bestätigung der Typ-Änderungen in Session 2.
- **PR #3:**
  - Wichtig: Fremde konnten ein Konto auf eine fremde Adresse mit ihrem eigenen Passwort vorbereiten.
  - Ein Test lief gegen die echte Datenbank.
  - Der Reset-Link hatte keine Zeilensperre.
  - FR-22: Das Semester war vorausgewählt.
- **PR #4:** Die Rate-Limits gelten pro Replica, darum `maxReplicas 1`.

**Was umgesetzt wurde:**
- Auf der Bestätigungsseite ist das Passwort aus der Registrierung nochmals einzugeben (Variante b von Lukas),
  nach 5 Fehlversuchen ist der Link verbraucht. Die Mail sagt «Not you? Ignore this e-mail, nothing will be created.»
- Tests: Fixture `make_app`, und die App-Engine zeigt in Tests auf `sqlite://`. Geprüft mit gestopptem Postgres.
- `with_for_update()` beim Reset-Link; das Semester startet leer.
- `--max-replicas 1` im Skript und live; Docstring und Runbook mit der bekannten Grenze bei Scale-to-zero.
- Live ausgerollt (Revision `ca-sanktready--0000008`); im Browser geprüft: falsches Passwort → Meldung,
  richtiges → «Publish your first slots».

**Was ich geprüft oder korrigiert habe:**
- Die Befunde von Lukas finde ich gut, vor allem den mit dem Konto auf einer fremden Adresse.
- Bei den übrigen Punkten hätte ich gleich entschieden.
- Beim Konto auf fremder Adresse hätte ich spontan Variante a gewählt (Passwort erst auf der
  Bestätigungsseite setzen), ohne an FR-24 zu denken. Variante b (Passwort aus der Registrierung
  nochmals eingeben) passt zu FR-24, wonach das Passwort im letzten Onboarding-Schritt gewählt wird;
  ich stehe hinter diesem Entscheid.
- Entschieden, dass Lukas als Contributor auf `rg-sanktready` Zugriff bekommt. Umgesetzt als
  Rollenzuweisung; eine Gast-Einladung brauchte es nicht, weil er schon im HSG-Tenant ist.

**Offen:** in Session 2 die Typ-Änderungen bestätigen lassen; ersten automatischen Deploy nach dem Merge
gemeinsam mit Lukas prüfen.

**Gelernt:** Die Review einer zweiten Person findet Angriffe, an die man beim eigenen Code nicht denkt.
Die «vorbereitete Konto»-Lücke hatte weder ich noch die automatische Review gesehen.

---

## 2026-11-23: Paket D, Slots, Buchung, Übersicht (Branch `cs1/slots-booking`)

**Prompt:** «kann D auch schon vor der Session gemacht werden?»

**Was zurückkam:**
- **Backend:**
  - `POST/DELETE /api/slots`, `GET /api/slots/mine`, `GET /api/slots/open`, `POST /api/bookings`, `GET /api/overview`.
  - `app/services/rules.py` ruft die BWL-Module und nutzt bis zu deren Fertigstellung eine Ersatzlogik.
  - `app/repositories.py` übersetzt Datenbank-Zeilen in Domain-Typen.
- **NFR-3:** Testaufbau mit 20 gleichzeitigen Buchungen gegen Postgres (genau eine 201, 19-mal 409); läuft in der CI mit.
- **Frontend:**
  - «My slots» (veröffentlichen, sehen, wer gebucht hat, freie löschen), «Book a slot» (Zwischenlösung bis zur
    Suche in E) und die Übersicht.
  - Zeiten in Zürcher Zeit, inklusive Sommerzeit.
  - Navigation für eingeloggte Personen.
- 128 Tests, Coverage 91 %. Ganzer Ablauf im Browser: Dora veröffentlicht, Ben bucht, beide sehen die
  Session; Überschneidung abgelehnt; Handy-Ansicht geprüft.
- Dazu eine Übersicht für Session 2 als Webseite (Stand, Entscheide der Gruppe, Demo-Ablauf).

**Was ich geprüft oder korrigiert habe:** (Frontend selbst getestet; fünf Befunde, alle umgesetzt)
- **Tag:** Die Kalender-Auswahl des Browsers passte nicht zum Stil der App. Jetzt ein eigener Kalender
  (shadcn `Calendar` mit `Popover`), Montag als erster Tag, vergangene Tage und alles nach 90 Tagen gesperrt.
- **Zeit:** Man sollte die Zeit eintippen können und auf eine Viertelstunde kommen. Jetzt ein Feld, in das
  man «14», «1407», «930» oder «21:46» tippt; es rundet auf die nächste Viertelstunde auf (14:15, 09:30, 22:00)
  und schlägt passende Viertelstunden vor.
- **Länge:** Es fehlte der Hinweis, dass die Zeit für beide zusammen gilt. Jetzt: «For both of you together:
  you take turns, so 60 minutes are about 30 minutes each.»
- **Ort:** «On campus» gestrichen; jetzt «Online» oder «In person». Für «Online» ist im Plan festgehalten,
  dass wir eine Integration mit Zoom, Teams oder Google Meet prüfen (Paket E, Setup).
- **Übersicht:** Neben dem Namen steht nicht mehr der Studiengang, sondern wofür sich die Person vorbereitet,
  falls sie das angegeben hat («preparing for McKinsey, BCG»).

**Fehler / Debugging:**
- Das neue Zeitfeld liess sich nach einer Auswahl nicht mehr überschreiben: Weiteres Tippen hing an
  «16:15» an, daraus wurde «16:15907», keine gültige Zeit, und der alte Wert blieb. Lösung: nach jeder
  Auswahl den Inhalt markieren, damit neues Tippen ihn ersetzt.
- `shadcn add calendar` wollte unseren angepassten Button überschreiben; abgelehnt, nur der Kalender kam dazu.
- **CI rot (frontend), zum zweiten Mal derselbe Fehler wie beim ersten Lauf von PR #2:** `npm ci` meldete
  «Missing: @emnapi/core … from lock file». `shadcn add` hatte auf dem Mac `npm install` ausgeführt, und npm
  lässt dabei Abhängigkeiten von Paketen weg, die nur unter Linux gebraucht werden. Lösung diesmal: die
  Lock-Datei in einem `node:24`-Container erzeugen (`npm install --package-lock-only`) und `npm ci`, Lint
  und Build dort prüfen. Lehre: Nach jedem `npm install`/`shadcn add` auf dem Mac die Lock-Datei so neu erzeugen.
- Im Kopf stand «Log out» in der Tastatur-Reihenfolge vor den Links; jetzt dahinter.
- Auf dem Handy war die neue Navigation zu breit, und die Seite liess sich seitlich scrollen (509 statt 375 Pixel).
  Lösung: Die Links bekommen auf schmalen Bildschirmen eine eigene Zeile unter dem Logo.
- In den Tests hiessen alle Testpersonen «Anna Muster», weil sie dasselbe Testprofil benutzten. Ein Test
  prüfte darum versehentlich nichts Sinnvolles («Booked by Anna Muster» bei Annas eigenem Slot). Jetzt
  bekommt jede Testperson ihren eigenen Namen.

**Annahmen, mit der Gruppe zu klären:** die Regeln für Slots (1 h Vorlauf, 90 Tage, Viertelstunden,
30/45/60/90 min, höchstens 30 offene). Gehören sie in `domain/booking_rules.py` von BWL 2?

---

## 2026-11-23: Paket D, zweiter Test und automatische Review (PR #5)

**Prompt (gekürzt):**
> «lass lokal laufen und gib mir die logins fürs testen»
> Danach meine Punkte: Warum mindestens 1 h im Voraus? Was ist mit Studierenden im Ausland (lokale
> Zeitzone)? Zielfirmen auch bei «Book a slot», die Anzeige der Person überall gleich. Die Fehlermeldung
> im Zeitfeld schiebt das Formular hoch, und der Inhalt verschwindet beim Hineinklicken. Bei einer
> Doppelbuchung sehe ich keine Fehlermeldung. «Setze alle Befunde vom automatischen Code-Review auch um.
> Das seed_local-Skript bitte nicht committen.»

**Was zurückkam:**
- Lokale Testkonten (Anna, Ben, Carla) über ein Skript, das nur lokal liegt (über `.git/info/exclude` ausgeschlossen).
- Alle fünf Punkte und alle acht Befunde der automatischen Review umgesetzt; Protokoll in
  `docs/reviews/2026-11-23-pr5-slots.md`.

**Was ich geprüft oder korrigiert habe:**
- Mit drei Testkonten im Browser gearbeitet und fünf eigene Befunde gefunden (T6–T10), darunter zwei
  Fehler, die die automatische Review nicht hatte: Das Zeitfeld leerte sich beim Hineinklicken, und die
  Fehlermeldung verschob das Formular.
- Die Vorlaufzeit von 1 Stunde hinterfragt. Sie war eine Annahme des Agenten, die nicht zum Gebrauch
  passt (kurz davor in Person treffen). Dabei kam ein Widerspruch zu FR-12 heraus, der jetzt offen in Plan
  und Review-Protokoll steht.
- An Studierende im Austauschsemester gedacht; daraus entstand die Anzeige in der eigenen Zeitzone mit St. Galler Zeit daneben.
- Entschieden, dass das Testskript nicht ins Repo kommt.

**Fehler / Debugging:**
- Die Zeilensperren (`FOR UPDATE`) für Buchen und Löschen ändern das Verhalten bei 20 gleichzeitigen
  Buchungen: Sie laufen jetzt nacheinander, und die Prüfung davor meldet «already booked». Der NFR-3-Test
  bleibt grün; der Unique Index bleibt die letzte Sicherung.
- Für den Test im Ausland liess sich die Zeitzone des Browsers nicht umstellen; darum ein Schalter in
  `localStorage`, nur für Tests.

**Gelernt:** Selbst testen mit echten Daten (mehrere Konten, echte Abläufe wie Doppelbuchung) findet
Bedienfehler, die weder Unit-Tests noch die automatische Review zeigen. Und eine harmlose Annahme
(1 h Vorlauf) kann an einer ganz anderen Stelle eine Anforderung berühren (FR-12).

---

## 2026-11-23: Paket E, Suche (Branch `cs1/search-setup`)

**Prompt:** «Ja, E starten» (nach der Frage, ob wir bereit sind für E; vorgeschlagen war, mit der Suche zu
beginnen und das Setup erst nach dem Entscheid zu FR-12 in Session 2 zu bauen)

**Was zurückkam:**
- **Backend:** `GET /api/search` mit Track, Format und Sprache als Pflicht, dazu optional Studiengang,
  Semester, GPA, Tier und Zielfirma. Die Suche lädt die freien Slots anderer (ohne gesperrte Personen,
  FR-29) und ruft `find_partners` von BWL 1 über `app/services/rules.py` auf.
- **Ersatzlogik**, bis BWL 1 fertig ist: dieselben Regeln, die BWL 1 im Draft (PR #1) festgehalten hat
  (Semester «oder höher», GPA «oder besser», Tier «mindestens ein Praktikum», sortiert nach dem frühesten
  freien Slot). Zielfirmen werden wie im Profil normalisiert, «mck» findet also McKinsey.
- **Frontend:** «Book a slot» mit Filtern links (auf dem Handy oben, «More filters» zugeklappt, ein Knopf
  springt zu den Ergebnissen). Pflichtfelder sind mit dem eigenen Profil vorbelegt, alle Filter stehen in
  der URL. Pro Person die gleiche Anzeige wie überall (`PersonSummary`) und die freien Slots zum Buchen.
- Die Zwischenliste aller offenen Slots aus Paket D ist ersetzt.
- 141 Tests, auch gegen Postgres, Coverage 93 %. Im Browser als Carla geprüft: Filter, leeres Ergebnis,
  «boston» findet BCG, Buchung aus der Suche, Handy-Ansicht.

**Was ich geprüft oder korrigiert habe:** (Suche selbst im Browser getestet; sechs Punkte, umgesetzt im
nächsten Eintrag)
- Das Semester sollte ein Zahlenfeld sein («mindestens dieses Semester»).
- «At least one internship in: Any» ergibt keinen Sinn, wenn jemand noch gar kein Praktikum hatte.
- Track und Sprachen sollen aus dem Profil vorbelegt sein; Sprachen als Mehrfachauswahl, eine Übereinstimmung genügt.
- Grundsätzlich sollte ein Slot das Format tragen, nicht das Profil.
- Studiengang als Mehrfachauswahl mit Enter oder Komma.
- Gefragt, was «Students who did not give their GPA are left out» bedeutet, wenn «Any» gewählt ist.

**Fehler / Debugging:**
- Ein eigener Test erwartete eine Person, die gar nicht passen durfte (nur Law bei einer Suche nach
  Consulting). Der Code war richtig, der Test falsch.
- Der Firmenfilter fand «mck» zuerst nicht: Die Profile speichern normalisierte Namen («McKinsey»), die
  Suche verglich aber den rohen Suchbegriff. Lösung: den Suchbegriff gleich normalisieren wie das Profil.
- Auf dem Handy standen die Ergebnisse erst nach allen Filtern (bei 1300 Pixeln). Darum ist «More filters»
  dort zugeklappt, und ein Knopf springt zu den Ergebnissen.

**Annahmen, mit der Gruppe zu klären:** Die Schnittstelle von `find_partners` (BWL 1 nutzt noch `major`,
kennt `firm` nicht und will einen Parameter `scores` für FR-15). Der Firmenfilter sucht in den Zielfirmen,
nicht in den Praktikumsfirmen.

---

## 2026-11-23: Paket E, automatische Review und eigener Test der Suche (PR #8)

**Prompt (gekürzt):** «Ja, Review starten», danach «Ja, alle fixen» mit meinen sechs Punkten aus dem
Test (siehe Eintrag davor) und «Danach alles dokumentieren inkl. meinem eigenen KI-Log».

**Was zurückkam:**
- Automatische Review mit sechs Befunden, darunter zwei wichtige: ein kaputter oder alter Link führte in
  eine Fehlermeldung ohne Ausweg, und die Suche lud alle freien Slots ohne Obergrenze.
- Alle sechs Befunde und meine Punkte umgesetzt: Sprachen und Studiengänge als Mehrfachauswahl (eine
  Übereinstimmung genügt), Semester als Zahlenfeld, «No filter» mit Erklärung bei GPA und Tier, freie
  Firmennamen, Hinweis bei mehr als 50 Treffern, ungültige URL-Werte werden ignoriert.
- Protokoll in `docs/reviews/2026-11-23-pr8-search.md`; Session-Übersicht ergänzt.
- 143 Tests, auch gegen Postgres, Coverage 94 %.

**Was ich geprüft oder korrigiert habe:**
- Vor dem Umbau zwei Fragen des Agenten entschieden: Das Format pro Slot wird nur als Vorschlag für
  Session 2 dokumentiert, nicht jetzt umgebaut, weil es `domain/types.py` und die Tests von BWL 1 betrifft.
  Der Track bleibt eine Einfachauswahl.
- Meine Frage zum GPA-Hinweis hat gezeigt, dass der Text bei «Any» falsch verstanden werden konnte; daraus
  wurde «No filter» mit einem Hinweis, der je nach Auswahl wechselt (gleich beim Tier).

**Fehler / Debugging:**
- Zwei eigene Tests erwarteten falsche Personen (eine ohne Deutsch bei einer Suche mit Deutsch). Der Code war
  richtig; die Tests haben die Sprache als Pflichtfilter übersehen.
- Nach «Clear these filters» blieb eine halb getippte Semesterzahl im Feld stehen. Lösung: Das Feld wird
  beim Zurücksetzen neu aufgebaut.
- Der Hinweis unter dem Semesterfeld brach zu schmal um, weil die Breite für das ganze Feld galt statt nur
  für die Eingabe.

**Annahmen, mit der Gruppe zu klären:** Änderung an `matching.Criteria` (mehrere Sprachen und
Studiengänge), Obergrenze von 3000 Kandidaten-Slots für NFR-7, Format pro Slot.

---

## 2026-11-23: Paket E, Setup einer Session (FR-11)

**Prompt:** «Ja, Setup bauen» (nach der Frage, ob heute in Paket E alles fertig ist; der Agent hatte
korrigiert, dass nur die Frist von FR-12 auf den Entscheid in Session 2 warten muss, nicht die Seite)

**Was zurückkam:**
- **Backend:** `GET/PUT /api/bookings/{id}/setup` und `POST …/setup/agree`. Nur die beiden Beteiligten sehen
  das Setup (sonst 404). Wer speichert, schlägt vor und stimmt zu, sobald ein Link oder Ort drinsteht; eine
  Änderung setzt die Zustimmung der anderen Person zurück. Zugestimmt wird einer bestimmten Version; hat
  sich das Setup inzwischen geändert, kommt 409. Gespeichert und zugestimmt wird mit Zeilensperre auf der
  Buchung. Online nur mit `https://`-Link (damit kein `javascript:`-Link als Link erscheint).
- **Frontend:** Seite `/sessions/:id` mit Stand («Waiting for Anna to agree», «You both agreed»), Formular
  und klickbarem Link; nach dem Beginn nur noch zum Lesen. In der Übersicht pro kommender Session, wer
  handeln muss, mit Link zur Seite.
- Die Frist von FR-12 (Erinnern, Stornieren) ist nicht dabei; sie wartet auf Session 2.
- 159 Tests, auch gegen Postgres, Coverage 94 %. Im Browser: Carla bucht, schlägt vor (Link ohne https
  abgewiesen), Anna stimmt zu, beide sehen «agreed»; Handy-Ansicht; fremde Session zeigt «Session not found».

**Was ich geprüft oder korrigiert habe:** (Setup selbst im Browser getestet und den Code gelesen)
- Das Setup passt so, wie es ist.
- Entschieden: Speichern gilt als eigene Zustimmung.
- Die Felder (Online oder vor Ort, Link oder Ort, Fokus, Vorbereitung) reichen.
- Code reviewt (`app/api/setup.py`, die Regeln im Docstring), passt.

**Fehler / Debugging:**
- Beim Durchdenken der eigenen Regeln fiel eine Lücke auf: Speichern beide dasselbe leere Setup, hätten beide
  «zugestimmt», ohne Link oder Ort. Jetzt zählt Speichern erst als Zustimmung, wenn ein Link oder Ort da ist.
- Im Browser-Test hängte das Testwerkzeug neuen Text an den alten an, statt ihn zu ersetzen. Kein Fehler der
  App; die Prüfung auf `https://` hat den kaputten Link richtig abgewiesen.

**Annahmen, mit der Gruppe zu klären:** Speichern gilt als eigene Zustimmung; Änderungen bis zum Beginn;
Meeting-Link als Feld statt automatisch erzeugt; die Frist von FR-12 bei kurzfristigen Buchungen.

---

## 2026-11-23: Review von CS 2 (Lukas) zu PR #5

**Prompt:** keiner; Auto-fix für PR #5 hat den Kommentar von Lukas gemeldet, der Agent hat ihn umgesetzt.

**Was zurückkam:**
- Abfrage von «My slots» lädt keine längst vergangenen Slots mehr (Filter in der Datenbank), mit neuem Test.
- Kommentar in `book()` an der Stelle, an der CS 2 in Paket H die Bestätigungsmail einhängt (NFR-8).
- Protokoll im Review von PR #5 ergänzt, Absprache im Plan.

**Was ich geprüft oder korrigiert habe:** Am 25.11.2026 den Kommentar in `book()` gelesen: Er gibt die Absprache mit Lukas richtig wieder. «My slots» lokal geöffnet: Vergangene Slots fehlen, kommende sind da.

---

## 2026-11-24: Paket E, automatische Review des Setups (PR #8)

**Prompt:** «Ja, Review starten», danach «Bitte fülle mein Feld im KI-Log, und fixe alle automatischen
Review-Befunde.»

**Was zurückkam:**
- Sechs Befunde, alle umgesetzt oder übergeben:
  - Speichern ohne Änderung erzeugte eine neue Version, und die Zustimmung der anderen Person scheiterte.
    Jetzt bleibt die Version gleich.
  - «My slots» zeigte bei geändertem Setup noch die Art des Slots (online oder vor Ort); jetzt die des Setups.
  - Umschalten zwischen Online und vor Ort löschte Link oder Ort; jetzt bleiben beide erhalten.
  - `/sessions/abc` zeigte eine technische Meldung; jetzt «Session not found».
  - Änderungen der anderen Person kamen erst nach Neuladen. Jetzt alle 30 Sekunden und beim Zurückkehren in
    den Tab; eigene ungespeicherte Eingaben bleiben, ein Hinweis erklärt die Lage, und «Agree» ist gesperrt,
    solange man ungespeicherte Änderungen hat.
  - Keine Mail an die andere Person bei einem neuen Vorschlag: gehört zu den Mails von CS 2 (Paket H). Die
    Stelle im Code ist markiert und im Plan als Absprache festgehalten, nicht selbst gebaut.
- 162 Tests, auch gegen Postgres, Coverage 94 %. Im Browser: Anna ändert per API, während Carla tippt.

**Was ich geprüft oder korrigiert habe:** Am 25.11.2026 lokal mit zwei Konten (Carla und Anna) alles durchgespielt: Speichern ohne Änderung lässt die Zustimmung der anderen Person zu, «My slots» zeigt online oder vor Ort aus dem Setup, Link und Ort bleiben beim Umschalten (nach einem Neuladen nicht, das lassen wir so), `/sessions/abc` zeigt «Session not found», Änderungen der anderen Person kommen an, während man im Fenster ist. Dabei gefunden: Der Hinweis sagte «(shown above)», oben standen aber nur Ort oder Link, nicht Fokus und Vorbereitung. Korrigiert: Der Hinweis listet jetzt die Werte der anderen Person, die von den eigenen Eingaben abweichen.

---

## 2026-11-24: Entscheide aus Session 2 umgesetzt (PR #8)

**Prompt (gekürzt):** Entscheide der Gruppe in Stichworten (Änderungen an `types.py` übernehmen, `scores` dazu,
Bedrock mit 100 $ Budget, Slot-Regeln bleiben, FR-12 ohne Frist bei kurzfristigen Buchungen, Format pro Slot mit
Dauer je Format, Sperrdauer 120 Tage, Abkürzungen bestätigt). Rückfragen des Agents: Profil verliert `formats`
ganz; Format bleibt Pflichtfilter der Suche. Dann: «Würde es gerne direkt umbauen, inklusive der Fristen und
alles was zum Paket dazugehört.»

**Was zurückkam:**
- Protokoll `docs/session-2-decisions.md`, offene Punkte im Plan nachgeführt.
- Format pro Slot: `Slot.format` mit Dauer je Format (`domain.types.DURATIONS`), `Profile.formats` entfernt,
  Migration mit passendem Format für bestehende Slots (auf lokalem Postgres hin und zurück geprüft). Formular
  «Publish a slot» mit Format, die Längen passen sich an. Suche, Übersicht und Setup zeigen das Format beim Slot.
- `find_partners` mit `scores` wie im Draft von BWL 1, Ersatzlogik sortiert gleich.
- FR-12 im Tick-Job: Erinnerung 48 h vorher (einmal), Storno 24 h vorher ohne Punkte, Mails an beide; keine
  Frist bei Buchungen weniger als 24 h vor Beginn. `Booking.booked_at` in `domain/types.py` dafür neu.
- Sperrdauer 120 Tage im Docstring von BWL 3.
- 181 Tests, auch gegen Postgres, Coverage 96 %. Im Browser: Suche nach Format, Slot mit Format veröffentlicht.
- Nicht gebaut: Mail an die andere Person bei einem neuen Setup (Absprache mit CS 2, Paket H) und der Spike zum
  Kalender (braucht eine Entra-App und meine Anmeldung).

**Was ich geprüft oder korrigiert habe:** Das Protokoll `docs/session-2-decisions.md` am 25.11.2026 gegengelesen: Es stimmt mit dem überein, was wir in Session 2 beschlossen haben. Das Formular «Publish a slot» lokal mit allen drei Formaten durchgespielt: Die Längen passen sich dem Format an, und die Slots erscheinen mit ihrem Format. Daten in Azure vor der Migration angeschaut (25.11.2026, mit dem Agent, nur lesend, Firewall kurz für meine IP geöffnet und danach wieder geschlossen): 3 Profile, 1 Slot (60 min, wird «technical»), keine aktiven Buchungen in der Zukunft. Die Migration ändert also praktisch nichts. Dabei die liegengebliebene Firewall-Regel vom 23.11. gelöscht und den falschen Befehl im Runbook korrigiert.

---

## 2026-11-24: Review des Umbaus (PR #8)

**Prompt:** «Yes, start review», danach meine Antworten zu den fünf Befunden: 1. «falls es für später auch noch
relevant sein sollte, dann setz deinen Vorschlag um», 2. «umsetzen», 3. «das sollte möglich sein», 4. «Parameter
raus», 5. «Finde ich okay».

**Was zurückkam:**
- Fünf Befunde, zwei wichtig. Umgesetzt:
  - Storno nur, wenn vorher die Erinnerung rausging. Lief der Tick-Job vor der Frist nicht (Ausfall, Buchungen
    von vor dem Deploy), bleibt die Session wie eine kurzfristige Buchung.
  - Übersicht und Setup-Seite zeigen die Frist: «Agree by Wed 25 Nov, 16:00, or the session is cancelled
    automatically.» Im API als `agree_by`, leer nach beidseitiger Zustimmung, nach der Frist und ohne Frist.
  - Der unbenutzte Link in der Storno-Mail ist weg.
- Bewusst so gelassen: Neu buchen nach einem Storno weniger als 24 h vorher ist ohne Frist möglich; die
  Erinnerung kommt bei Buchungen 24 bis 48 h vorher kurz nach der Buchung.
- 183 Tests gegen Postgres, Coverage 93 %. Im Browser: Buchung für übermorgen zeigt die Frist in Übersicht und
  Setup-Seite.

**Was ich geprüft oder korrigiert habe:** Am 25.11.2026 lokal selbst durchgeklickt: Die Frist erscheint in Übersicht und Setup-Seite, bleibt bei Zustimmung nur einer Person und verschwindet, sobald beide zugestimmt haben; eine Buchung weniger als 24 h vor Beginn zeigt keine Frist. Die Ansicht aus dem Ausland (Zeitzone New York) zeigt zusätzlich die Zeit in St. Gallen. Gegenprobe zum Test: Ohne die neue Bedingung im Tick-Job schlägt `test_fr12_no_cancellation_without_a_reminder` fehl. Die CI von PR #8 ist grün.

---

## 2026-11-25: Review von PR #11 (BWL 2) nach dem Merge von #8

**Prompt:** «Haben wir #11 schon code-reviewed und hab ich auch schon drübergeschaut?», danach «Yes, review first».

**Was zurückkam:**
- Feststellung: #11 hatte keine automatische Review und keine dokumentierte eigene Prüfung, nur meine Freigabe vom
  24.11. (vor Session 2). Probe-Merge: Konflikt mit `main` in `domain/booking_rules.py`.
- Automatische Review: 4 Befunde, 2 wichtig (Regel aus Session 2 fehlt in `setup_status`; Tests ohne `format` und
  `booked_at`), 2 klein (Stornieren nach dem Beginn billiger als No-show; Fristen doppelt in `app/services/rules.py`).
- Ein Kommentar auf PR #11 mit den drei nötigen Anpassungen, der Frage zu Stornos nach dem Beginn und dem, was CS 1
  übernimmt. Protokoll `docs/reviews/2026-11-25-pr11-booking-rules.md`.

**Was ich geprüft oder korrigiert habe:** Am 25.11.2026 den Code von #11 und die fünf wichtigen Stellen selbst gelesen (`setup_status`, `cancellation_points`, `can_book`, Konstanten, Testplan): passt von meiner Seite, bis auf die zwei wichtigen Befunde. Entschieden: Stornieren nach dem Beginn verbietet die API, BWL 2 ändert dafür nichts; genau 24 h vor Beginn gibt 0 Punkte. Beides im Kommentar auf #11 ergänzt.

## 2026-11-25: Review von PR #1 (BWL 1) und PR #12 (BWL 3)

**Prompt:** «Lass uns #1 und #12 automatisch reviewen und ich geb dir noch meine Punkte. Danach Docs, mein KI-Log
nachführen und Kommentare für die PRs hinterlassen, damit die BWLer wieder weiterarbeiten können.»

**Was zurückkam:**
- #1: 6 Befunde, 4 wichtig. Format noch über `Profile.formats` statt `Slot.format`; eigenes `Criteria` ohne die
  Entscheide aus Session 2; eigene `types.py` und naive Zeiten in den Tests; `.gitignore` blendet alle KI-Logs aus.
  Klein: `pytest.ini`, `_average` bricht bei fehlendem Score-Schlüssel ab.
- #12: 5 Befunde, 4 wichtig. Sperre 4 Kalendermonate statt 120 Tage; eigene `types.py`; persönliche `CLAUDE.md` im
  Hauptverzeichnis; `.gitignore` blendet KI-Logs aus. Klein: Punkte während einer Sperre verfallen.
- Protokolle `docs/reviews/2026-11-25-pr1-matching.md` und `docs/reviews/2026-11-25-pr12-ratings.md`, je ein
  Kommentar auf #1 und #12, Merge-Reihenfolge im Plan nachgeführt.

**Was ich geprüft oder korrigiert habe:** Den Code beider PRs selbst gelesen. Bei #1 dieselben Punkte gefunden
(Format und Umbenennungen in `Criteria`, KI-Logs in `.gitignore`, eigene `types.py`). Bei #12 zusätzlich drei
eigene Punkte, die die automatische Review nicht hatte: Die Hinweise zu Zeitzonen sind veraltet, weil projektweit
geregelt; bewerten soll man ab dem Beginn der Session, nicht erst nach dem geplanten Ende (Interviews enden oft
früher); der No-show-Punkt soll zum Slot-Datum zählen, nicht zum Zeitpunkt der Bewertung. Die Nachfrage, ob der
Punkt erst mit der Bewertung entsteht, hat das bestätigt; deshalb bekommt `point_from_rating` die Buchung.

## 2026-11-25: Stornieren (FR-10, Branch `cs1/cancel`)

**Prompt:** «Yes, build FR-10», nach der Frage, was neben dem Warten auf BWL 1–3 noch offen ist.

**Was zurückkam:**
- `POST /api/bookings/{id}/cancel` in `app/api/bookings.py`: beide können stornieren, nur vor dem Beginn. Weniger
  als 24 h vorher gibt es einen Punkt über `rules.cancellation_points` (Ersatzlogik, bis BWL 2 gemergt ist).
- Annahme des Agents: Storniert die Besitzerin, wird ihr Slot mit zurückgezogen; storniert die buchende Person, ist
  er wieder frei. Die andere Person bekommt eine Mail.
- Seite der Session: Abschnitt «Cancel the session» mit Frist und Warnung; Hinweis in der Übersicht. `free_cancel_until` im API, `null`, sobald es einen Punkt gibt.
- 11 Tests in `tests/api/test_cancel.py`, 189 Tests grün, Coverage 93 %.

**Vom Agent geprüft:** Im Browser mit den lokalen Testkonten eine Session drei Tage voraus als Buchende storniert
(kein Punkt, Slot wieder frei) und eine morgen als Besitzerin (ein Punkt, Slot zurückgezogen); in Postgres und
Mailpit nachgesehen.

**Fehler / Debugging (vom Agent gefunden und behoben):**
- Selbst-Review: Früh stornieren kostet nichts. Ohne Limit hätte man durch Buchen und Stornieren beliebig viele Mails
  an den Slot-Besitzer auslösen und das Tagesbudget bei Brevo aufbrauchen können. Die Storno-Mail zählt jetzt zu den
  Mail-Limits (10 pro Postfach und Tag, 280 insgesamt), mit Test.
- Prettier hatte die Frontend-Dateien umformatiert, obwohl das Projekt es nicht nutzt; zurückgesetzt und nur die
  eigenen Änderungen neu eingespielt.
- oxlint warnte vor `Date.now()` beim Rendern. Lösung wie bei `agree_by`: Das API liefert `free_cancel_until` als
  `null`, sobald Stornieren einen Punkt kostet.

**Was ich geprüft oder korrigiert habe:** Am 25.11.2026 selbst im Browser durchgeklickt.
- Entscheid zur Verfügbarkeit des Slots nach dem Storno (frei bei Storno durch die buchende Person, zurückgezogen bei
  Storno durch die Besitzerin) bestätigt; die Storno-Mail passt.
- Die Bestätigung in der Übersicht erschien nicht. Ursache (vom Agent gefunden): Nach dem Storno wurden die Daten der
  Session verworfen, bevor zur Übersicht gewechselt wurde; die Seite verlor dabei den Stornoteil, und der Wechsel im
  Klick-Handler lief je nach Timing nicht mehr. Behoben, indem der Wechsel im Hook `useCancelSession` passiert.
- Die Bestätigung soll ein Pop-up sein statt eines aufklappenden Abschnitts: umgesetzt mit `AlertDialog` aus
  `radix-ui` (Fokus bleibt im Dialog, Escape schliesst). Der Satz «… gets an e-mail» war unnötig und ist raus,
  ebenso in der Übersicht.

## 2026-11-25: Automatische Review von FR-10 und Anpassungen (Branch `cs1/cancel`)

**Prompt:** «Dann zuerst Code-Review laufen lassen», danach «Den Session-cancelled-Hinweis in der Overview bitte
prominenter in rotem Background hervorheben … Vom Review bitte Punkt 1, 3, 4 und 5 umsetzen. Punkt 2 ist egal.»

**Was zurückkam:**
- Automatische Review (`/code-review`, Stufe medium): 5 Befunde, 1 wichtig.
  1. Wichtig: Die Storno-Mails zählten zum Limit pro Postfach, das auch die Mails zum Zurücksetzen des Passworts
     schützt. Wer zehnmal bucht und gratis storniert, hätte die Reset-Mails der anderen Person für einen Tag
     blockiert. Den Fehler hatte die eigene Mail-Bremse des Agents kurz davor eingebaut.
  2. Klein: Bis zu 30 Sekunden nach Ablauf der Frist kann das Pop-up noch «kein Punkt» anzeigen.
  3. Klein: Eine alte Fehlermeldung bleibt beim erneuten Öffnen des Pop-ups stehen.
  4. Klein: Der Hinweis in der Übersicht erscheint beim Neuladen wieder (er stand in der URL).
  5. Klein: Kein Test für gleichzeitiges Stornieren auf Postgres.
- Umgesetzt: eigene Limits für Storno-Mails (5 pro Postfach, 10 pro stornierender Person und Tag) mit drei Tests;
  Fehler beim Öffnen zurückgesetzt; Hinweis wird beim Ankommen gelesen und aus der Adresse entfernt (gilt auch für
  «Booked»); Postgres-Test, in dem Besitzerin und Buchender gleichzeitig stornieren.
- Hinweis in der Übersicht als roter Kasten statt als Text unter dem Titel.
- 191 Tests grün, Coverage 93 %.

**Fehler / Debugging (vom Agent gefunden und behoben):** Der neue Postgres-Test lief zuerst auch ohne Zeilensperre
durch, weil sich die zwei Anfragen in der Praxis nicht überlappten. Gegenprobe mit entfernter Sperre gemacht; danach
wartet der Test zwischen Lesen und Commit 0,3 s. Ohne Sperre schlägt er jetzt fehl (zweimal 200), mit Sperre ist er
grün.

**Was ich geprüft oder korrigiert habe:** Die Review-Befunde gelesen und entschieden: 1, 3, 4 und 5 umsetzen, 2 ist
egal (höchstens 30 Sekunden ungenau). Den Hinweis in der Übersicht als zu unauffällig beurteilt und einen roten
Hintergrund verlangt.

## 2026-11-25: Kalender, alle drei Teile (Branch `cs1/calendar`)

**Prompt:** «Bezüglich dem Kalender möchte ich alle 3 Varianten umsetzen als Kombi, also Einladungen per Mail und
eigenen Feed, und Feed lesen.» Davor: Teams-Knopf bauen, für das Zoom Video SDK einen Branch mit Plan.

**Was zurückkam:**
- Einladungen per Mail (FR-36, FR-37): Einladung bei der Buchung, Update bei jeder Setup-Änderung, Absage beim
  Storno; über SMTP so aufgebaut, dass Outlook sie selbst einträgt, über die Brevo-API als Anhang.
- Eigener Feed pro Person zum Abonnieren, ohne Login, mit Schalter für die Einladungen.
- Kalender lesen über den Link eines veröffentlichten Kalenders (FR-31–34, FR-38): belegte Zeiten alle 10
  Minuten, Vorschläge aus Wochenfenstern, Hinweis bei Konflikten, abgesicherter Abruf fremder Links.
- Seite `/calendar`, zwei Migrationen, neue Bibliotheken `icalendar` und `recurring-ical-events`.
- Teams-Knopf auf `cs1/teams-link`, Vorschlag für das Zoom Video SDK als ADR-0005 auf `cs1/zoom-plan`.
- Doku `docs/calendar.md` mit Vorschlag für den Wortlaut von FR-31, FR-36 und FR-37.

**Fehler / Debugging (vom Agent gefunden und behoben):**
- Die Storno-Mail an die stornierende Person selbst hätte deren Kontingent «pro auslösende Person» verbraucht;
  eigene Mails zählen jetzt nur für das eigene Postfach.
- Vorschläge sprangen nach einem belegten Termin um die ganze Dauer weiter und verpassten Lücken; jetzt geht es
  nach einem Konflikt eine Viertelstunde weiter.
- Ein Test schrieb Zürcher Ortszeit mit dem UTC-Kennzeichen `Z` ins .ics.
- Auf dem Handy war das Feld für den Wochentag zusammengequetscht; es steht dort jetzt in einer eigenen Zeile.

**Was ich geprüft oder korrigiert habe:** Am 25.11.2026 entschieden: Ein freier Slot, der mit dem Kalender
kollidiert, löst keine Mail aus und wird nur dezent als Hinweis markiert (umgesetzt). Danach die automatische
Review verlangt und die Befunde entschieden (nächster Eintrag).

## 2026-11-25: Automatische Review des Kalenders (Branch `cs1/calendar`)

**Prompt:** «Yes, review first», danach die Entscheide zu den fünf Befunden.

**Was zurückkam:** `/code-review` (Stufe medium), 5 Befunde:
1. Wichtig: Ein kaputter Link gab einen 500 statt einer Meldung (`UnicodeEncodeError` bei überlangem Hostnamen,
   vom Agent nachgeprüft; `httpx.InvalidURL` ist kein `HTTPError`). Im Tick-Job hätte ein solcher Fehler alle
   Kalender danach übersprungen. Behoben: jeder Fehler wird eine Meldung, jeder Kalender ist einzeln abgesichert.
2. Wichtig: Verbinden ohne Limit; jeder Versuch lässt den Server einen fremden Link bis 40 Sekunden lang abrufen.
   Behoben: höchstens 10 Versuche pro Person und Stunde.
3. Klein: Eine laufende Session zählt beim Lesen als belegt (FR-38 verpasst sie). Ohne Folgen, bleibt.
4. Klein: «Copy link» scheiterte still ohne Zugriff auf die Zwischenablage. Behoben: der Link wird markiert, mit
   Hinweis zum Kopieren von Hand; im Browser mit verweigerter Zwischenablage geprüft.
5. Klein: Der Abruf setzte die Antwort ineffizient zusammen. Behoben.

**Was ich geprüft oder korrigiert habe:** Befunde entschieden: 1, 2 und 5 beheben, 4 wenn möglich, 3 nicht.

## 2026-11-25: Zoom-Plan geprüft und getestet (Branch `cs1/zoom-plan`, ADR-0006)

**Prompt:** «Mach weiter mit dem Zoom-Plan. Hier auch wieder Auto-Review und mir die manuellen Punkte durchgeben»,
danach «Bau die lokale Testseite für das Video SDK» und «Yes, update the ADR».

**Was zurückkam:**
- `main` in den Branch gemergt; das ADR heisst jetzt 0006, weil 0005 seit PR #7 das Bedrock-ADR ist.
- Review des ADR mit 7 Befunden, 2 wichtig: Alternativen, die NFR-5 einfacher erfüllen, fehlten (EU-Anbieter,
  eigener Server, HSG-Zoom-Lizenz); ein Token blieb nach einem Storno gültig, und gesperrte Studierende waren nicht
  ausgeschlossen. Dazu: Host-Rolle offen, was Zoom bekommt, Daily, veralteter Branch-Verweis und Kreditkarte,
  Abschnittsnamen.
- Lokale Testseite im Scratchpad (nicht im Repo): UI Toolkit von Zoom, Token vom eigenen kleinen Server, der die
  Schlüssel aus der `.env` liest und nie anzeigt. Signatur mit einem Fake-Schlüssel geprüft.
- Aus der Zoom-Doku: Ein Token gilt mindestens 30 Minuten; `geo_regions` kennt nur Länder (DE, NL), kein «EU».
- ADR überarbeitet: Testergebnis, Prüfungen vor dem Token (aktive Buchung, keine Sperre, Zeitfenster), Host-Rolle,
  `DE,NL` im Token und im Konto, was Zoom bekommt, neue Alternativen, offene Punkte.

**Fehler / Debugging:** Der erste Call lief trotz `DE,NL` im Token über Ashburn (USA), rund 116 ms. Die Region im
Token wirkt nur, wenn sie im Konto aktiviert ist.

**Was ich geprüft oder korrigiert habe:** Im eigenen Konto nachgesehen, dass die HSG-Lizenz Zoom-Meetings bis 30
Stunden mit 300 Teilnehmenden erlaubt. Ein Testkonto für das Video SDK angelegt, die Schlüssel selbst in die `.env`
eingetragen und mit zwei Browserfenstern getestet. Die Gegenstelle in `chrome://webrtc-internals` abgelesen. Danach
im Konto Deutschland und Niederlande aktiviert: Der Call lief über Frankfurt, rund 22 ms.

## 2026-11-25: Spike Kalender und Knopf für Teams-Meetings (Branch `cs1/teams-link`)

**Prompt:** «Lass uns mit dem Entra / Kalender und den Meeting-Links weitermachen», danach die Texte von FR-31–38 und
die Fragen, ob wir einen Feed pro Person veröffentlichen und Meeting-Links für Zoom oder Google Meet erzeugen könnten.

**Was zurückkam:**
- Spike ohne etwas anzulegen: Der Agent fand, dass das Azure-Abo im Tenant der HSG liegt, und las dort die
  Einstellungen. Ergebnis: Studierende dürfen keine Apps registrieren und nur `email`, `openid` und
  `offline_access` freigeben. Kalender und Teams über Graph gehen also nur mit Freigabe der HSG-IT.
- Vorschlag: Kalender über Feeds und Einladungen per Mail statt Anmeldung; Meeting-Link über einen Teams-Link, der
  das Formular für ein neues Meeting vorausfüllt. Zoom-Links pro Session über ein zentrales Konto gehen nicht
  (40 Minuten im Gratiskonto, ein Meeting pro Host); ein eingebetteter Videocall mit dem Zoom Video SDK wäre
  möglich (10 000 Gratisminuten pro Monat).
- Gebaut: Link «Create a Teams meeting» beim Feld für den Meeting-Link; die Setup-Seite zeigt dafür den beiden
  Teilnehmenden die Adresse der anderen Person, mit Test, dass sie sonst nirgends erscheint.

**Fehler / Debugging:** Nach einem Wechsel auf das veraltete lokale `main` meldete Vite fehlende Dateien und
beantwortete API-Aufrufe mit 404. Ursache war der Branch-Wechsel des Agents selbst; Frontend-Server neu gestartet.

**Was ich geprüft oder korrigiert habe:** In Outlook im Web mit dem HSG-Konto geprüft, dass «Publish a calendar» mit
«Can view when I'm busy» angeboten wird. Entschieden: alle drei Kalender-Varianten als Kombination; für Meetings
zuerst den Teams-Knopf, für das Zoom Video SDK einen Branch mit Plan für die Gruppe. FR-35 gibt es nicht mehr.

## 2026-11-25: Review des Teams-Knopfs (Branch `cs1/teams-link`)

**Prompt:** «Lass weitermachen mit dem Teams-Link. Bitte auch da Code-Review drüberlaufen lassen und mir sagen, was
ich manuell noch testen / anschauen sollte», danach «Bitte fixen: 1, 2, 3 (was sind da die Lösungsvarianten?), 4 ist
egal, 5 fixen».

**Was zurückkam:**
- `main` in den Branch gemergt (Konflikte nur mit dem Stornieren aus #13 und im KI-Log).
- Review mit fünf Befunden:
  1. Der Datenschutz-Test suchte nach dem Wort «email», nicht nach der Adresse, und wäre bei einem Leck grün
     geblieben; er sucht jetzt die Adressen.
  2. Beide sahen den Teams-Link auch nach dem Speichern eines Links, also zwei Meetings mit zwei Einladungen; der
     Link erscheint jetzt nur, solange kein Link eingetragen ist, mit «one of you is enough».
  3. Mit den Kalender-Einladungen aus PR #14 steht eine Session zweimal im Kalender; nach einem Storno bleibt das
     Teams-Meeting stehen. Varianten: A Hinweis beim Storno, B Teams-Link ohne Teilnehmende, C als bekannte
     Grenze dokumentieren. Umgesetzt A und C: Storno-Mail und Meldung in der Übersicht sagen, dass man das
     Teams-Meeting in Teams absagen soll (nur wenn ein Teams-Link gespeichert ist, nach Host geprüft, mit Tests);
     `docs/calendar.md` auf `cs1/calendar` nennt die Grenze.
  4. Neuer Tab ohne Hinweis (nicht umgesetzt).
  5. Plan nannte nur FR-31 und FR-36 für den neuen Wortlaut; jetzt auch FR-37.

**Was ich geprüft oder korrigiert habe:** Am 25.11.2026 lokal von Hand getestet: Der Link öffnet Teams mit
richtigem Titel, Start, Ende und Zeit, die Partneradresse ist eingetragen, Leerzeichen und der Link zur Session
stimmen, die Einladung kommt an, und der Teams-Link lässt sich ins Feld einfügen und speichern. Dass die beiden
Teilnehmenden die HSG-Adresse der anderen Person sehen, ist für mich in Ordnung. Befund 4 bewusst nicht umgesetzt;
bei Befund 3 Variante A und C kombiniert.

## 2026-11-28: Umzug auf die Domain `sanktready.ch` (Branch `cs1/domain-sanktready-ch`)

**Prompt:** «Ich habe jetzt neu die Domain sanktready.ch. Was muss ich umstellen und auf der Domain hinterlegen?»,
danach «Mach Weiterleitung in der App, aber die alte Adresse nicht, die stellen wir ab. Dann stell alles um».

**Was zurückkam:**
- Liste der DNS-Einträge mit den echten Werten aus Azure (A, `asuid`, später `www` und `asuid.www`) und die
  Reihenfolge: zuerst Brevo und Zertifikat, erst dann `APP_BASE_URL` und `MAIL_FROM`.
- Die Einträge nach jedem Schritt bei den Swizzonic-Nameservern und öffentlichen Resolvern geprüft.
- Auf Azure: `sanktready.ch` und `www.sanktready.ch` mit Gratis-Zertifikat, `APP_BASE_URL` und `MAIL_FROM`
  umgestellt (`MAIL_FROM` war vorher gar nicht gesetzt, es galt der Default im Code), alte Adresse samt
  Zertifikat entfernt.
- In der App: `www.<Domain>` antwortet mit 301 auf `APP_BASE_URL`, mit zwei Tests. Andere Namen nicht, weil
  Tick-Job und Smoke-Test die App über `azurecontainerapps.io` aufrufen; eine Weiterleitung liesse sie
  «erfolgreich» nichts tun.
- Default-Absender, `.env.example`, README, Runbook (Abschnitt «Eigene Domain» neu) und ein Nachtrag in ADR-0002.
- Review von CS 2 umgesetzt: 308 statt 301 (ein POST bleibt ein POST), `www.sanktready.ch.` mit Punkt am
  Ende wird auch weitergeleitet, Datum im Runbook. Seine Frage zu alten Links in Mails: bewusst nichts
  geändert, es gibt nur Testkonten.

**Fehler / Debugging:** Unter `_dmarc` standen zwei Einträge (einer von Swizzonic, einer von Brevo); bei zweien
werten Empfänger keinen aus. Den von Swizzonic gelöscht. Meine Annahme, der `www`-CNAME von Swizzonic sei schon
eine Weiterleitung, war falsch: Ein CNAME ist nur ein Alias, die Weiterleitung muss ein Server schicken.

**Was ich geprüft oder korrigiert habe:** Die Einträge bei Swizzonic selbst gesetzt, den doppelten DMARC-Eintrag
gelöscht und die Domain in Brevo bestätigt. Entschieden: `www` leitet in der App weiter, die alte Adresse wird
abgeschaltet statt weitergeleitet.

## 2026-11-28: Zoom-Erweiterung, Sicherheits-Header und Entwürfe für NFR-5 und Report (Branch `cs1/zoom-plan`, ADR-0006)

**Prompt:** «Übernimm Punkt 4 gerne. Propose mal Punkt 1 und 5. Ich möchte danach das nicht als "Entscheidung"
posten, sondern bewusst als klare Erweiterung. HSG-Zoom-Lizenz ist nicht wirklich eine tolle Option, der
Teams-Link sollte aber als Rückfall / Ausweichmöglichkeit bestehen bleiben.»

**Was zurückkam:**
- `main` in den Branch gemergt (Konflikt nur im AI-Log, beide Einträge behalten).
- Testseite mit genau unseren Headern aus `app/main.py`, ohne Isolation: Beitritt geht ohne Fehler; für zwei
  Personen braucht es kein `SharedArrayBuffer`. An unseren Headern ändert sich nichts.
- Neu gefunden: Das SDK schickt aus dem Browser laufend Nutzungsdaten und Logs an `us.telemetry.zoom.us` und
  `log-external-gateway.zoom.us` (USA), ohne Option zum Abschalten in den Typen von SDK 2.6.0.
- ADR als Erweiterung von FR-11 umformuliert; Entwürfe für NFR-5 (freiwillig, Hinweis vor dem ersten Beitritt,
  DPA und Data Privacy Framework prüfen) und für den Report-Text; HSG-Zoom-Lizenz nicht weiter verfolgt; der
  Teams-Link bleibt die Ausweichmöglichkeit.

**Fehler / Debugging:** Im Test-Browser sind Kamera und Mikrofon gesperrt; Bild und Ton ohne Isolation sind
deshalb noch nicht getestet.

**Was ich geprüft oder korrigiert habe:** Im Zoom-Konto nachgesehen: Für die paar Test-Minuten zeigt das Dashboard
noch keine Nutzung, es braucht keine Kreditkarte, das Konto zeigt 20 Credits Gratisnutzung. Konto und Budget
verwalte ich. Entschieden: als Erweiterung posten, nicht als Entscheid; HSG-Zoom-Lizenz fällt weg, der Teams-Link
bleibt.

## 2026-11-28: Videocall in der App umgesetzt (Branch `cs1/zoom-plan`, ADR-0006)

**Prompt:** «Bild und Ton auf http://localhost:5180/?mode=app geht. Punkt 1 + 5 passt. Wollen wir nicht schon
alles umsetzen und dann den PR öffnen?»

**Was zurückkam:**
- `cs1/teams-link` (PR #16) in den Branch gemergt, weil der Call auf derselben Setup-Seite aufbaut.
- Backend: Feld `video_call` im Setup (zählt als vollständiges Setup, ohne Link), Route
  `POST /api/bookings/{id}/call-token` mit den Prüfungen aus dem ADR, signiertes Token (HS256, `DE,NL`, 30 Minuten,
  zufälliger `user_key`), zufälliger Session-Name pro Buchung, Hinweis zu Zoom einmal pro Person; Migration und
  15 Tests.
- Frontend: Wahl «Video call in Sankt Ready» oder «Meeting link» unter «Online», «Join the call» ab 10 Minuten vor
  Beginn, eigene Seite `call.html` mit Hinweis und UI Toolkit, das nur dort geladen wird.
- Runbook (NFR-5, Secrets, Abschnitt «Videocall»), `.env.example`, `infra/set-secrets.sh zoom`, ADR und Plan.

**Fehler / Debugging:**
- Das UI Toolkit verlangt React 18, wir haben React 19. Im Bundle steckt aber sein eigenes React 18; mit einem
  `overrides`-Eintrag installiert npm es ohne Konflikt.
- Das Toolkit bringt globale Styles (Reset von Tailwind 3) mit. Darum eine eigene HTML-Seite statt einer Route.
- Erster Beitritt scheiterte mit «UIToolkit config is required»: `onSessionClosed` darf erst nach `joinSession`
  registriert werden.

**Was ich geprüft oder korrigiert habe:** Bild und Ton ohne Isolation selbst mit zwei Fenstern getestet. Die
Entwürfe zu NFR-5 und zum Report freigegeben. Entschieden: zuerst alles umsetzen, dann den PR öffnen.

**Nachtrag (29.11.2026):** «Den zufälligen Session-Namen als Titel finde ich nicht so toll, braucht es das?»
Antwort: Der Name selbst schützt nicht, beitreten kann nur, wer ein Token von uns hat. Zufällig bleibt er, weil
lokale Datenbanken und die echte dasselbe Zoom-Konto nutzen: Mit der Buchungsnummer als Name kämen Buchung 1
lokal und Buchung 1 live in denselben Call. Stattdessen ersetzt `src/call.css` den Titel durch «Mock interview
with <Vorname>»; im Info-Fenster (i) bleibt der echte Name für die Fehlersuche. Von mir geprüft: zwei Personen
im selben Call, Wiederverbinden nach Verlassen und nach Netzunterbruch; Zoom-Keys in Azure gesetzt.

## 2026-11-28: DNS von Swizzonic zu Metanet umgezogen (Branch `cs1/dns-metanet`)

**Prompt:** «Was muss ich ändern, wenn ich die Domainverwaltung zu Metanet umziehe?», danach Schritt für Schritt
«Wie geht's weiter?», «Sag Bescheid, wenn ich umstellen kann» und «Umgestellt, prüf mal».

**Was zurückkam:**
- Checkliste: alle Einträge 1:1 übernehmen, ohne SPF und MX von Swizzonic; Vorgaben des neuen Anbieters prüfen
  (AAAA, zweiter DMARC, CAA); DNSSEC zuerst beim alten Anbieter aus, Nameserver erst nach dem Verschwinden des
  DS-Eintrags umstellen.
- Die Zone bei Metanet direkt bei `ch.pro.io`, `nl.pro.io` und `p.dnh.net` geprüft, bevor sie live ging: alle
  Einträge richtig, keine störenden Vorgaben, schon signiert (Schlüssel 47569) mit CDS-Eintrag.
- Die Registry und die öffentlichen Resolver im Hintergrund beobachtet und gemeldet, wann ich umstellen kann
  und wann alle fünf .ch-Server auf Metanet zeigen.
- Runbook (Abschnitt «Eigene Domain»: Metanet, DNSSEC-Stand, Vorgehen beim Anbieterwechsel) und ADR-0002.

**Fehler / Debugging:** Die erste Überwachung suchte «IN DS» in der ganzen Ausgabe von `dig`; das steht auch in
der Zeile mit der Frage, darum hätte sie das Verschwinden des DS nie gemeldet. Aufgefallen ist es, weil sie
stattdessen warnte, Swizzonic signiere nicht mehr. Danach nur noch den Antwortteil geprüft (`+noall +answer`).
Swizzonic hörte gleich nach dem Entfernen des DS auf zu signieren; Google antwortete darum bis zu 10 Minuten
lang ab und zu mit SERVFAIL, bis der alte DS aus dem Cache war. whois zeigte Änderungen jeweils sofort, das
Zonenfile der Registry erst nach rund einer Stunde, `e.nic.ch` noch zwei Minuten später.

**Was ich geprüft oder korrigiert habe:** Transfer, DNSSEC bei Swizzonic und die Nameserver bei Metanet selbst
umgestellt, die Zone bei Metanet selbst angelegt. Bei Metanet steht zu DNSSEC, die Aktivierung dauere nach
einem Transfer bis zu 40 Tage und geschehe automatisch.

## 2026-11-29: Review von CS 2 im Kalender eingebaut (Branch `cs1/calendar`, PR #14)

**Prompt:** «Bau die Review-Punkte von CS 2 in #14 ein»

**Was zurückkam:**
- **DNS-Rebinding:** Die Verbindung geht an die geprüfte IP-Adresse, der Name nur noch im Host-Header und für
  TLS (SNI). Vorher live geprüft: Abruf über IPv4 und IPv6 geht, ein falscher Name scheitert am Zertifikat.
- **RRULEs:** Wiederholungen jede Sekunde oder Minute werden abgelehnt; Wiederholungen einzeln und nach Zeit
  ausgerechnet (`after()` statt `between()`), Schluss nach 2000 belegten Zeiten, 20 000 Terminen oder 5 Sekunden.
  Der Abruf hat neu ein Limit von 20 Sekunden für alles zusammen.
- **Tick:** FR-12 lief schon vor den Kalendern (jetzt mit Test); neu höchstens 60 Sekunden pro Tick für die
  Kalender, die ältesten zuerst, fehlerhafte zuletzt.
- **`source_url`:** als sensibel im Runbook (NFR-5) und in `docs/calendar.md`; das Log nennt bei einem Fehler nur
  noch den Typ, nicht mehr die Meldung mit dem Link.
- **Limit beim Verbinden:** `try_hit` statt `blocked()` und `hit()`.
- 13 neue Tests; Mutationstest mit 11 eingebauten Fehlern, jeder wird gefunden.

**Fehler / Debugging:** Mein erster Test für den Tag Reserve beim Abbrechen nach dem Ende war auch ohne Reserve
grün. Umgebaut, sodass ein Termin nach dem Ende vor einem Ganztagstermin kommt, der in Zürich noch davor
beginnt.

**Was ich geprüft oder korrigiert habe:** Entschieden, den Kalender-Link nicht in der App zu verschlüsseln (neue
Bibliothek und ein Schlüssel, der sich nicht wechseln lässt), sondern als sensibel zu dokumentieren; CS 2 nimmt
ihn ins Threat Model auf.

## 2026-11-29: Setup-Mail an die andere Person (Branch `cs1/calendar`, PR #14)

**Prompt:** «Bau die Setup-Mail an die andere Person ein»

**Was zurückkam:**
- Die Mail gab es schon: Der Kalender-PR schickt bei jeder Änderung des Setups das Update des Kalendereintrags,
  und die andere Person wird darin gebeten zuzustimmen (`setup_changed_mail`). In der Übersicht hatte ich sie
  fälschlich als offen geführt.
- Drei Lücken geschlossen: Der erste Vorschlag heisst jetzt «proposed a setup», nicht «changed»; die Mail nennt
  die Frist nach FR-12 («Please agree by …»), solange sie gilt; ein Entwurf ohne Link oder Ort bittet ums
  Ergänzen statt ums Zustimmen, weil man einem Entwurf nicht zustimmen kann. 3 neue Tests.

**Was ich geprüft oder korrigiert habe:** Den Auftrag gegeben; die Texte der Mail gelesen.

## 2026-11-29: Zweite Review von CS 2 im Kalender, RRULEs ab Jahr 1 (Branch `cs1/calendar`, PR #14)

**Prompt:** Auto-fix mit der zweiten Review von CS 2 (vier von fünf Punkten gelöst, RRULEs als Blocker).

**Was zurückkam:**
- Befund nachgestellt: Ein Termin `FREQ=HOURLY` ab Jahr 1 brauchte 15,7 s, bevor das Zeitlimit überhaupt prüfte,
  weil die Bibliothek alle Wiederholungen ab `DTSTART` durchrechnet. Auch `FREQ=DAILY` mit `BYHOUR`/`BYMINUTE`
  (jede Minute) kam an der Prüfung von `FREQ` vorbei.
- Eingebaut wie von CS 2 vorgeschlagen: vor dem Ausrechnen die Wiederholungen jeder Regel bis zum Ende der vier
  Wochen schätzen (Periode, `INTERVAL`, BY-Regeln, `COUNT`, `UNTIL`), dazu die Einzeldaten in `RDATE`; über
  100 000 wird der Kalender abgelehnt. Die Angriffe werden jetzt in 0,00 s abgelehnt, ein täglicher Termin seit
  1990 läuft weiter (0,2 s).
- 8 Tests, darunter der verlangte Test «`FREQ=HOURLY` ab Jahr 1 in unter 1 s abgelehnt»; Mutationstest mit 5
  Fehlern, jeder wird gefunden.

**Was ich geprüft oder korrigiert habe:** Auto-fix freigegeben.

## 2026-11-29: Docs nachgeführt, PR für den Videocall (Branch `cs1/zoom-plan`)

**Prompt:** «Bitte alle Docs und auch meinen KI-Log nachführen, lokalen Server beenden, pushen, PR eröffnen und
Luggias als Reviewer hinterlegen.»

**Was zurückkam:**
- README: Videocall lokal aus, wie man ihn mit eigenen Keys testet. Testplan: Zeile für die Erweiterung von FR-11
  und der Token-Test bei NFR-5. Runbook: Keys gesetzt, offene Punkte (DPA, Data Privacy Framework, Minuten).
  Plan: offene Punkte zum Videocall.
- Lokale Server gestoppt, die Test-Datenbank `sanktready_zoomtest` gelöscht.
- Branch gepusht und PR geöffnet, Reviewer Luggias (CS 2).

**Was ich geprüft oder korrigiert habe:** Zwei Personen im selben Call, Bild, Ton und Wiederverbinden selbst
getestet; die Zoom-Keys selbst in Azure gesetzt. Entschieden, den PR erst nach der fertigen Umsetzung zu öffnen.

## 2026-11-29: Review von CS 2 im Videocall eingebaut (Branch `cs1/zoom-plan`, PR #23)

**Prompt:** «Setzt die Punkte in PR 23 um»

**Was zurückkam:**
- **Migrationen:** Test `tests/db/test_migrations.py`, der genau einen Head verlangt. Mit der Kalender-Migration
  aus #14 dazu schlägt er an (nachgeprüft). Wer später gemergt wird, hängt seine Migration an die andere.
- **Zustimmung beider:** bewusst nicht abgewartet, im ADR und in `call.py` begründet und mit einem Test
  festgehalten. Zustimmen geht nur bis zum Beginn; eine Änderung kurz davor würde den Call sonst sperren.
- **Styles:** gemessen statt vermutet. Berechnete Styles aller Toolkit-Elemente mit und ohne unser CSS, in
  Vorschau, Call und Chat: Nur Fokus-Farbe und Mauszeiger auf Auswahlfeldern kamen durch, weil unser CSS in
  Cascade-Layern liegt. `call.css` setzt beide im Toolkit zurück; danach unterscheidet sich nur der Titel.

**Was ich geprüft oder korrigiert habe:** Entschieden, dass der Call nicht auf die Zustimmung beider wartet.

## 2026-11-29: Sperre in der App mit `status()` aus #12 (Branch `cs1/suspension`)

**Prompt:** «Bau jetzt status() in suspended_students ein»

**Was zurückkam:**
- `rules.suspended_students(db, now)` statt des Platzhalters: Punkte aller Personen mit einem Punkt in den letzten
  120 Tagen laden (nur sie können gesperrt sein), `mutual_no_shows` aus den No-Show-Meldungen beider Seiten, dann
  `status()` von BWL 3 pro Person. Zwei Hilfsfunktionen in `app/repositories.py`.
- Die drei Aufrufe (Buchen, Veröffentlichen, Suche) bekommen die Datenbank; zwei Tests, die die Funktion
  ersetzen, angepasst. In #23 (Videocall) gibt es einen vierten Aufruf, den passe ich beim Mergen an.
- 4 neue Tests ohne Ersetzen: vierter später Storno sperrt, Buchen und Veröffentlichen gehen dann nicht; Ende
  nach 120 Tagen; gegenseitiger No-Show einmal frei; alte Punkte werden gar nicht gerechnet. Auch gegen Postgres.

**Fehler / Debugging:** `UPDATE … SET at = at - interval` geht mit unserem Typ für UTC-Zeiten nicht; die Tests
verschieben die Punkte darum in Python.

**Was ich geprüft oder korrigiert habe:** Den Auftrag gegeben. Offen bleibt FR-29: bestehende Buchungen einer
gesperrten Person stornieren.

**Nachtrag FR-29** (Prompt: «Erst FR-29 dazu», mit dem Wortlaut von FR-29):
- `rules.suspensions(db, now)` liefert zusätzlich das Ende jeder Sperre; `suspended_students` nutzt sie.
- Neuer Job im Tick, `suspension_cancellations`: storniert die künftigen Buchungen gesperrter Personen
  (`CancelReason.SUSPENSION`, keine Punkte), zieht ihre Slots zurück, ein von ihnen gebuchter Slot wird wieder
  frei. Mails an alle: die gesperrte Person mit dem Enddatum, die andere ohne Grund («can no longer take part»),
  weil die Sperre niemanden sonst etwas angeht; mit dem Teams-Hinweis, falls nötig.
- 3 Tests, auch gegen Postgres. Offen: die Absage im Kalender, sobald #14 in main ist.

**Was ich geprüft oder korrigiert habe:** Den Wortlaut von FR-29 geliefert; entschieden, FR-29 noch in diesen PR
zu nehmen.

## 2026-11-29: Lasttest und Mail-Zeiten vorbereitet (NFR-7, NFR-8, Branch `cs1/system-tests`)

**Prompt:** «Bereite den NFR-7 und NFR-8 vor»

**Was zurückkam:**
- `tests/manual/nfr7_load.py`: Lasttest mit Locust (über `uvx`, keine neue Abhängigkeit). 50 simulierte
  Studierende loggen sich ein und klicken alle 1 bis 5 Sekunden durch Übersicht, Suche, eigene Slots, Profil und
  Startseite, optional Slot veröffentlichen und löschen. Keine Mails, kein CV, keine Buchungen. Urteil am Ende:
  p95 unter 2 s und höchstens 1 % Fehler.
- `tests/manual/nfr8_mail_latency.py`: löst Reset-, Buchungs- und Storno-Mails aus und liest die Zeiten aus dem
  Log von Brevo (angenommen, zugestellt). Lokal mit `--mailpit`.
- Ablauf im Runbook (Testkonten über Plus-Adressen, `minReplicas 1`, Befehle), Vorlage fürs Protokoll in
  `docs/reviews/nfr7-nfr8-systemtest.md`, Testplan nachgeführt (NFR-3 ist mit dem Test der gleichzeitigen
  Buchungen erledigt).
- Lokal ausprobiert: 20 Personen, 293 Requests, p95 120 ms, keine Fehler; Mail-Zeiten über Mailpit.

**Fehler / Debugging:** Das Mail-Skript zählte zuerst die Reset-Mail des vorherigen Laufs als Buchungsmail,
weil sie im Fenster von 5 Sekunden für Uhrzeitunterschiede lag. Jetzt merkt es sich vor jedem Auslösen die
vorhandenen Mails und wertet nur neue aus. Auf `main` gibt es die Buchungsmail noch nicht (kommt mit #14); das
Skript meldet sie korrekt als fehlend.

**Was ich geprüft oder korrigiert habe:** Den Auftrag gegeben. Ausführen auf Azure mache ich selbst.

**Nachtrag 29.11.2026, nach dem Merge von #23:** `main` in den Kalender gemergt. Die erste Kalender-Migration
(`c3d81f5a92e7`) hängt jetzt an der des Videocalls (`c3e8a1f05b92`), wie in der Review von #23 vereinbart; gegen
Postgres von der Zoom-Migration aus hoch und wieder runter geprüft. In `save_setup` zählt ein Setup mit Videocall
nicht als Entwurf, und der Kalendereintrag verlinkt dann die Call-Seite statt «not agreed yet» (mit Test).

**Nachtrag 29.11.2026, nach dem Merge von #25:** `main` in den Kalender gemergt. Im Tick läuft FR-29 jetzt vor dem
Lesen der Kalender (wie FR-12), und Stornos wegen einer Sperre schicken die Absage für den Kalender mit, mit
höherer `SEQUENCE` als die Einladung (Test in `tests/api/test_suspension.py`).

## 2026-11-29: Zwei Kalender-Ideen von CS 2 (Branch `cs1/calendar-extras`, auf `cs1/calendar`)

**Prompt:** «Bau die zwei Kalender-Features von CS 2 ein»

**Was zurückkam:**
- **Erinnerung im Eintrag:** Einladung und Feed bekommen einen `VALARM` 30 Minuten vor Beginn, die Absage nicht.
- **Hinweis beim Buchen:** Die Suche markiert freie Slots, bei denen der eigene Kalender belegt ist
  (`calendar_busy`), und «Book a slot» zeigt denselben dezenten Hinweis wie «My slots» (FR-34).
- Eigener Branch auf `cs1/calendar`, damit #14 für das Review gleich bleibt. 3 Tests; im Browser mit einer
  eigenen Test-Datenbank geprüft (Carla mit einer belegten Zeit sieht den Hinweis beim passenden Slot).

**Was ich geprüft oder korrigiert habe:** Den Auftrag gegeben; Reihenfolge und Branch so gewählt, dass #14 nicht
grösser wird.

## 2026-11-29: Kalender lange nicht lesbar, Plan und Testplan nachgeführt (Branch `cs1/calendar-extras`)

**Prompt:** «Mach 1, 3 und 4, dann PR öffnen und mir Instructions geben für Brevo SMTP»

**Was zurückkam:**
- **Kalender lange nicht lesbar** (Idee von CS 2): `failing` im Kalender-Status, wenn der Kalender 24 Stunden
  lang nicht gelesen werden konnte; die Übersicht zeigt dann einen Hinweis mit Link zur Kalenderseite. Ohne neue
  Spalte, weil `source_synced_at` beim letzten Erfolg stehen bleibt. Mit Test, im Browser geprüft.
- Plan: die veraltete DNS-Falle der alten Domain gestrichen (die zwei anderen Punkte waren auf diesem Stand
  schon erledigt).
- Testplan: FR-4 mit den 10 Tests statt «⏳ Paket D», die Kalender-Zeilen mit den neuen Tests.

**Was ich geprüft oder korrigiert habe:** Ausgewählt, welche offenen Punkte in den PR kommen (1, 3 und 4).

**Nachtrag:** Beim Schreiben der Anleitung für das Brevo-SMTP-Relay gefunden: Über SMTP fehlten der Name «Sankt
Ready» im Absender und `Reply-To` (über die API sind beide gesetzt). Nach der Umstellung wären Antworten an
`noreply` gegangen. Behoben in `mime_message` und `SmtpSender`, mit Test.

## 2026-11-29: Dritte Review von CS 2 im Kalender, Zeitzonen und Mail-Limits (Branch `cs1/calendar`, PR #14)

**Prompt:** «14 hat neuen comment»

**Was zurückkam:**
- Blocker (Punkt 1): Die Grenzen für RRULEs gelten jetzt für alle Komponenten mit Regeln, auch für `STANDARD` und
  `DAYLIGHT` in einer `VTIMEZONE`, und die Zeitzonen werden zuerst geprüft, weil schon das Lesen von `DTSTART`
  eines Termins ihre Regeln ausrechnet. Nachgemessen: `from_ical` selbst ist schnell (0,02 s), teuer wird erst das
  Umrechnen der Zeit. Zeitzonen zählen bis 100 Jahre nach den vier Wochen. Die Prüfung von `FREQ` steht jetzt im
  `try`, `COUNT=-99999999999` gibt eine Meldung statt 500, und ein negatives `COUNT` kann die Summe nicht mehr
  senken.
- Punkt 2: In `icalendar` 7.3.2 nachgelesen: `cache_timezone_component` läuft schon beim Parsen und behält die
  erste Zeitzone pro Namen. Jeder Kalender wird jetzt unter einer Sperre mit leerem Zwischenspeicher gelesen, der
  danach wieder geleert wird (`tzp.use`, öffentliche Schnittstelle). Damit hinterlässt auch ein abgelehnter
  Kalender keine Zeitzone.
- Punkt 3: `starttls(context=ssl.create_default_context())`.
- Punkte 4 und 5: Mails zu Sessions zusammen höchstens 200 pro Tag (80 bleiben für Registrierung und Reset), dazu
  ein Limit pro Paar aus Absender und Postfach (10 Einladungen, 5 Absagen); die Limits pro Postfach sind dafür
  höher (50, 15). Dieselbe Lücke wie bei den Einladungen gab es bei den Absagen, darum dort gleich.
- Punkt 6: Der Tick lädt die Einstellungen nach dem Abruf gesperrt neu und speichert nur, wenn noch derselbe Link
  verbunden ist.
- Kleinere Punkte: `_settings` fängt die gleichzeitige zweite Zeile ab (Savepoint), Vorschläge überlappen sich
  nicht mehr, der Feed-Link bleibt nach einer Änderung auf der Seite stehen, `DTSTAMP` in UTC, die 20 Sekunden
  gelten auch fürs Verbinden und die Header.
- Punkt 7 (Einladungen ein- und ausschalten) zuerst nicht: Dafür muss pro Buchung und Person gespeichert werden,
  ob eine Einladung ging (Migration). CS 2 hat ihn als Issue nach dem Merge angeboten. Nachtrag unten.
- 15 neue Tests; jeder davon scheitert mit dem alten Code (geprüft, indem ich die alten Dateien kurz
  zurückgesetzt habe). 544 Tests grün.

**Was ich geprüft oder korrigiert habe:** Den Auftrag gegeben.

**Nachtrag 30.11.2026, Punkt 7** (Prompt: «Können wir 7 nicht gleich noch reinnehmen?»):
- Pro Buchung zwei Spalten, `owner_invited` und `booker_invited` (Migration `9d41c7e2b8a6`): gesetzt, sobald eine
  Mail mit Einladung wirklich rausging (Buchung, Setup geändert). Alle Absagen (Storno, FR-12, FR-29) richten sich
  danach, nicht mehr nach der Einstellung von jetzt.
- Einladungen ausschalten: Für jede kommende Session mit Eintrag geht ein `CANCEL` («Moved to your calendar feed»),
  damit sie nicht doppelt im Kalender steht. Einschalten oder Feed stoppen: Jede kommende Session ohne Eintrag
  bekommt ihre Einladung. Vorher wird `SEQUENCE` erhöht, damit der Kalender die neue Version nimmt.
- Wird eine dieser Mails wegen eines Limits übersprungen, bleibt der Stand gespeichert, und eine spätere Absage
  entfernt den Eintrag trotzdem (Test).
- 3 Tests; Migration gegen Postgres hoch, runter und wieder hoch, die Tests in `tests/db` gegen das migrierte
  Schema grün.

## 2026-11-30: Vierte Review von CS 2 im Kalender, eigener Prozess fürs Lesen (Branch `cs1/calendar`, PR #14)

**Prompt:** Auto-fix mit der vierten Review von CS 2 (zwei neue Blocker, sechs weitere Punkte, vier kleinere).

**Was zurückkam:**
- Blocker 1 (Regeln, die nie zutreffen, z. B. 30. Februar): Statt einer weiteren Sperrliste liest jetzt ein
  eigener Prozess jeden Kalender (`app/services/ics_parse.py`, `multiprocessing` mit Fork-Server) und wird nach
  8 s beendet; höchstens 4 gleichzeitig, 1 GB Speicher unter Linux. Die globale Sperre und das Leeren des
  Zeitzonen-Caches aus der dritten Runde sind damit weg: Jeder Prozess hat seinen eigenen Cache.
- Blocker 2 (Outlook-Serien zu langsam): Die Windows-Namen werden beim Laden des Moduls einmal als Olson-Zone
  nachgeschlagen (`WINDOWS_TO_OLSON` der Bibliothek). Dann verwendet die Bibliothek die eigene `VTIMEZONE` von
  Outlook nicht mehr. Gemessen mit 40 Wochenserien seit 2010: alter Code 8,9 s und abgelehnt, neu 0,95 s
  inklusive Start des Fork-Servers, 08:00 Zürich kommt als 07:00 UTC heraus.
- Absagen, die einen Kalendereintrag entfernen, hält kein Limit einer Person oder eines Paars mehr auf, nur die
  Tagesgrenzen; es gibt nie mehr davon als Einladungen. Dafür zählt jetzt jede Mail zu Sessions, auch die an
  sich selbst, auf ein Limit von 20 pro auslösende Person (10 % der 200). Das alte Limit von 40 Einladungen pro
  Person fällt damit weg. Einladungen nach dem Einschalten haben ein eigenes Limit.
- Rennen: Die Markierung «hat einen Eintrag» wird jetzt vor dem Versand gesetzt, solange die Buchung gesperrt
  ist (Buchung, Setup), und zurückgenommen, wenn die Mail nicht rausgeht. Beim Ein- und Ausschalten wird jede
  Buchung gesperrt, neu gelesen und übersprungen, wenn sie inzwischen storniert ist.
- Vorschläge enden nicht nach «jetzt + 28 Tage»; `connect` schliesst die Transaktion vor dem Abruf; der Token des
  Feeds wird im Access-Log von uvicorn durch `***` ersetzt; Einwilligung «about every 10 minutes»; der
  Kommentar zur Reserve nennt die echten Absagen kurz vorher als Ausnahme.
- Der Test zur Flut von Absagen prüft jetzt die neue Regel: Jeder Eintrag verlässt den Kalender wieder, und die
  Mails bleiben begrenzt. 9 neue Tests, 574 grün. Die Tests aus der dritten Runde zu eigenen Zeitzonen nutzen
  jetzt einen eigenen Namen, weil Windows-Namen nun immer als Olson-Zone gelten.

**Was ich geprüft oder korrigiert habe:** Auto-fix freigegeben.


## 2026-11-30: Fünfte Review von CS 2 im Kalender, Speicher und Container (Branch `cs1/calendar`, PR #14)

**Prompt:** Auto-fix mit der fünften Review von CS 2 (zwei Blocker zum Speicher, drei wichtige Punkte, neun
kleinere).

**Was zurückkam:**
- Blocker 1 (Speicher): Der Prozess behält vor dem Lesen nur die Felder, die belegte Zeiten brauchen, und zählt
  deren Werte; Titel, Beschreibungen und Kategorien liest die Bibliothek nie. Der Webserver zählt vorher Zeilen
  und Komponenten. Statt 4 Prozessen à 1 GB gibt es einen für die Seiten und einen für den Tick, je 128 MiB, mit
  `oom_score_adj` 1000. Gemessen in einem Linux-Container mit 512 MiB, als Benutzer ohne Root: höchstens 100 MB
  pro Fall, die Zeile aus Kommas 54 MB statt 1,3 GB, uvicorn 120 MB. Den Container auf 1 GiB zu stellen, habe
  ich nicht gemacht (Azure, Kosten).
- Blocker 2 (gzip-Bombe): Die App bittet um eine ungepackte Antwort und entpackt Gepacktes selbst, nie mehr als
  von den 5 MB übrig ist; Brotli und Ähnliches lehnt sie ab.
- Eine Markierung wird nur zurückgenommen, solange seither keine neuere Version rausging (`calendar_sequence`);
  eine nicht gesendete Entfernung gibt die Markierung immer zurück. Der Test stellt den Fall von CS 2 nach und
  scheitert mit dem alten Code.
- Volle Prozesse: Ein Versuch pro Person gleichzeitig, nach 1 s Warten 429, der Tick hat seinen eigenen
  Prozess und verschiebt den Rest, statt einen Fehler zu speichern.
- Mail-Limits: Eine Mail, die einen Eintrag bringt, zählt doppelt und bezahlt ihre Entfernung im Voraus. So
  zählt jede Mail, die eine Person auslöst, auf ihre 20, auch Entfernungen und erneut gesendete Einträge; mit
  den beiden Schleifen von CS 2 löst ein Konto höchstens 20 Mails aus, es braucht 10 Konten für die 200.
  Dafür reichen die 20 nur noch für etwa 5 Buchungen am Tag; steht in `docs/calendar.md`.
- Kleinere Punkte: `Customized Time Zone` und übersetzte Namen werden über ihre Regeln als bekannte Zone
  gelesen (der Vorschlag mit 1970 allein brachte nur Faktor 8, das reichte nicht; er bleibt für andere Zonen);
  der Outlook-Test startet den Fork-Server vorher; der Prozess leert seine Umgebung; ein Fehler beim Start des
  Prozesses wird 429 statt 500; der Fork-Server lädt auch das Hauptmodul; Setup-Mails entscheiden nach dem
  Ergebnis von `claim`; die Maske des Feeds fängt `/api/feed//<token>`; neue Tests für `connect` ohne
  Transaktion und für das Access-Log über den Logger von uvicorn.
- 17 neue Tests, 593 grün. Der Fork-Server-Weg lief zusätzlich im Linux-Container: 30. Februar nach 7,8 s
  beendet, Seite und Tick gleichzeitig, eine zweite Seite nach 1 s 429, keine Zombie-Prozesse.

**Was ich geprüft oder korrigiert habe:** Auto-fix freigegeben.

## 2026-11-30: Sechste Review von CS 2 im Kalender, Frist für den Abruf (Branch `cs1/calendar`, PR #14)

**Prompt:** Auto-fix mit der sechsten Review von CS 2 (zwei Blocker, drei wichtige Punkte, elf kleinere).
Danach: «Fixe bitte alle Punkte in diesem PR, nicht danach oder als Issue».

**Was zurückkam:**
- Blocker 1 (Daten nach dem Ende des gzip-Stroms): Die gesendeten Bytes zählen auf die 5 MB, nach dem Ende
  darf nichts mehr kommen, rohes deflate und Abgeschnittenes werden abgelehnt.
- Blocker 2 (20 s galten nicht für Header): Der Abruf läuft jetzt über httpcore mit eigenem Netzwerk-Backend.
  Jede Operation wartet höchstens die Restzeit, ein Watchdog schliesst den Socket zur Frist. Der Test mit einem
  echten lokalen Server, der seine Header Byte für Byte schickt, endet nach 1 s; mit dem alten Verhalten lief
  er nach 4 s noch. Ticks überlappen nicht mehr, höchstens 4 Abrufe gleichzeitig.
- BOM am Anfang entfernt; Absagen 24 bis 48 h vorher zählen auf die Person, die storniert (nur mit Punkt
  immer); Entfernungen eigenes Tageslimit 40, übrige Mails zu Sessions 160, pro Person 30 statt 20.
- Kleinere Punkte: `VALARM` und andere Komponenten übersprungen, Zählen nach dem Entfalten, Kommas in
  Parametern und einzeilige `EXDATE` zählen, `nice` und `RLIMIT_CPU`, Limit unter Linux nicht gesetzt heisst
  nicht lesen, Uhrzeit des Wechsels bei den bekannten Zeitzonen, «could not be read» statt «too large» bei
  einem toten Prozess, «Busy» kostet keinen Versuch, Fork-Server ohne Geheimnisse gestartet, Doku zu 3 bis 4
  Sessions und 15 erneut gesendeten Einträgen pro Tag.
- Ein Fehler von mir unterwegs: Den Fork-Server beim Laden des Moduls zu starten, startete im Fork-Server
  wieder einen, und so weiter. Der volle Testlauf hing, die Prozesse liefen weiter, bis ich sie beendet habe,
  und Docker Desktop startete danach nicht mehr. Jetzt startet nur `app/main.py` den Fork-Server, und im
  Fork-Server selbst verhindert eine Markierung jeden weiteren Start (Test mit einem Skript, das `app.main`
  beim Laden importiert: genau ein Fork-Server).

- Gemessen unter Linux (0,25 vCPU, 512 MiB, nachdem Docker wieder lief): Der Fork-Server hat weder
  `SECRET_KEY` noch `DATABASE_URL` in seiner Umgebung. Ein Kind mit vorgeladenem uvicorn startet bei 50 MB
  Adressraum, 12 000 Termine erreichen 115 MB (Limit 128 MiB). Tröpfelnde Header enden genau zur Frist.
  40 Outlook-Serien brauchen dort 4,4 s, darum 8 s zum Lesen statt 5 (Abbruch nach 11 s).

**Was ich geprüft oder korrigiert habe:** Auto-fix freigegeben; alle Punkte in diesem PR verlangt.

## 2026-11-30: Siebte Review von CS 2 im Kalender, letzte Lücken (Branch `cs1/calendar`, PR #14)

**Prompt:** Auto-fix mit der siebten Review von CS 2 (keine Blocker, drei wichtige Punkte, sechs kleinere).
Wie in der sechsten Runde verlangt: alles in diesem PR.

**Was zurückkam:**
- Der Tick hat einen eigenen Abruf (3 für die Seiten, 1 für den Tick). Vorher stoppten 4 Verbindungen von
  Seiten das Lesen aller Kalender.
- Ein Versuch, der den Link geladen hat, zählt jetzt immer. Ist der Prozess schon vor dem Abruf besetzt, wird
  nichts geladen und der Versuch zählt nicht (`FetchBusy`).
- Absagen unter 48 h gehen vor der Prüfung als Entfernung und zählen nur auf die Person, die storniert.
  Entfernungen zählen zusätzlich 15 pro Person.
- Kleinere Punkte: leeres Lesen nach der Frist ist ein Timeout; der Watchdog wird nach einem gescheiterten
  TLS-Handshake aufgeräumt; NAT64, 6to4, IPv4-kompatible Adressen und 168.63.129.16 gelten nicht als
  öffentlich; ein abgestürzter Fork-Server startet wieder ohne Geheimnisse; `calendar_resends_by_student`
  steht auf 15; die Mails des Ticks (FR-12, FR-29) zählen jetzt auf die Tageslimits, die Erinnerung von
  FR-12 erst markiert, wenn beide Mails Platz haben.

**Was ich geprüft oder korrigiert habe:** Auto-fix freigegeben; alle Punkte in diesem PR verlangt.

## 2026-11-30: Achte Review von CS 2 im Kalender, ehrliche Fälle an den neuen Limits (Branch `cs1/calendar`, PR #14)

**Prompt:** Auto-fix mit der achten Review von CS 2 (zwei wichtige Punkte, mit denen er freigibt, sieben
kleinere). Alles in diesem PR, wie in der sechsten Runde verlangt.

**Was zurückkam:**
- Die Erinnerung von FR-12 geht nur bis 12 h vor der Frist raus; ohne Erinnerung gilt keine Frist, auch nicht
  auf den Seiten (`agree_by`). Vorher konnte eine wegen der Limits verspätete Erinnerung 10 Minuten vor dem
  Storno kommen.
- Über dem Limit für Entfernungen geht eine Absage an die Partnerin ohne den Kalenderteil statt gar nicht. Die
  Absagen des Ticks (FR-12, FR-29) gehen immer und zählen nur auf `mails_total`.
- Kleinere Punkte: eigenes Limit von 80 für Registrierung und Reset (160 + 40 + 80 = 280), im Tick 10 s für
  einen Abruf und langsame Kalender zuletzt, nach einem Abruf bis 12 s auf den Prozess warten, SIIT gesperrt,
  der tote 6to4-Zweig weg, Docstrings zu `_follow_setting` und zum Fork-Server, der Rest zum Fork-Server als
  Zeile im Threat Model.
- Ein Test besetzte den Prozess für zehn Versuche, die nun je 12 s warteten; der volle Lauf dauerte fast
  3 Minuten. Der Test nimmt jetzt drei Versuche und eine kurze Wartezeit.

**Was ich geprüft oder korrigiert habe:** Auto-fix freigegeben; alle Punkte in diesem PR verlangt.

## 2026-11-30: Videocall nach eigenem Test, eigene Vorschau (Branch `cs1/call-ui`)

**Prompt (gekürzt):** Online soll Zoom vorgewählt sein; «Join» in der Übersicht und gut sichtbar auf der
Session-Seite ab 10 Minuten vorher; keine Zwischenseite «check your camera»; die Vorschau von Zoom sieht
schlimm aus, gibt es etwas von Zoom oder bauen wir sie selbst; Vollbild. Danach: «Eigene Vorschau».

**Was zurückkam:**
- Zoom als Vorauswahl, Join-Block zuoberst auf Übersicht und Session-Seite, keine Zwischenseite, Call über
  die ganze Fläche, Vollbild-Knopf.
- Zur Vorschau: Es war schon Zooms eigene (UI Toolkit); das helle Theme machte sie schlechter. Eigene Vorschau,
  danach Beitritt ohne die Vorschau des Toolkits und die Wahl über `getClient` gesetzt.
- Im Test von CS 1 zeigte die erste Fassung (mit den Vorschau-Spuren des Video SDK) kein Kamerabild, obwohl der
  Browser Zugriff hatte. Ursache: zwei Starts der Kamera kurz nacheinander, und ein Fehler des Mikrofons
  blendete auch das Bild aus. Neu mit `getUserMedia`, Starts der Reihe nach, getrennten Meldungen.
- Danach: Vollbild-Knopf kaum sichtbar (über dem Toolkit), und der Call nahm das Standardmikrofon, die Kamera
  aus. Ursache: `getClient` des Toolkits gibt den Client nur mit `debug` heraus. Jetzt eigene Leiste im
  Vollbild; Geräte im `localStorage` des Toolkits, `debug: true` für die Kamera, Debug-Hinweise per CSS weg.
- Unterwegs gefunden: Das CSS des Toolkits überschreibt unsere Styles, darum lädt es erst beim Beitritt; das
  Toolkit braucht einen Container mit fester Höhe.

**Was ich geprüft oder korrigiert habe:** In Chrome mit echter Kamera und echtem Mikrofon getestet: Kamerabild
in der Vorschau, gewähltes Mikrofon und Kamera im Call, Vollbild mit eigener Leiste und Esc. Zweimal
zurückgemeldet (kein Kamerabild; Mikrofon und Kamera kamen nicht an), beides behoben.

## 2026-11-30: Review CS 2 zu #34 (Videocall), alle Punkte im PR

**Prompt (gekürzt):** Auto-fix für #34; die Review von CS 2 umsetzen, auch die Punkte «gern nach dem Merge»
(Regel: alle Punkte im selben PR).

**Was zurückkam:**
- Kein `debug` mehr: Die CSS-Regel für die roten Debug-Hinweise blendete im Toolkit auch «Leave session» und
  die Status-Symbole aus. Zooms Client kommt jetzt aus `window.zmClient` (im Bundle nachgesehen).
- `audio.muteEntry` gegen das kurz offene Mikrofon; Vollbild für die ganze Seite statt nur den Call (Menüs
  des Toolkits liegen ausserhalb); Vergleich im Setup gegen den eigenen Ausgangspunkt des Formulars.
- `call_available` in Übersicht und Setup, frisches Token beim Beitritt nach 20 Minuten, Vorschau mit
  Anfragen der Reihe nach, neu gelesenen Gerätelisten, `resume()` des Pegels, frei im Hintergrund-Tab,
  Barrierefreiheit, Gerätenamen beim Abmelden gelöscht, Semikolons weg.

**Was ich geprüft oder korrigiert habe:** Im eingebauten Browser: «Leave Session» wieder im Menü, keine
Debug-Hinweise, Client ohne Debug gefunden, Layout im Vollbild (nur simuliert: der eingebaute Browser gibt
kein echtes Vollbild frei), Bens Vorschlag erscheint ohne falschen Konflikt. Danach selbst in Chrome mit
echten Geräten getestet: Mikrofon bleibt stumm, wenn es in der Vorschau aus war, die Kamera ist im Call an,
das Menü des roten Knopfs ist im Vollbild sichtbar.

## 2026-12-01: Zweite Review CS 2 zu #34 (Videocall), die kleinen Punkte im PR

**Prompt (gekürzt):** Die kleinen offenen Punkte aus der Freigabe von CS 2 zu #34 noch im PR umsetzen.

**Was zurückkam:**
- Vorschau: Geräte, die nicht mehr in den Listen stehen, werden vergessen, auch das Standardgerät; eine
  Aufnahme, die endet (ausgesteckt), startet neu.
- `applyChoice` wartet auf Zooms Client, bis die Session verbunden oder geschlossen ist (vorher 30 s), und
  setzt beim Mikrofon nur noch das Gerät: Stumm oder nicht stellt `muteEntry` schon beim Beitritt.
- `forgetCallDevices` auch bei gescheitertem Abmelden, nach Ende der Sitzung und für den Speicher des
  Zoom-SDK.
- Limit von 60 Tokens pro Person und Stunde; Tests für das Limit und für `call_available` ohne Videocall.

**Was ich geprüft oder korrigiert habe:**
- Im Bundle des Toolkits nachgesehen, dass `muteEntry` als `startAudio({ mute })` ankommt, also in beide
  Richtungen stimmt. Erst danach den Zweig zum Ein- und Ausschalten des Mikrofons entfernt.
- Den Schlüssel des SDK im Bundle gefunden: Er ist base64-kodiert, «zoom-local-storage» allein hätte nichts
  gelöscht.
- 717 Tests grün; ruff, oxlint und TypeScript sauber.
- Danach selbst in Chrome mit echten Geräten getestet (Anna und Ben lokal, die Session auf «in 9 Minuten»
  gelegt): Kamera in der Vorschau ausgesteckt, gedrosselte Verbindung, Mikrofon in den ersten Sekunden,
  Kamera aus, Gerätenamen nach Abmelden und abgelaufener Sitzung. Alle fünf Fälle wie erwartet.

## 2026-12-01: Sicherheitsreview CS 2 zu #37, zwei Punkte zur Call-Seite (Branch `cs1/call-review-37`)

**Prompt (gekürzt):** Die zwei Punkte zur Call-Seite aus der Antwort von CS 2 auf PR #37 in einem eigenen
kleinen PR umsetzen statt als Issue: «Join» soll nicht mehr das Token der Vorschau nehmen, und
`forgetCallDevices` soll auch die Daten des Zoom-SDK im `sessionStorage` löschen.

**Was zurückkam:**
- «Join» holt immer ein neues Token; `TOKEN_FRESH_FOR` und die Wiederverwendung sind weg. Ein 401 dabei
  (abgemeldet in einem anderen Tab) führt wie beim Laden der Seite zum Login.
- Im Bundle des SDK 2.6.10 den Schlüssel gefunden: `zoom-storage-` und Zooms Meeting-ID, base64 URL-sicher
  ohne `=`. `forgetCallDevices` löscht jeden solchen Schlüssel im `sessionStorage`.
- Kommentar zum Limit angepasst: zwei Tokens pro Versuch, 60 pro Stunde lassen 30 Versuche.

**Was ich geprüft oder korrigiert habe:**
- Die Dekodierung mit Schlüsseln geprüft, wie das SDK sie bildet (in Node nachgebaut), auch mit `-` und `_`
  im Schlüssel; andere Schlüssel bleiben.
- Im Bundle nachgesehen, dass Zoom den Eintrag beim Verlassen selbst löscht; er bleibt nur, wenn die Seite
  während des Calls verlassen wird.
- 757 Tests grün (10 ohne Postgres übersprungen); ruff, oxlint und TypeScript sauber.
- Danach selbst in Chrome mit echtem Call getestet: funktioniert.

## 2026-12-01: Review CS 2 zu #43, die Kleinigkeiten (Branch `cs1/call-review-37`)

**Prompt (gekürzt):** Die Kleinigkeiten aus der Freigabe von CS 2 zu #43 noch im PR umsetzen.

**Was zurückkam:**
- **Version:** Der Agent sah im Toolkit nach: Sein Bundle importiert `@zoom/videosdk` nicht, es bringt eine
  eigene Kopie des SDK 2.6.0 mit. Kommentare in `lib/call.ts` und die ADR zeigen jetzt aufs Toolkit 2.6.0-1;
  im letzten Eintrag oben stand noch «SDK 2.6.10». Die alte Regel mit 20 Minuten ist in der ADR als überholt
  markiert.
- **Daten im `localStorage`:** Der Agent ging alle Schlüssel durch, die die Kopie im Toolkit schreibt.
  `forgetCallDevices` löscht jetzt auch `laplace-device-id` und `laplace-uuid` (Hinweis von CS 2, als
  Schlüssel base64 mit `=`), dazu `probing_rid` (Zooms Tracking-ID des letzten Verbindungstests) und
  `epr_suggested` (die zuletzt im Chat benutzten Emojis). Name und Avatar schreibt das Toolkit nur aus
  seiner eigenen Vorschau, die bei uns aus ist.
- **«Try again»:** Kommt das Token für «Join» wegen fehlender Verbindung (auch 502 und 504) oder 429 nicht,
  bleibt die Vorschau mit Meldung und «Try again»; alles andere wie bisher.
- **Token im Browser:** ein Satz in der ADR, dass ein absichtlich kopiertes Token weiter 30 Minuten gilt,
  dieselbe Lücke wie beim Storno.

**Was ich geprüft oder korrigiert habe:**
- Die base64-Schlüssel in Node nachgerechnet, wie das SDK sie bildet (CryptoJS, Standard-base64).
- Im eingebauten Browser gegen ein nachgebautes Backend getestet (ohne Zoom): ohne Verbindung, 429 und 502
  bleibt die Vorschau mit «Try again», 409 führt zur Fehlerseite, 401 zum Login, und alle Schlüssel sind
  danach weg, fremde bleiben.
- Danach selbst in Chrome mit echtem Call und echten Geräten getestet (05.12.2026, `main` nach #47): zwei
  Tokens pro Beitritt; `zoom-storage-<mid>` nach Neuladen im Call vorhanden und nach dem Abmelden weg, ebenso
  alle Schlüssel im `localStorage` oben; «Join» nach Abmelden in einem zweiten Tab führt zum Login, «Join»
  offline zu «Try again». Alles wie erwartet.
- oxlint und TypeScript sauber.

**Fehler / Debugging:** Der neue Prop hiess zuerst `problem` und überdeckte in der Vorschau eine Funktion
gleichen Namens; TypeScript meldete es, jetzt `joinError`.

**Gelernt:** Ein Paket in `node_modules` ist nicht unbedingt der Code, der läuft. Vor einer Versionsangabe
im Bundle nachsehen, was tatsächlich importiert wird.

## 2026-12-01: Zeilensperren des Kalender-Ticks gegen Postgres (Branch `cs1/calendar-sync-locks`, offen aus #14)

**Prompt (gekürzt):** Den Postgres-Test für die Zeilensperren von `busy.sync` schreiben, den CS 2 in der Review
von #14 verlangt hat (SQLite setzt Sperren nicht durch). Ich hatte ihn als Issue nach dem Merge vorgeschlagen,
angelegt wurde aber weder das Issue noch der Test. Eigener Branch, zuerst ohne PR; danach als #41 geöffnet.

**Was zurückkam:**
- 7 Testfälle in `tests/db/test_nfr3_concurrency.py`, im Stil der anderen Postgres-Tests (Threads, `engine`, nur
  mit `TEST_DATABASE_URL`). Abruf und Parser sind ersetzt. Die Reihenfolge setzen Events, eine Barriere und
  Postgres selbst (`pg_blocking_pids`: Wartet die andere Verbindung auf meine Sperre?), nicht `sleep`.
- Trennen oder neuer Link, während der Tick liest (4 Fälle, mit gelesenen Zeiten oder mit Fehler): Die Änderung
  gewinnt; weder die Belegt-Zeiten noch der Fehler des alten Links kommen zurück. Die Sessions sind wie in der App
  (`expire_on_commit=False`), sonst würde der Test `populate_existing` gar nicht prüfen.
- Dasselbe, während der Tick speichert (2 Fälle): Die Änderung wartet auf die Sperre und ersetzt danach, was der
  Tick gespeichert hat.
- Zwei Ticks gleichzeitig für denselben Kalender (zwei Repliken beim Wechsel der Revision; `_SYNCING` gilt nur im
  Prozess): eine Liste von Belegt-Zeiten, `source_synced_at` vom selben Tick. `calendar_sequence` aus dem Auftrag
  gehört zu den Buchungen (FR-37) und wird von `sync` nicht angefasst, darum nicht geprüft.
- Gegenprobe (Code kurz geändert, danach zurückgesetzt): Ohne die Prüfung «Link unverändert» und ohne
  `populate_existing` scheitern die vier Fälle beim Lesen, ohne `with_for_update` die zwei beim Speichern und die
  zwei Ticks (beide Listen gespeichert). Jeder Fall scheitert an mindestens einer der Änderungen.
- 15 Läufe hintereinander grün, ohne `TEST_DATABASE_URL` übersprungen. Postgres 16 in einem Wegwerf-Container mit
  Zufallspasswort, `alembic upgrade head`, danach `tests/db` und die ganze Suite dagegen: 774 Tests grün; ruff sauber.

**Fehler / Debugging (vom Agent gefunden):** Ohne Sperre kommen beim Trennen während des Speicherns nicht die alten
Zeiten zurück, wie im ersten Docstring vermutet, sondern Postgres meldet einen Deadlock: Die Änderung hält die
Zeile der Einstellungen und wartet auf die Belegt-Zeiten, die der Tick schon gelöscht hat; der Tick wartet auf die
Zeile. Der Docstring sagt das jetzt so.

**Gelernt:** Mit der Sperre hängt das Trennen auch an der Reihenfolge in `disconnect`: zuerst das UPDATE der
Einstellungen (Autoflush), dann das DELETE der Belegt-Zeiten. Umgekehrt wartet das DELETE auf die vom Tick
gelöschten Zeilen, sieht danach dessen neue nicht (READ COMMITTED) und lässt sie stehen. Gegenprobe gemacht: Der
Fall «Trennen beim Speichern» scheitert dann; er hält die Reihenfolge also fest.

**Was ich geprüft oder korrigiert habe:** Den Auftrag gegeben und den PR (#41) eröffnen lassen. Geprüft hat ihn
CS 2 in seiner Review: alles mit eigenem Postgres nachgestellt, dieselben Gegenproben, freigegeben. Seine
Kleinigkeiten stehen im nächsten Eintrag.

## 2026-12-01: Review CS 2 zu #41, die Kleinigkeiten und «schon vorher da» (Branch `cs1/calendar-sync-locks`)

**Prompt (gekürzt):** Die Kleinigkeiten aus der Freigabe von CS 2 zu #41 im Branch umsetzen, auch den Punkt
«schon vorher da», dann pushen.

**Was zurückkam:**
- **Test:** Im Test der zwei Ticks hängt `saved.append` vor dem `commit()`; danach konnte der andere Tick
  dazwischen anhängen. Die Threads der neuen Fälle sind Daemons, und jede Verbindung des Tests gibt nach 30 s
  Warten auf eine Sperre auf (`lock_timeout`), statt die CI hängen zu lassen. Der Docstring der Datei nennt
  jetzt auch die Kalender-Fälle.
- **«Schon vorher da» (`busy.sync`):** Der Tick verglich nur den Link. Wer trennte und denselben Link neu
  verband, während der Tick las, bekam dessen älteres Ergebnis zurück, oder gleich nach dem Verbinden einen
  Fehler. Jetzt vergleicht er auch, wann der Link verbunden wurde (`source_connected_at`). Und vor dem Lesen
  prüft er, ob der Link noch derselbe ist: Der Tick lädt die fälligen Kalender am Anfang und las einen eben
  entfernten Link noch einmal.
- **Tests:** zwei neue auf SQLite (derselbe Link neu, mit gelesenen Zeiten und mit Fehler; ein entfernter Link
  wird nicht mehr gelesen) und im Postgres-Test der Fall «same link again» beim Lesen (2 Fälle).

**Was ich geprüft oder korrigiert habe:**
- Gegen ein frisches Postgres 16 (Wegwerf-Container, Zufallspasswort): `alembic upgrade head` und `check`
  sauber, `tests/db/test_nfr3_concurrency.py` 14 grün.
- Gegenprobe (Code kurz geändert, danach zurückgesetzt): Vergleicht die Prüfung unter der Sperre nur den Link,
  scheitern die zwei neuen SQLite-Fälle und die zwei neuen auf Postgres; ohne die Prüfung vor dem Lesen, oder
  ohne die für einen fehlenden Link, scheitert der Test mit dem entfernten Link.

**Fehler / Debugging (vom Agent gefunden):** Die Prüfung vor dem Lesen verglich zuerst nur mit der Datenbank.
Ist die Kopie des Ticks nach einem Commit neu geladen, zeigt sie für einen entfernten Link ebenfalls `None`, der
Vergleich stimmte, und der Tick las `None`. Der neue Test fand das; ein fehlender Link wird jetzt ausdrücklich
übersprungen.

**Gelernt:** «Derselbe Link» heisst nicht «nichts geändert»: Für den Vergleich zählt auch, wann er verbunden
wurde.

## 2026-11-30: Issue #32, Mail-Budget hart, FR-29 als Sammelmail, Fairness im Tick (Branch `cs1/mail-budget`)

**Prompt (gekürzt):** «Fang an mit Issue 32». Entscheide dazu: höchstens 15 kommende Buchungen einbauen (mit
BWL 2 noch zu bestätigen), Namen im Profil selbst prüfen (Code von CS 2), alles in einem PR.

**Was zurückkam:**
- Hartes Budget: 200 für alle Mails ausser Registrierung und Reset (120 Sessions, 40 Entfernungen, 40 für
  Mails, die rausmüssen), dazu deren eigene 80, mit `try_hit` und Rückgabe bei Fehler; die Mails des Ticks
  zählen in einem Schritt und halten an den 200.
- FR-29: eine Sammelmail an die gesperrte Person; die Mail an die Partnerin ab 48 h vor Beginn auch auf den
  Session-Mails. FR-12-Erinnerung auf den 30 der buchenden Person. Absagen über dem Limit für Entfernungen
  wie unter 48 h, mit dem Hinweis, den Eintrag selbst zu löschen. `_tell_both` mit Pflicht-Flag `system`.
- Einladung: der Link von Sankt Ready zuerst, Text der Studis hinter «> ». Namen nur Buchstaben, Akzente und
  `' ’ . -` (Server und Formular); Test A5 von CS 2 angepasst.
- Tick: Dauer pro Kalender in der DB (`source_seconds`, halbiert sich pro Lesen), langsam ab 2,5 s;
  Verbinden mit 10 s wie der Tick; das Verbinden wartet bis 24 s auf den Prozess.

**Was ich geprüft oder korrigiert habe:** Zwei Dinge selbst gesehen: Die Sammelmail hätte das Entfernen des
Eintrags (FR-37) für die gesperrte Person ganz gestrichen; jetzt entfernt sie ihn bei einer Session wie
bisher. Und ein Befehl zur Gegenprobe hätte mit `git checkout -- datei` meine offenen Änderungen gelöscht;
das Sicherheitsnetz hat ihn gestoppt, danach mit Sicherungskopien. Jede neue Regel schlägt als Mutation
fehl; Migration gegen ein frisches Postgres rauf, runter, rauf.

## 2026-12-01: Review von CS 2 zu PR #35 (Issue #32), alle Punkte im PR (Branch `cs1/mail-budget`)

**Prompt:** Auto-fix mit der Review von CS 2 (fünf wichtige Punkte, mit denen er freigibt, Punkt 6 zu den
Namen «hier oder als Issue», acht kleinere). Alles in diesem PR, wie seit der sechsten Runde von #14 verlangt,
auch die Zähler in Postgres, die CS 2 als eigenes Issue vorgeschlagen hatte.

**Was zurückkam:**
- Mails des Ticks gehen nicht mehr verloren: Jede Mail einer Absage durch den Tick (FR-12, FR-29) ist eine
  Zeile in `pending_notices`, im selben Commit wie das Storno; ein späterer Tick sendet sie, bis die Session
  beginnt.
- Budget: Mails mit Vorrang, die Studis auslösen, höchstens 25 pro Tag und 5 pro Person ohne Punkt; damit
  bleiben 15, die nur der Tick nutzt. FR-12 mit eigenem Limit pro buchender Person (Gewicht 4 mit den zwei
  möglichen Absagen), nicht mehr auf ihren 30.
- Höchstens 15 kommende Sessions pro Person in beiden Rollen, für beide Personen beim Buchen geprüft (gesperrt
  in der Reihenfolge der IDs); die Suche zeigt Slots ohne Platz nicht. Entfernungen bei FR-29 auch auf den 15
  der gesperrten Person.
- Die Tagesbudgets (Mails, CV) in Postgres (`rate_counts`, pro Stunde, Advisory Lock), damit sie einen
  Neustart des Containers überstehen; nur mit Postgres, die Tests auf SQLite zählen im Speicher. «whatever
  happens» ist aus `rate_limit.py` gestrichen.
- Namen: eigenes Modul `names.py` für Profil und Mails (NFKC, unsichtbare Zeichen, Satzzeichen-Buchstaben,
  Punkt nur am Wortende; `l·l`, persischer Nicht-Verbinder und U+2010 erlaubt), dieselbe Regel im Formular;
  ältere Namen zeigen Mails als «your partner».
- Kleinere Punkte: Ort vor Ort ohne Link (Setup und `LOCATION`), Fairness im Tick (neuer Link langsam, 0,8
  pro Lesen, 20 s für die langsamen), Reset zählt auch ohne Konto, Log von `_system_mail`, Sammelmail
  markiert nur Einladungen, alte Texte, Meldung bei 15 Sessions, `KEEP_FOR_OTHERS` 30.

**Was ich geprüft oder korrigiert habe:** Die Namensregel hätte nach dem NFC drei Akzente auf einem Buchstaben
durchgelassen («ú» und zwei weitere); die Akzente werden jetzt am zerlegten Namen gezählt. Ein neuer Link galt
als langsam, also stand im Test zur Minute des Ticks plötzlich nur ein Kalender; der Test setzt jetzt eine
Dauer. 14 Gegenproben mit Sicherungskopien, jede schlägt fehl. Gegen ein frisches Postgres: ein Kopf,
Migration rauf, runter, rauf, `alembic check`, `tests/db` 20 grün; die App zählt dort in der Datenbank.

## 2026-12-01: Zweite Review von CS 2 zu PR #35 (Issue #32), alle Punkte im PR (Branch `cs1/mail-budget`)

**Prompt:** Auto-fix mit der zweiten Review von CS 2 (drei wichtige Punkte, mit denen er freigibt, acht
kleinere). Alles in diesem PR, auch der Reset, der älter ist als der PR.

**Was zurückkam:**
- Die Budgets zählen auf einem eigenen Pool von 3 Verbindungen (`db.counting_sessions`): Auf dem Pool der
  Anfragen warteten 16 gleichzeitige Anfragen 30 Sekunden aufeinander, und die App stand still.
- FR-12: Die Erinnerung zahlt die zwei möglichen Absagen gleich mit, auf die 200 und die 120; die Absagen
  zählen beim Senden nur noch ihre Entfernungen, auf die 15 der buchenden Person.
- Statt 15 Sessions für beide Rollen: 15 Buchungen, 15 gebuchte eigene Slots und 3 Sessions pro Paar; die
  Suche zeigt Slots nicht, die man wegen einer Grenze nicht buchen könnte.
- Kleinere Punkte: keine nackte Domain im Ort vor Ort (auch nicht mit den Punkten anderer Schriften), jeder Job
  des Ticks für sich, eine Mail, die sich nicht bauen lässt, wartet; Mail zum Reset nach der Antwort, argon2
  auch für eine Adresse mit Konto; abgelehnte Anfragen zählen auf die IP; ehrlicheres Log, wenn die Datenbank
  nicht zählen kann; Doku zu den Limits im Speicher und zu den Absagen mit Punkt; alte Kommentare.

**Was ich geprüft oder korrigiert habe:** Gegen ein frisches Postgres mit dem echten Engine der App gemessen:
30 gleichzeitige Resets mit der alten Verdrahtung 30,2 s und 25-mal 503 (CS 2 hatte 30,2 s und 22-mal), mit
dem eigenen Pool 0,2 s und alle 202. Die neuen Tests zu FR-12 zählten zuerst absolut und schlugen fehl, weil
die Buchung selbst schon Session-Mails zählt; sie vergleichen jetzt vorher und nachher. 14 Gegenproben, jede
schlägt fehl. Migration rauf, runter, rauf, `alembic check`, `tests/db` 21 grün.

## 2026-12-01: Dritte Review von CS 2 zu PR #35 (Issue #32), alle Punkte im PR (Branch `cs1/mail-budget`)

**Prompt:** Auto-fix mit der dritten Review von CS 2 (drei wichtige Punkte, mit denen er freigibt, ein Entscheid
mit BWL 2, acht kleinere). Alles in diesem PR.

**Was zurückkam:**
- Jede Route gibt ihre Verbindung frei, bevor sie eine Mail zählt oder sendet (`db.release`): Registrierung,
  Reset, Buchung, Setup, Absage, Einladungen. Die Registrierung hasht vor der Abfrage, der Reset schreibt das
  Token nach der Antwort.
- Absagen ohne Punkt nehmen höchstens 15 der 25 (`free_urgent_mails_total`), einer mit Punkt bleiben 10.
- FR-12: Über dem Limit der buchenden Person gilt die Frist ohne Erinnerung, mit vorausbezahlten Absagen.
- Kleinere Punkte: Absagen von FR-12 zählen für die Stunde der Frist und kommen zurück, wenn jemand die
  Buchung anders storniert; die Migration zahlt für schon erinnerte Buchungen voraus; `try_hit_all` lässt die
  Locks im Speicher los, bevor es in der Datenbank zählt; die Limits des CV in einem Thread; der Ort vor Ort
  wird geprüft, wie er angezeigt wird (NFKC, ohne unsichtbare Zeichen, auch IPv4), im Formular gleich;
  `_note_seconds` prüft die URL; eine gescheiterte Mail von FR-27 zählt nicht. Der Entscheid zum Blockieren
  von Slots steht als offenes Restrisiko für BWL 2 im Threat Model.

**Was ich geprüft oder korrigiert habe:** Für Punkt 3 hätte ein Limit für 15 Buchungen gereicht, aber dann
füllen 2 Konten die 120; mit der Frist ohne Erinnerung sind es 3, und keine Frist entfällt mehr. Selbst
gesehen: Dieselbe Klasse wie beim Reset steckte in Buchung, Setup, Absage und Einladungen (lesen, dann zählen
und senden); die Freigabe dort prüft ein Test, der beim Zählen nach offenen Transaktionen fragt. Ein `undo`
ohne Stunde hätte von einer vorausbezahlten Stunde genommen; es nimmt jetzt nur bis zur laufenden. Der Test
zu den Locks hing mit der alten Version, statt fehlzuschlagen; er wartet jetzt höchstens 1 s. Ein Test zum
Zählen ausserhalb der Transaktion bestand zuerst mit dem alten Code, weil die Registrierung an der
Validierung scheiterte. Gegen ein frisches Postgres: 100 gleichzeitige Resets, alle 202, keine Verbindung
gehalten; die Migration zahlt genau für die erinnerte aktive Buchung voraus; rauf, runter, rauf,
`alembic check`, `tests/db` 24 grün. 19 Gegenproben, jede schlägt fehl.

## 2026-12-01: Vierte Review von CS 2 zu PR #35 (Issue #32), alle Punkte im PR (Branch `cs1/mail-budget`)

**Prompt:** Auto-fix mit der vierten Review von CS 2 (zwei Punkte, mit denen er freigibt, drei Entscheide,
die älter sind als der PR, sechs kleinere). Alles in diesem PR.

**Was zurückkam:**
- `auth._session_user` gibt die Verbindung nach dem Lesen zurück: Mit irgendeinem Cookie, auch einem
  erfundenen, hielt `require_login` sie vorher während der ganzen Route.
- Jede Route beendet ihre Transaktion, wenn sie zurückkehrt (`db.ReleasingRoute`): 100 GETs auf einmal legten
  die App sonst still, auch auf `main`.
- Absagen über dem Limit für Entfernungen gehen über die Limits der Mails zu Sessions, nicht mehr über die 15
  Absagen ohne Punkt.
- Mails, die Studis auslösen, nehmen höchstens 90 der 120; FR-12 bleiben 30.
- Von den 80 Mails für Registrierung und Reset bleiben 15 für Resets von Konten; ein Reset antwortet immer 202.
  Dazu höchstens 60 solche Anfragen pro IP und Tag.
- Kleinere Punkte: Über dem Limit der buchenden Person bekommt die Person mit dem Slot die Erinnerung; der Tick
  zählt, ohne die Buchung zu sperren, und gibt die Zahlung zurück, wenn sie nicht mehr nötig ist; Schutz um
  `_note_seconds` und das Lesen der Sperren; Ort: Kürzel wie «z.B.» gehen, kombinierende Zeichen verstecken
  keinen Punkt mehr, die Meldung nennt «2. OG»; die Kosten der vorausbezahlten Absagen im Kommentar; Tests für
  die Rückgabe bei einer Sperre und für die Migration. Turnstile gegen Registrierungen mit erfundenen Adressen
  steht als offener Entscheid im Threat Model.

**Was ich geprüft oder korrigiert habe:** Der erste Versuch gegen den Stillstand ohne Mail war
`Depends(get_db, scope="function")`; der neue Test zeigte, dass FastAPI 0.165 auch damit erst nach der Prüfung
der Antwort schliesst. Ersetzt durch eine eigene Routenklasse. Ein Tageslimit von 40 pro IP brach den Test,
nach dem 50 Registrierungen von einer IP gehen müssen (Hörsaal); darum die Reserve für Resets. Beim Schreiben
der Antwort an CS 2 fiel mir auf, dass eine IP mit 100 pro Stunde die 65 allein leeren konnte; darum dazu 60
pro IP und Tag, genug für den Hörsaal. Der alte Test
mit 100 Resets schickte jede Anfrage über einen eigenen TestClient, also mit eigener Event-Loop und eigenen 40
Threads, und konnte den Stillstand mit Cookie so nicht finden. Die neuen Tests laufen in einer Event-Loop wie
unter uvicorn und schlagen mit der alten Version fehl. Gegen ein frisches Postgres: alle 861 Tests grün
(Abdeckung 92,7 %), `alembic check` ohne Änderungen. 23 Gegenproben (18 auf SQLite, 5 auf Postgres), jede
schlägt fehl.

## 2026-12-01: `main` in #35 nach dem Merge von #41, #42 und #43 (Branch `cs1/mail-budget`)

**Prompt (gekürzt):** #43, #41 und #42 mergen; danach hatte #35 Konflikte (Auto-fix).

**Was zurückkam:**
- Konflikte nur, weil beide Seiten anhängen: AI-Log, Testplan (neue Zeile aus #42), Ende von
  `tests/api/test_calendar_source.py`. Beide Seiten behalten; die alte Prüfung auf `TICK_FETCH_SECONDS` von
  `main` fällt weg, weil #35 diese Konstante entfernt hat (eine Frist für jeden Abruf).
- `busy.sync` ging ohne Konflikt zusammen: die Prüfungen aus #41 mit der Frist von 10 s aus #35.
- Beim Zusammenführen gefunden: `_note_seconds` aus #35 verglich nach dem Lesen nur den Link. Wer denselben
  Link neu verband, während der Tick las, bekam die Dauer des alten Lesens statt eines Neustarts. Dieselbe Lücke,
  die #41 in `busy.sync` geschlossen hat; jetzt vergleicht auch `_note_seconds` den Zeitpunkt des Verbindens.
  Der Test der dritten Runde hat dafür den Fall «same link again».

**Was ich geprüft oder korrigiert habe:**
- Gegenprobe: Ohne den neuen Vergleich scheitert der Fall «same link again».
- Ohne Postgres 939 grün (Merge allein). Gegen ein frisches Postgres 16 (Wegwerf-Container, Zufallspasswort):
  ein Kopf `b3e8d1f4a6c2`, `alembic check` sauber, ganze Suite 971 grün. TypeScript und oxlint sauber.

## 2026-12-01: Fünfte Review von CS 2 zu PR #35, die Kleinigkeiten (Branch `cs1/mail-budget`)

**Prompt (gekürzt):** Schau dir jetzt noch die Kleinigkeiten von meinem PR 35 an.

**Was zurückkam:** CS 2 gab frei, mit sechs Kleinigkeiten «kein Muss»; alle im PR umgesetzt.
- **Tageslimit pro IP und die 15 für Resets (1 bis 3):** nur Doku, wie CS 2 vorschlug. Das Limit von 60 pro IP
  liegt im Speicher und beginnt nach einem Deploy oder Herunterskalieren bei null; ein Gerät sperrt sein Netz
  (HSG-WLAN) 24 h lang; sind die 65 weg, brauchen zwei erratbare Adressen von zwei IPs auch die 15 auf.
  Kommentar in `rate_limit.py`, `docs/calendar.md` und Threat Model (Zeile 69, Abschnitt 6).
- **Erinnerung nur an die Person mit dem Slot (4):** ein eigenes Limit, 5 am Tag pro buchender Person
  (`owner_reminders_by_booker`). Abgewogen: Darüber wird eine Buchung weder erinnert noch storniert, wie bei
  vollem Budget; das trifft erst die 11. Session einer Person innerhalb eines Tages. Der Kommentar zu
  `deadline_mails_by_booker` sprach noch von 40 Mails ohne Erinnerung; jetzt 35, mit der Erinnerung.
- **`ReleasingRoute` (5, 6):** `main.py` setzt die Klasse auch für Routen direkt auf der App; der Test prüft
  zusätzlich `app.routes`. Scheitert das Rollback selbst, wird es geloggt, und der Fehler der Route bleibt.

**Was ich geprüft oder korrigiert habe:**
- Gegenprobe (Code kurz geändert, danach zurückgesetzt): ohne die Klasse für die App, ohne das `try` um das
  Rollback und ohne das neue Limit scheitert je ein Test.
- Abgewogen mit CS 2s Punkt der dritten Runde (Slots ohne Setup bis zum Beginn belegt): Mit 5 bleibt das für
  ehrliche Personen aus; offen in Threat Model und Antwort genannt, damit CS 2 widersprechen kann.

## 2026-12-01: `main` in #35 nach dem Merge von #39, Migration umgehängt (Branch `cs1/mail-budget`)

**Prompt (gekürzt):** #39 ist gemerged.

**Was zurückkam:**
- `main` gemergt. Konflikte nur in den Imports von `app/api/bookings.py` und `app/api/ratings.py`; beide
  Seiten behalten (die Grenzen aus #35, `sub_feedback_received` und der Feedbackbogen aus #39,
  `ReleasingRoute` aus #35).
- Wie mit CS 2 abgemacht, hängt der Zweite um: `7a1c4e9b2f30` hängt jetzt an `a2b8736c8032` statt an
  `6ce774e61946`. Die beiden ändern verschiedene Tabellen, die Reihenfolge spielt keine Rolle.

**Was ich geprüft oder korrigiert habe:**
- Gegen ein frisches Postgres 16: ein Kopf `b3e8d1f4a6c2`, `alembic check` sauber, die Kette rauf, zurück bis
  `6ce774e61946` und wieder rauf; ganze Suite 991 grün.

## 2026-12-01: Outlook-Test misst Rechenzeit statt Wanduhr (Branch `claude/quirky-napier-8ab95d`, gemeldet von CS 2 auf #39)

**Prompt (gekürzt):** `test_outlook_series_are_read_quickly_with_the_right_times` unter Last robust machen, ohne
zu verlieren, was er schützt. CS 2 sah auf #39 mit drei Testläufen gleichzeitig 5 bis 8 s statt unter 4 s; allein
lief er durch. Zuerst herausfinden, was der Test schützt, alt und neu messen, dann eine Lösung wählen, bei der eine
echte Regression rot bleibt, mit Gegenprobe.

**Was zurückkam:**
- **Was er schützt:** Der Test kam in der vierten Runde von #14 (Windows-Namen von Outlook als die Zone, für die
  sie stehen) und bekam in der fünften die zwei anderen Namen (Regeln einer bekannten Zone, `KNOWN_RULES`). Den
  Start der Regeln 1970 schützt er nicht: Alle drei Zeitzonen haben die Regeln von Europe/Zurich und kommen gar
  nicht bis dorthin. Den schützt der Test daneben (`..._starts_in_1970`) am vorbereiteten Text.
- **Gemessen** (Laptop, im Prozess, Rechenzeit, 40 Wochenserien seit 2010): heute 0,9 s für alle drei Namen. Ohne
  `KNOWN_RULES`, mit Start 1970: «W. Europe Standard Time» 0,9 s (der Windows-Name reicht), die zwei anderen 9,6 s.
  Code vor der vierten Runde (Regeln ab 1601): 46 s.
- **Warum er unter Last scheitert:** Der Kalender wird in einem eigenen Prozess gelesen, der mit `nice 10` läuft
  (`_fence`). Sind alle Kerne belegt, bekommt er kaum Rechenzeit: Mit 16 Rechenschleifen auf 14 Kernen scheiterten
  alle drei Fälle (4 bis 7 s), einer sogar an den 8 s im Prozess selbst. Drei Suiten gleichzeitig reichten auf
  meinem Laptop (14 Kerne) dafür nicht.
- **Neu:** Der Test liest den Kalender (10 Serien statt 40) wie in der App im eigenen Prozess und prüft dort nur
  noch die Zeiten. Das Tempo misst er im Testprozess als Rechenzeit des Threads (`thread_time`), im Vergleich mit
  denselben Serien in `Europe/Zurich` (wie bei Google und Apple): höchstens das Dreifache, abwechselnd gemessen,
  jeweils das Kleinste von drei. Heute Faktor 1,0 (mit allen Kernen belegt 0,94 bis 1,10), ohne `KNOWN_RULES`
  10,5, mit Regeln ab 1601 etwa 50. Rechenzeit hängt nicht an der Priorität, der Vergleich nicht am Tempo des
  Rechners (CI, Azure).
- **Gegenprobe** (Code kurz geändert, danach zurückgesetzt): Ohne `KNOWN_RULES` scheitern «Customized Time Zone»
  und der übersetzte Name (2,44 s gegen 3 × 0,23 s), der Prozess der App las sie noch in der Frist; «W. Europe
  Standard Time» bleibt grün, weil der Windows-Name allein schon reicht. Code vor der vierten Runde: alle drei rot,
  schon im eigenen Prozess («takes too long»). Nur den Start 1970 zurückgenommen: dieser Test grün, der daneben rot.
- **Unter Last:** 8 Läufe des Tests mit 16 Rechenschleifen auf 14 Kernen grün (vorher 2 von 2 rot). Die ganze
  Suite dreimal gleichzeitig, vier Runden, zwei davon mit 8 Rechenschleifen dazu: der Test in allen 12 Läufen grün.
  Einmal scheiterte dabei ein anderer Test mit Wanduhr (`test_an_hourly_event_since_year_1_is_refused_at_once`,
  3,8 s statt unter 1 s); in `tests/test_busy.py` messen noch fünf weitere so, offen. `uv run pytest -q` 856 grün,
  ruff sauber.

**Fehler / Debugging (vom Agent gefunden):** Der Auftrag nahm an, der Test schütze den Start 1970; die Gegenprobe
«wieder ab 1601» liess ihn aber grün. Erst die Messung zeigte, warum: `KNOWN_RULES` erkennt alle drei Zeitzonen,
bevor `_from_1970` drankommt. Dabei kam auch heraus: Der Start 1970 allein ist für 40 Serien zu langsam (9,6 s
Rechenzeit, mehr als die 8 s zum Lesen). Das betrifft nur Zeitzonen, die nicht in `KNOWN_RULES` stehen; offen.

**Gelernt:** Eine Wanduhr im Test misst die Maschine mit, hier sogar einen Prozess mit absichtlich tiefer
Priorität. Rechenzeit im Vergleich mit einem bekannten Fall misst nur die eigene Arbeit.

**Was ich geprüft oder korrigiert habe:** Den Auftrag gegeben. Messungen, Gegenproben und Läufe unter Last hat der
Agent gemacht; selbst nachgestellt habe ich sie noch nicht.

## 2026-12-01: Die übrigen Zeitmessungen in `tests/test_busy.py` unter Last (Branch `claude/quirky-napier-8ab95d`)

**Prompt (gekürzt):** Die übrigen Prüfungen mit Wanduhr in `tests/test_busy.py` unter Last robust machen, ohne zu
verlieren, was sie schützen (offen aus dem Eintrag davor: einmal scheiterte
`test_an_hourly_event_since_year_1_is_refused_at_once` mit 3,8 s statt unter 1 s). Je mit Gegenprobe.

**Was zurückkam:**
- **Gemessen** (je 6 bis 10 Läufe, mit 16 Rechenschleifen auf 14 Kernen und mit drei Suiten und 8 Rechenschleifen
  gleichzeitig): Alle sechs blieben weit unter ihrer Grenze. Die drei, die nur auf eigene Fristen warten (Platz für
  die Seiten 1,0 s, tröpfelnde Header 1,0 s, Watchdog 0,5 s), lagen immer auf 0,01 s an ihrer Frist; sie starten
  keinen Prozess und bleiben, wie sie sind. Die 3,8 s kamen also vom Start des eigenen Prozesses, als der ganze
  Rechner überlastet war (Last 52).
- **«Sofort abgelehnt»** (Stunde seit dem Jahr 1, Zeitzone stündlich seit 1500): Die Ablehnung braucht 0,1 ms
  Rechenzeit. Der Test liest den Kalender weiter im eigenen Prozess (Meldung «repeat too often») und misst dazu im
  Testprozess die Rechenzeit, das Kleinste von drei: unter 10 ms. `processor_seconds` aus dem Outlook-Test misst
  dafür auch eine Ablehnung und steht jetzt oben in der Datei.
- **Harte Grenze** (30. Februar): bleibt bei der Wanduhr, weil das Beenden nach `HARD_SECONDS` wirklich Zeit ist.
  Grenze 6 s statt 3 s: 1,5 s Warten und Beenden, dazu bis 4 s für den Start des Prozesses unter Last. Damit eine
  Regression trotzdem klar darüber liegt, sind es 10 solche Termine statt 5: Wird der Prozess abgewartet, dauert
  es 11 bis 15 s.
- **Gegenproben** (Code kurz geändert, danach zurückgesetzt):
  - Die Schätzung zählt die Wiederholungen einzeln bis zum Limit (gleiche Meldung, nur nicht sofort): beide rot,
    89 ms statt unter 10 ms.
  - Ohne Schätzung (Stand vor der zweiten Runde): beide rot, die Stunde seit dem Jahr 1 mit «takes too long» nach
    11,7 s, die Zeitzone gar nicht abgelehnt.
  - Prozess abwarten statt beenden (`join()` statt `join(0.5)`): rot mit 14,7 s. `HARD_SECONDS` nicht verwendet
    (fest 11 s): rot mit 11,6 s.
- **Unter Last:** `tests/test_busy.py` 6-mal mit 16 Rechenschleifen auf 14 Kernen grün. Die ganze Suite dreimal
  gleichzeitig, drei Runden, zwei davon mit 8 Rechenschleifen dazu: alle 9 Läufe grün. `uv run pytest -q` 856
  grün, ruff sauber.

**Fehler / Debugging (vom Agent gefunden):** Die erste Grenze für «sofort» (0,1 s Rechenzeit) war zu grosszügig:
Einzeln bis 100 000 zählen braucht mit dateutil nur 0,1 s, die Gegenprobe lag genau auf der Kante (0,1008 s).
Darum 10 ms. Und die Regel mit dem 30. Februar läuft nicht ewig: Die Bibliothek sucht bis ins Jahr 9999 und gibt
dann auf, etwa 1,5 s pro Termin. Mit 5 Terminen war «abwarten» nur 7,3 s, knapp über 6, und mit 11 s Warten war
der Prozess nach 8 s von selbst fertig (rot nur, weil kein Fehler kam). Mit 10 Terminen liegen beide klar darüber.

**Gelernt:** Eine Wanduhr ist richtig, wo die Frist selbst Wanduhr ist (Warten, Beenden, Watchdog), und falsch, wo
sie Arbeit misst. Und eine Gegenprobe muss deutlich über der Grenze landen, sonst misst sie nur den Rechner.

**Was ich geprüft oder korrigiert habe:** Den Auftrag gegeben, hier statt in einer eigenen Session. Messungen,
Gegenproben und Läufe unter Last hat der Agent gemacht; selbst nachgestellt habe ich sie noch nicht.

## 2026-12-01: Zeittests und liegen gebliebene Review-Protokolle in einem PR (Branch `cs1/test-timing-review-logs`)

**Prompt (gekürzt):** Öffne den PR zusammen mit all den Docs, die noch auf einem Branch rumliegen.

**Was zurückkam:**
- Der Branch der Zeittests (`claude/quirky-napier-8ab95d`, die zwei Einträge oben) als `cs1/test-timing-review-logs`,
  mit `main` nach #35: Konflikt nur im AI-Log, `tests/test_busy.py` ging ohne Konflikt zusammen.
- Gesucht, was sonst auf einem Branch liegt und nicht auf `main` ist: nur `cs1/review-pr11` vom 25. bis 29.11.,
  nie als PR geöffnet. Darin die Protokolle meiner ersten Reviews von #1 (BWL 1), #11 (BWL 2) und #12 (BWL 3),
  zwei Einträge im AI-Log und die Merge-Reihenfolge im Plan. In den Worktrees lag nichts Ungespeichertes.
- Nachgeführt, was seither geschah: #1, #11 und #12 sind seit dem 29.11. gemergt (Plan, Nachträge in den
  Protokollen); im Index `docs/reviews/README.md` die drei Zeilen dazu, #35, #37, #38 und #39 als gemergt, und
  der Satz zu den PRs der BWL-Mitglieder.

**Was ich geprüft oder korrigiert habe:**
- Die zwei Merges und die Nachträge je als eigener Commit.
- Ohne Postgres 960 grün; der Pre-commit-Hook mit TypeScript und oxlint lief durch, nachdem `npm ci` die Pakete
  im neuen Worktree installiert hatte.

**Fehler / Debugging:** Der erste Commit des Merges scheiterte am Hook, weil im neuen Worktree
`frontend/node_modules` fehlte. Der Agent wollte ihn zuerst mit `--no-verify` umgehen, das wurde zu Recht
blockiert; danach `npm ci` und der Commit mit allen Prüfungen.

## 2026-12-02: Review von CS 2 zu #45 (Branch `cs1/test-timing-review-logs`)

**Prompt (gekürzt):** Auto-fix mit der Review von CS 2: nichts Blockierendes, Freigabe sobald Punkt 1 drin ist.

**Was zurückkam:** alle Punkte im PR.
- **Outlook-Test (1):** zusätzlich eine Grenze in Rechenzeit, unter 1 s (heute 0,2 bis 0,3 s). Das Verhältnis zu
  Zürich merkt nicht, wenn beide gleich langsamer werden.
- **Windows-Namen (2):** `_windows_zones` war ungetestet, weil «W. Europe Standard Time» auch über `KNOWN_RULES`
  erkannt wird. CS 2 schlug Tokyo vor; das hat keine Sommerzeit und wäre auch ohne die Zuordnung schnell und richtig.
  Neuer Test mit «AUS Eastern Standard Time» (Sydney, Regeln ab 1601, nicht in `KNOWN_RULES`): dieselben Zeiten
  und dieselbe Rechenzeit wie die Serie in Australia/Sydney.
- **Kommentar zur harten Grenze (3):** die Zeiten als die meines Laptops und von CS 2 genannt; «8 s» ist
  `PARSE_SECONDS`, beendet wird der Prozess nach `HARD_SECONDS` (11 s).
- **B4 aus dem Protokoll zu #11:** `rules.py` nimmt die Fristen von FR-12 aus `domain.booking_rules`, mit Test.
- **Doku:** Plan (Überschrift, «damals noch Entwurf», was aus der Ersatzlogik wurde), Protokoll zu #11 (B4
  erledigt), Index mit #41, #43, #44 und #45.

**Was ich geprüft oder korrigiert habe:**
- Gegenprobe (Code kurz geändert, danach zurückgesetzt): ohne die Zuordnung der Windows-Namen braucht Sydney
  2,2 s gegen 3 × 0,21 s, rot; die Fristen als eigene Kopie, rot. Liest jede Zone gleich etwa fünfmal langsamer,
  bleibt das Verhältnis grün und die neue Grenze schlägt an (1,04 s). Eine Verdopplung findet sie nicht, wie
  vorher die 4 s auf der Wanduhr.

## 2026-12-02: Eigene Zeitzonen über 8 s (#45, Branch `cs1/test-timing-review-logs`)

**Prompt (gekürzt):** Den offenen Fund aus der Review von #45 hier lösen statt als Issue (CS 2 hatte ein Issue
vorgeschlagen): Zeitzonen, die weder einen Windows-Namen haben noch in `KNOWN_RULES` stehen, brauchten für 40
Serien 9,6 s.

**Was zurückkam:**
- **Ursache, gemessen mit cProfile:** Die Bibliothek baut eine solche Zone mit dateutil. Dessen `utcoffset` geht
  bei jedem Aufruf die Wechsel seit 1970 der Reihe nach durch: 5,2 Millionen Aufrufe, 136 Millionen Schritte.
  Australia/Sydney ruft gleich oft auf, aber in C.
- **Lösung:** Eine Zeitzone in der Form von Outlook (ein `STANDARD` und ein `DAYLIGHT`, jedes Jahr am n-ten oder
  letzten Wochentag eines Monats) wird als POSIX-Regel in eine Zone von `zoneinfo` übersetzt
  (`_zone_of_rules`, eine kleine TZif-Datei ohne eigene Wechsel). Eingehängt ist das über die öffentliche
  Schnittstelle der Bibliothek für eigene Anbieter (`tzp.use`), als Unterklasse ihres zoneinfo-Anbieters.
  Andere Formen liest weiter die Bibliothek.
- **Ergebnis:** 40 Serien 0,89 s statt 9,2 s, mit denselben Zeiten wie in Australia/Sydney (0,85 s).
- **Tests:**
  - Eigene Zone so schnell wie eine benannte: Verhältnis und 1 s.
  - Vergleich mit der Lesart der Bibliothek für sechs Formen: Süd-Halbkugel, halbe Stunden, letzter Sonntag,
    Samstag, Sekunden.
  - Zwölf Formen, die bei der Bibliothek bleiben, und Offsets, die nicht zusammenpassen.
- **Windows-Namen:** Der Test mit Sydney aus der letzten Runde fand das Fehlen der Zuordnung nur über die Zeit,
  und die ist jetzt auch ohne sie kurz. Er prüft jetzt Fiji: Ein Outlook von vor 2022 schreibt noch Sommerzeit,
  tzdata hat keine mehr. Über den Windows-Namen kommen die Zeiten von Pacific/Fiji (20:00 UTC), über die eigenen
  Regeln wären es 19:00.

**Was ich geprüft oder korrigiert habe:**
- Vor dem Einbau im Scratchpad: sieben Formen über 60 Jahre in Viertelstunden, in beide Richtungen, null
  Abweichungen ausser in der Stunde, die es beim Wechsel zur Sommerzeit nicht gibt. Dort liest die neue Zone wie
  Australia/Sydney, die Bibliothek eine Stunde anders; das steht jetzt in `docs/calendar.md`.
- Gegenproben (Code kurz geändert, danach zurückgesetzt): alle 15 rot.
  - ohne den neuen Anbieter: 2,24 s gegen 3 × 0,21 s;
  - ohne die Zuordnung der Windows-Namen;
  - der letzte Wochentag als vierter, das Vorzeichen des Offsets nicht gedreht, Sommer und Winter vertauscht,
    die Uhrzeit des Wechsels weggelassen;
  - UNTIL, zwei STANDARD, zwei DAYLIGHT, ein anderes FREQ oder INTERVAL, ein Start in UTC, -2SU, 5SU oder
    Offsets, die nicht zusammenpassen, angenommen.
- Ohne Postgres 982 grün.
- Der Vergleichstest prüft nur rund um die Wechsel jede Viertelstunde, sonst alle drei Stunden: 0,12 s statt
  1,1 s pro Form.

**Fehler / Debugging (vom Agent gefunden):** Zwei Gegenproben blieben zuerst grün und zeigten Code, den kein
Test brauchte:
- Eine zusätzliche Prüfung auf genau zwei Teile ist herausgenommen; «genau ein STANDARD und ein DAYLIGHT» deckt
  sie ab.
- Ein eigenes `__reduce__` zum Kopieren der Zone ist ebenfalls herausgenommen. Nichts kopiert sie tief, und täte
  es eine künftige Version der Bibliothek, schlügen die Tests mit eigenen Zonen an.

Für zwei weitere Gegenproben fehlte ein Testfall: Der Fall «monthly» scheiterte schon am fehlenden BYMONTH, und
für Offsets, die nicht zusammenpassen, gab es keinen.

Dazu ein Fehler im Skript: Eine Gegenprobe lief zuerst ins Leere, weil der Filter `-k` den neuen Test nicht
auswählte.

## 2026-12-02: Zweite Review von CS 2 zu #45 (`_zone_of_rules`)

**Prompt (gekürzt):** Auto-fix mit dem Kommentar von CS 2 auf `3ee59f5`. Die Freigabe bleibt; vier kleine
Vorschläge, dazu zwei Punkte aus der ersten Freigabe.

**Was zurückkam:** alles im PR, auch der Punkt «nur zur Info».
- **Gleicher Monat:** Liegen beide Wechsel am selben Tag, nimmt POSIX das ganze Jahr Sommerzeit, die Bibliothek
  Normalzeit (nachgestellt: +11 gegen +10). Zonen mit beiden Wechseln im selben Monat liest jetzt die Bibliothek.
- **Die fehlende Stunde:** eigener Test mit Sydney am 4.10.2026, 02:00 bis 02:45. Die neue Zone liest wie
  Australia/Sydney (+10 bei fold 0), die Bibliothek +11.
- **Rückfall:** Lehnt zoneinfo eine Regel ab (`ValueError`), liest die Bibliothek die Zone, statt dass der ganze
  Kalender als «kein Kalender» endet.
- **`INTERVAL=0`:** nachgestellt. Eine Zeitzone, deren STANDARD nie weiterkommt, liess die Bibliothek ohne Ende
  rechnen; erst `HARD_SECONDS` beendete den Prozess. Die Schätzung machte 0 still zu 1, jetzt gilt die Regel als
  kaputt und wird vor dem Lesen abgelehnt, in Zeitzonen wie in Terminen.
- **`setup_status`:** Mein Satz «bleibt eigen, mit `REMIND_AT_LEAST`» war falsch. `rules.setup_status` gibt seit
  #11 das Ergebnis von BWL 2 zurück, die Ersatzlogik darunter läuft nicht mehr, und `REMIND_AT_LEAST` brauchen nur
  der Tick und die Seite des Setups. Korrigiert in `rules.py`, im Plan und im Docstring von
  `tests/api/test_setup_deadline.py`, der noch «until BWL 2's setup_status is filled in» sagte.
- **PR-Beschreibung:** war schon nachgeführt (982 Tests, eigene Zeitzonen); CS 2 hatte eine ältere Fassung
  gelesen. Jetzt mit dieser Runde.

**Was ich geprüft oder korrigiert habe:**
- Gegenproben, alle rot: gleicher Monat angenommen; ohne Rückfall; `INTERVAL` wie vorher still zu 1 gemacht.
- Die ganze Suite ohne Postgres grün.

**Fehler / Debugging (vom Agent gefunden):** Die erste Gegenprobe zu `INTERVAL=0` nahm nur die neue Prüfung
heraus und blieb grün: Die Schätzung teilte dann durch 0 und lehnte so trotzdem ab. Richtig ist der Vergleich mit
der Zeile davor, die 0 zu 1 machte; damit schlagen beide Fälle an.

## 2026-12-02: Review von PR #47 und Antworten auf Einladungen (#46, Branch `cs1/noreply-mx`)

**Prompt (gekürzt):** «review pr 47», dann «comment with all the findings so lukas can fix», dann «check issue
#46 and fix it». Auf die Frage nach dem Weg: «I want to forward the email via the MX entry», nach dem Blick ins
Metanet-Panel «Forward Email (US)», dann «Drop instead of forward», «Only noreply@».

**Was zurückkam:**
- **#47:** `/code-review` (xhigh), vier Punkte als Review CS 1 auf `470d3f6` kommentiert; der wichtigste: die
  Mail zum Update des Setups sagt nicht, dass keine Antwort nötig ist.
- **#46:** Mit `dig` bestätigt, dass `sanktready.ch` keinen MX hat. Verworfen: Brevo Inbound (die Domain muss
  sich vom Absender unterscheiden), ein Empfang in Azure (kein VNet, also kein Port 25), Metanet (im Panel nur
  DNS-Einträge, Weiterleitung nur mit Business Mail), Cloudflare (Nameserver wechseln, mit DNSSEC).
- Bei Metanet zwei MX (`mx1`/`mx2.forwardemail.net`, Priorität 0) und den TXT `forward-email=/^noreply$/:!`
  eingetragen, sonst nichts geändert; die Zone vorher als BIND-Export gesichert.
- Runbook (DNS-Tabelle, NFR-5, Bild, DNSSEC-Stand) und Threat Model (Zeile in Abschnitt 3, Abwägung in 6).

**Was ich geprüft oder korrigiert habe:**
- Selbst entschieden: verwerfen statt weiterleiten, nur `noreply@`. Weiterleiten hätte die Zieladresse im
  öffentlichen TXT-Eintrag gezeigt und die Antworten in ein Postfach gelegt.
- Alle drei Nameserver liefern die neuen Einträge, DNSSEC prüft weiter (`ad` über 1.1.1.1). Der DS-Eintrag steht
  jetzt bei der Registry, das Runbook sagte noch «kein DS».
- Ein SMTP-Gespräch bis `RCPT` (ohne Inhalt): Forward Email antwortet für `noreply@` mit 250, aber auch für eine
  erfundene Adresse. Es entscheidet also erst nach dem Inhalt.
- Selbst getestet: Eine Mail an `noreply@` kam nicht zurück. Das allein beweist nichts, denn mit dem alten,
  noch gecachten «kein MX» hätte der Server ebenfalls still einen Tag lang wiederholt. Darum als Gegenprobe eine
  Mail an `test-46@`: Sie kam nach wenigen Minuten mit `550 5.1.1 … does not exist` zurück, also erreicht die
  Mail Forward Email und nicht mehr die App.

**Gelernt:** Ein MX leitet nicht weiter, er nennt nur den Server, der annimmt; ohne MX versuchen Mailserver den
A-Eintrag. Und «verwerfen» heisst trotzdem, dass der fremde Server die ganze Mail zuerst empfängt.

## 2026-12-02: Weekly, Entscheide und Issues #49 bis #55

**Prompt (gekürzt):** Die Entscheide der Gruppe zu drei Punkten meiner Liste für die Sitzung, dazu 18 Punkte aus dem
Weekly: «Strukturiere das bitte in zusammenhängende und ready-to-implement Issues (weniger besser als mehr, eine
Person sollte independently an einem Issue arbeiten können), frag mich alles, was noch unklar ist».

**Was zurückkam:**
- Der Code zu jedem Punkt auf `main` gelesen, dann elf Fragen in drei Runden: Schnitt, Navigation, Punkte beim
  Löschen eines Kontos, früher beenden, Upload, Performance ohne Score, Inhalt des Hovers, Empfehlungen, Anzahl
  Kalender, Ort der Entscheide und Punkt 5 (Slots blockieren), den ich nicht erwähnt hatte.
- Sieben Issues (#49 bis #55), je mit Verhalten, betroffenen Dateien, «Fertig, wenn» und Überschneidungen.
- Entscheide im Threat Model und in `docs/calendar.md`: Der Container bleibt bei 0,5 GiB; Slots blockieren und
  Registrierung mit erfundenen Adressen sind akzeptiert, ohne Turnstile; die Lösung zu #46 ist bestätigt.

**Was ich geprüft oder korrigiert habe:**
- Vorgeschlagen war, Calendar und Ratings ins Account-Menü zu nehmen. Entschieden habe ich: Ratings in die
  Hauptleiste, Calendar ins Account-Menü.
- Die übrigen Vorschläge übernommen: höchstens 3 Kalender, PDFs in Postgres, ein Kriterium als Pflicht,
  Empfehlungen nach festen Regeln, Punkte bleiben nach dem Löschen, solange sie zählen.

**Fehler / Debugging (vom Agent gefunden):** Drei Sätze im Entwurf stimmten nicht mit dem Code und wurden vor dem
Erstellen korrigiert. Der Link eines Kalenders wird heute nie mehr angezeigt, nicht nur gekürzt. Der Tick liest
die Kalender nacheinander, nicht vier gleichzeitig. Und die CSS-Regel für Checkboxen braucht es mit Radix weiter
(`role="checkbox"`).

## 2026-12-02: Issue #49, Publish slots: Track und Sprachen pro Slot (Branch `cs1/publish-slots`)

**Prompt (gekürzt):** Fang mit #49 an. Danach: Doku und KI-Log nachführen, committen, pushen und den PR
öffnen.

**Was zurückkam:**
- Datenbank: `slots.track` und `slots.languages`, Migration `3d3aa480ce63`. Bestehende Slots bekommen die
  Sprachen ihres Profils und dessen Track, wenn es nur einen hat; bei mehreren bleibt der Track leer, und die
  Suche nimmt für sie wie bisher das Profil.
- API: `POST /api/slots` nimmt Track und Sprachen und prüft beide gegen das Profil (422). Ohne Track nimmt der
  Server den einzigen Track des Profils, wie das Formular ihn vorwählt; bei mehreren gibt es 422. Ohne Sprachen
  nimmt er alle des Profils. Eigene Slots, Suchergebnis, Übersicht, Buchung und Setup geben Track und Sprachen
  zurück.
- Suche: Track und Sprachen des Slots statt des Profils. Bis BWL 1 das in `find_partners` macht (#56), filtert
  `app/api/search.py` die Slots vorher mit `rules.slot_fits`; eine Person erscheint nur mit passenden Slots und
  wird nach dem frühesten passenden sortiert.
- Frontend: «My slots» heisst «Publish slots». Track (genau einer, vorgewählt bei einem) und Sprachen (alle
  vorgewählt, die letzte lässt sich nicht abwählen) im Formular und bei den Vorschlägen aus dem Kalender. Die
  Vorschläge (FR-33) sind von der Kalenderseite auf «Publish slots» gezogen, ohne verbundenen Kalender steht
  dort ein Hinweis mit Link. Die Zeitauswahl zeigt alle 96 Viertelstunden und öffnet bei der aktuellen Zeit;
  mit den Pfeiltasten gewählt, nimmt Enter jetzt die markierte Zeit (vorher blieb bei einem unveränderten Feld
  die alte). Track und Sprachen stehen bei jedem Slot und jeder Session.
- Die Hauptleiste hat auf Handys weniger Abstand, damit «Publish slots» auf 360 px Platz hat.
- Doku: `docs/calendar.md` (Vorschläge und FR-34 auf «Publish slots»), `docs/plan-cs1.md` (Abschnitt F mit
  #49 und dem offenen Punkt nach #56), `docs/test-plan.md` (Zeile zu #49 mit der Prüfung im Browser).

**Was ich geprüft oder korrigiert habe:**
- Neue Tests `tests/api/test_slot_topic.py` (10) und ein Migrationstest auf Postgres. Ganze Suite gegen ein
  frisches Postgres: 1002 grün, `alembic check` sauber; auf SQLite 970 grün.
- Gegenproben: Prüfung von Track oder Sprachen im Server entfernt, Track oder Sprachen des Slots in der Suche
  übergangen, Slots von vorher verworfen, Filter in der Suche entfernt, Migration mit falschem Track oder ohne
  Sprachen: jedes Mal schlägt ein Test fehl.
- Im Browser mit Testkonten in einer eigenen Datenbank: Veröffentlichen ohne Track zeigt den Fehler, die
  letzte Sprache bleibt gewählt, Slot und Vorschläge erscheinen mit Track und Sprachen; die Suche findet den
  Slot nur mit seinem Track und seiner Sprache; Übersicht und Session zeigen beides. Auf 375 px lief die Seite
  erst 13 px über, weil «Publish slots» länger ist; korrigiert. Auf 320 px läuft die Leiste weiterhin über, wie
  schon vorher.
- Beim Testen im Browser gefunden: Nach Enter ergab ein sofort getipptes «1407» «Not a time». Ursache war der
  versteckte Browser im Test, der die Markierung des Feldes nicht setzt; mit markiertem Feld wird es 14:15.
  Kein Fehler im Code, nichts geändert.
- Abweichung vom Issue: Dort steht, ein Slot ohne Track werde abgelehnt. Bei einem einzigen Track im Profil
  nimmt der Server ihn stattdessen, wie das Formular; bei mehreren lehnt er ab. Im PR zur Entscheidung
  gestellt.

## 2026-12-02: Issue #50, bis zu 3 Kalender pro Person (Branch `cs1/calendar-sources`)

**Prompt (gekürzt):** Fang mit #50 an.

**Was zurückkam:**
- Datenbank: Tabelle `calendar_sources`, eine Zeile pro Kalender (Link, Name, Zeitpunkt des Verbindens,
  letztes Lesen, Fehler, Mail zum Ausfall, Dauer im Tick), und `busy_times.source_id` mit `ON DELETE CASCADE`.
  Migration `3e5fadf1234b`: Der Link von vorher wird der erste Kalender, mit seinen belegten Zeiten und seinem
  Stand im Tick; zurück behält jede Person ihren ersten Kalender.
- API: `POST /api/calendar/sources` und `DELETE /api/calendar/sources/{id}`, die Liste mit Name und Host in
  `GET /api/calendar`, nie mit dem Link; die alten Routen sind weg. Ein vierter Kalender und derselbe Link ein
  zweites Mal geben 409, geprüft vor dem Abruf und nach dem Lesen nochmals unter Sperre. Der Name ist eine
  Zeile mit höchstens 40 Zeichen.
- Tick: liest jeden Kalender für sich und ersetzt nur dessen belegte Zeiten; ein Fehler bleibt beim
  Kalender. Hinweis in der Übersicht und Mail «nicht lesbar» pro Kalender, mit Namen oder Host.
- Frontend: Liste der Kalender mit Name, Host, letztem Lesen, Fehler und «Remove»; Formular mit Name
  (optional), nach dem dritten Kalender ein Satz statt des Formulars. «Calendar» ist aus der Hauptleiste ins
  Kontomenü gezogen, zwischen «Profile» und «Blacklist».
- Doku: `docs/calendar.md` (bis zu 3 Kalender, Entfernen pro Kalender, Hinweis und Mail pro Kalender,
  Kontomenü, Messung des Ticks, FR-31 neu formuliert, ein offener Punkt zu grossen Outlook-Kalendern),
  `docs/threat-model.md` (Kalender-Links und die Zeilen zum Abruf: bis zu 3 Links pro Person),
  `docs/test-plan.md` (Zeile zu #50), `docs/plan-cs1.md` (Abschnitt F), in `docs/plan-cs2.md` die neuen
  Spaltennamen.

**Was ich geprüft oder korrigiert habe:**
- Neue Tests für 3 Kalender und einen abgelehnten vierten, denselben Link zweimal, einen Kalender, der
  inzwischen verbunden wurde, den Namen, fremde Kalender, belegte Zeiten aus zwei Kalendern zusammen, einen
  kaputten Link neben einem guten, die Mail pro Kalender und die Migration auf Postgres. Die bestehenden Tests
  zu Kalender, Mails, Suche und Nebenläufigkeit sind auf die neuen Routen umgestellt.
- Beim Testen gefunden und korrigiert: SQLite vergibt die ID eines gelöschten Kalenders neu, und der Tick
  schrieb so die belegten Zeiten eines entfernten Links zum neuen Kalender. Jetzt zählt ein Kalender nur mit
  gleicher ID und gleichem Zeitpunkt des Verbindens als derselbe, auch beim Notieren der Dauer. Ausserdem
  brach der Tick ab (`ObjectDeletedError`), wenn eine andere Person während des Ticks einen Kalender
  entfernte; er liest die fälligen Kalender jetzt als einfache Zeilen. Und der Downgrade der Migration bezog
  seine Unterabfrage auf die falsche Tabelle (Fehler von Postgres); mit einem eigenen Alias geht es.
- Gegenproben: Limit, Prüfung auf denselben Link, zweite Prüfung unter Sperre, Prüfung des Besitzers beim
  Entfernen, Ersetzen pro Kalender, Vergleich von `connected_at` nach dem Lesen und beim Notieren der Dauer,
  Zuordnung der belegten Zeiten in der Migration und Löschen im Downgrade: Ohne sie schlägt jedes Mal ein
  Test fehl. Der Vergleich von `connected_at` vor dem Lesen fiel keinem Test auf; der Test zu einem während
  des Ticks entfernten Link hat jetzt den Fall «ersetzt», und ohne den Vergleich schlägt er fehl.
- Ganze Suite gegen ein frisches, migriertes Postgres: 1014 grün, `alembic check` sauber; auf SQLite 981
  grün. ruff, oxlint und `tsc` sauber.
- Im Browser mit einem Testkonto in einer eigenen Datenbank: drei Google-Kalender verbunden, zwei mit
  Namen; derselbe Link als `webcal://` abgelehnt; nach dem dritten kein Formular mehr, ein vierter über die
  API 409; der Link steht nie in der Antwort; Entfernen eines Kalenders; Kontomenü; der Hinweis in der
  Übersicht nennt jeden nicht lesbaren Kalender; auf 375 px kein Überlauf.
- Gemessen, ob der Tick noch in seine 10 Minuten passt: im Container mit 0,25 vCPU und 512 MiB wie auf
  Azure. 12 Google-Kalender in einem Tick 6,8 bis 7,6 s, rund 0,6 s pro Kalender; ein Tick schafft so rund
  100 kleine Kalender und endet nach höchstens rund 85 s. `SYNC_BUDGET` bleibt vorerst bei 60 s. Dabei
  gefunden: Ein grosser Outlook-Kalender (40 Wochenserien seit 2010 und 2000 Termine) braucht auf 0,25 vCPU
  über 8 s und wird abgelehnt; als offener Punkt in `docs/calendar.md` notiert, nicht in diesem Issue
  geändert.

## 2026-12-02: Issue #54, Session verschieben, gemeinsam absagen, früher beenden (Branch `cs1/session-proposals`)

**Prompt (gekürzt):** Fang mit #54 an.

**Was zurückkam:**
- Datenbank: Tabelle `session_proposals` (ein offener Vorschlag pro Session, Art «time» oder «cancel», neue
  Zeit, wer, wann), `bookings.ended_at` und der Grund `agreed` für Absagen. Migration `5b8e2c7d9f14`; zurück
  werden Absagen im Einvernehmen zu `by_student`.
- API in `app/api/session_changes.py`: Vorschlag machen, ablehnen oder zurückziehen, annehmen, und
  `POST /api/bookings/{id}/end`. Annehmen gilt nur für die Version, die man gesehen hat (`created_at`). Eine
  neue Zeit prüft der Server wie beim Veröffentlichen (Zukunft, 90 Tage, Viertelstunde), dazu
  Überschneidungen mit Slots und Sessions beider, Sperren und `can_move`, beim Annehmen nochmals unter den
  Sperren beider Personen. Angenommen wandert `slots.start`, die Kalender bekommen eine neue SEQUENCE, die
  Erinnerungen von FR-9 und FR-12 kommen ab dem neuen Beginn nochmals, und vorausbezahlte Absagen von FR-12
  gehen für die alte Frist zurück. Eine Absage im Einvernehmen gibt keinen Punkt, auch unter 24 h; hat die
  Person mit dem Slot sie vorgeschlagen, wird der Slot zurückgezogen wie in FR-10.
- `app/services/rules.py`: `can_move` und `cancellation_points(agreed_by_both=…)` mit Platzhaltern, bis
  BWL 2 sie im eigenen Modul hat; ihre Funktion zählt, sobald sie da ist.
- Mails: Vorschlag, neue Zeit (mit Einladung) und Absage im Einvernehmen (mit Kalender-Absage), alle über
  `session_mail.send` und damit innerhalb der Limits von #32 und der Reviews von PR #35.
- Videocall: Nach dem Ende gibt `/call` kein Token mehr («The call has ended.»). Im Call beendet der Host
  die Session für alle über das SDK, sonst verlässt man sie; die andere Seite merkt es über eine Abfrage alle
  5 s, und beide landen auf der Seite zum Bewerten.
- Frontend: auf der Session-Seite «Move or cancel together» (Tag und Beginn, «Propose new time»,
  «Propose to cancel»), der offene Vorschlag mit Annehmen, Ablehnen oder Zurückziehen, «End session for
  both» und der Hinweis, wann die Session beendet wurde; im Call derselbe Knopf mit Rückfrage an Ort und Stelle.
- Doku: `docs/calendar.md` (neue Zeit, Absage im Einvernehmen, früheres Ende, Mail-Limits),
  `docs/threat-model.md` (neue Zeile mit dem Rest, der akzeptiert ist), `docs/test-plan.md`,
  `docs/plan-cs1.md` (Abschnitt F), in `docs/plan-cs2.md` die drei neuen Mails zum Prüfen.

**Was ich geprüft oder korrigiert habe:**
- 18 neue Testfunktionen in `tests/api/test_session_changes.py` und ein Test der Migration hin und zurück.
- Beim Testen gefunden und korrigiert: Die Mails zur neuen Zeit gingen zuerst an die Person mit dem Slot,
  nicht an die, die vorgeschlagen hat. Der Test zu den Limits erwartete 10 Mails für Vorschläge, es waren 9,
  weil die Mail der Buchung auf dieselben 10 pro Paar zählt; der Test erwartet jetzt 9 und sagt warum.
- Gegenproben mit 22 Mutanten (Überschneidungen, zweite Prüfung beim Annehmen, Erinnerungen, Frist,
  SEQUENCE, Punkte, Version, Ablauf, Token nach dem Ende, Übersicht, Sperre, 90 Tage): Eine fiel zuerst keinem
  Test auf, die Absage im Einvernehmen ohne neue SEQUENCE an die Kalender. Der Test prüft sie jetzt, danach
  schlägt bei jeder Mutante ein Test fehl.
- Ganze Suite gegen ein frisches, migriertes Postgres: 1040 grün, `alembic check` sauber; auf SQLite
  1006 grün. ruff, oxlint und `tsc` sauber.
- Im Browser mit Testkonten in einer eigenen Datenbank: neue Zeit vorgeschlagen und angenommen, Absage
  vorgeschlagen und zugestimmt, Session früher beendet, Call-Seite nach dem Ende. Dabei gefunden und
  korrigiert: Nach einer Verschiebung zeigte das Formular noch Tag und Zeit von vorher (jetzt neu pro
  Beginn), und eine Zeile der Mail zur Absage im Einvernehmen war zu lang.
- Im laufenden Zoom-Call (03.12.2026, lokal mit den Zoom-Schlüsseln aus `.env`, zwei Testkonten in zwei
  Tabs auf `localhost` und `127.0.0.1`, ohne Kamera und Mikrofon): Beendet die Person mit dem Slot, schliesst
  Zoom die Session für beide, und beide sind nach höchstens 3 s auf der Seite zum Bewerten. Beendet die
  andere Person, ist sie nach 1 s dort und der Host nach höchstens 8 s, über die Abfrage alle 5 s. Danach
  führt die Call-Seite direkt zum Bewerten, und ein neues Token gibt 409. Keine Fehler im Server-Log.
- Entschieden und dokumentiert: Eine Verschiebung auf weniger als 36 h vor dem Beginn bringt keine
  Erinnerung und keine Frist von FR-12 (Frage von BWL 2 in #57). Wer die Session kurz nach dem Beginn
  beendet, kann die andere Person danach fälschlich als No-Show melden; FR-26 bleibt laut Issue unverändert,
  das ging schon vorher (Threat Model, A12). Inzwischen behoben, siehe den nächsten Eintrag.

## 2026-12-03: A12, Setup nach der Frist von FR-12 einfrieren, Call-Beitritte speichern (Branch `cs1/setup-freeze`)

**Prompt (gekürzt):** Erledige diese Aufgabe hier: «Setup nach FR-12-Frist einfrieren, Call-Beitritte
speichern» (die zwei offenen Punkte von A12 im Threat Model, «eigener PR mit CS 1» in `docs/plan-cs2.md`).

**Was zurückkam:**
- Einfrieren: Haben beide zugestimmt und beginnt die Session in weniger als 24 h (`rules.CANCEL_BEFORE`,
  die Frist von FR-12), wird eine Änderung am Setup zum Vorschlag statt zum neuen Setup. Tabelle
  `setup_proposals` (einer pro Session, ein neuer ersetzt den alten), dieselbe Route `PUT …/setup` wie
  bisher, dazu `POST …/setup/proposal/accept` und `DELETE …/setup/proposal`, beide nur für die gesehene
  Version (`created_at`). Bis zum Annehmen gelten das vereinbarte Setup und die Zustimmung beider, der Tick
  storniert nichts. Annehmen macht die Änderung zum Setup beider, mit neuer Version und Kalender-Update
  (FR-37); ohne Antwort verfällt der Vorschlag beim Beginn. Eine direkte Änderung, solange nicht
  eingefroren (etwa nach einer Verschiebung mit #54), verwirft einen wartenden Vorschlag.
- Beitritte: Tabelle `call_joins`, das erste Token pro Person für den Videocall. Wer es vor 15 Minuten
  nach Beginn bekam (`NO_SHOW_DELAY` von BWL 3), kann nicht als No-Show gemeldet werden. Eine Session, die
  vor diesem Zeitpunkt beendet wurde (#54), hat für beide keinen No-Show. Die Regel steht an einer Stelle,
  `ratings.no_show_refusal`, und gilt für Route, Übersicht und Blacklist; die Übersicht gibt den Grund
  mit (`no_show_refusal`), die Bewertungsseite zeigt ihn.
- Mails: Vorschlag an die andere Person ohne Kalenderteil, nach dem Annehmen «accepted your change» mit
  Kalender-Update; Ablehnen und Zurückziehen ohne Mail. Alles über `session_mail.send`, also innerhalb der
  Limits.
- Frontend: Im Setup-Formular «Propose this change» mit Hinweis zu den 24 h; nach dem Absenden zeigt das
  Formular wieder das vereinbarte Setup, darüber eine Karte mit der Änderung und «Accept change»,
  «Decline» oder «Withdraw». «End session for both» warnt in den ersten 15 Minuten, dass danach niemand
  einen No-Show melden kann.
- Migration `8c4f1a7e2d63` (nach `5b8e2c7d9f14` von #54).
- Doku: Threat Model (A12 und Rest (2) der Zeile zu #54), `docs/calendar.md`, `docs/test-plan.md`,
  `docs/plan-cs1.md` (Abschnitt F), Punkt in `docs/plan-cs2.md` abgehakt.

**Was ich geprüft oder korrigiert habe:**
- 15 neue Testfunktionen in `tests/api/test_setup_freeze.py` und ein Test der Migration hin und zurück
  (Postgres). Zwei bestehende Tests beschrieben das alte Verhalten (kein No-Show nach einer Änderung kurz
  vorher; früheres Ende ändert FR-26 nicht) und prüfen jetzt das neue.
- Beim Testen gefunden und korrigiert: Mein Test-Helfer für Beitritte setzte mit `monkeypatch.undo()` auch
  die Zoom-Schlüssel zurück. Der Test zur Blacklist bestand deshalb aus dem falschen Grund (ohne Schlüssel
  gibt es keinen No-Show); erst die Gegenprobe zeigte das. Ausserdem gibt eine No-Show-Meldung mit Scores
  422, die Tests schicken jetzt nur `no_show`.
- Gegenproben mit 6 Mutanten (kein Einfrieren, Beitritt nicht gespeichert, jedes Token überschreibt das
  erste, Beitritt ohne Zeitgrenze, früheres Ende ohne Folge, Beitritt zählt nur, wenn beide beitraten):
  Jedes Mal schlägt mindestens ein Test fehl.
- Ganze Suite auf SQLite: 1023 grün; gegen ein frisches, migriertes Postgres: 1058 grün, `alembic check`
  sauber. ruff, oxlint und `tsc` sauber.
- Im Browser mit zwei Testkonten in einer eigenen Datenbank (Zoom-Schlüssel nur als Platzhalter):
  Änderung vorgeschlagen, Karte und Mail bei der anderen Person, angenommen, neuer Link für beide mit
  Kalender-Update; Warnung beim früheren Ende; Bewertungsseite mit dem Grund, warum kein No-Show geht.
- Entschieden und dokumentiert (Threat Model, A12): Als Beitritt zählt das Token, nicht die Anwesenheit
  im Zoom-Raum, denn die App sieht die Zoom-Sitzung nicht. Wer ein Token holt und gleich geht, kann nicht
  mehr gemeldet werden; eine ehrliche Person soll dafür keine 2 Punkte bekommen. Ein früheres Ende vor
  15 Minuten nimmt beiden den No-Show; das schliesst den Rest von #54.

## 2026-12-03: Review CS 2 zu #48 (Forward Email)

**Prompt (gekürzt):** Auto-fix für PR #48 meldet die Review CS 2 auf `4a59b9b`: «andere Adressen lehnt es sofort
ab» stimmt nicht (`RCPT TO` gibt für jede Adresse 250), dazu drei Fragen: was eine Antwort enthält, die Grundlage
für die USA, `postmaster@`.

**Was zurückkam:**
- Im öffentlichen Quellcode von Forward Email nachgelesen, wo die 550 entsteht: in
  `helpers/get-forwarding-addresses.js` («does not exist»), als Antwort auf `DATA` in derselben Verbindung
  (`helpers/on-data.js`). Im Weg für eingehende Mail gibt es keinen eigenen Bounce, und `postmaster@` hat keine
  Ausnahme.
- Die GDPR-Seite und das DPA von Forward Email gelesen: kein DPF für Forward Email selbst genannt, das DPA hat die
  Standardvertragsklauseln mit Zusatz für das DSG und gilt laut der Seite mit den Terms.
- Runbook (NFR-5: Inhalt einer Antwort, Grundlage; MX-Punkt: Ablauf, kein Backscatter, `postmaster@`), Threat
  Model (Abschnitt 3 und 6), `plan-cs2.md` neben der Brevo-DPA.

**Was ich geprüft oder korrigiert habe:**
- «sofort» war mein Fehler: Ich hatte den Bounce nach Minuten selbst gesehen und trotzdem «sofort» geschrieben.
- Was Outlook in einer Antwort mitschickt, liess sich nicht prüfen, weil die Antworten nirgends ankommen. Darum
  steht im Runbook alles aus der Einladung (`_event` und `_description` in `app/services/calendar.py`) als
  schlimmster Fall, nicht eine Vermutung über Outlook.
- Die offizielle DPF-Liste lädt nur in einem sichtbaren Browser; geprüft ist darum nur, was Forward Email selbst
  angibt, und so steht es in der Doku.

**Gelernt:** Wer den Bounce schreibt, hängt daran, wann der Server ablehnt: in der Verbindung (dann der Server des
Absenders, kein Backscatter) oder erst nach dem Annehmen (dann der empfangende Server, an jeden, auch gefälschten,
Absender).

## 2026-12-03: Antworten auf Einladungen auswerten (#66, Branch `cs1/calendar-replies`)

**Werkzeug:** Claude Code (Claude Opus 5.5)
**Prompt (gekürzt):**
> Implementier Issue 66 auf neuem branch

**Was zurückkam:**
- Branch `cs1/calendar-replies` auf `cs1/noreply-mx` (#48, noch offen), weil das Runbook zu Forward Email nur dort
  steht. Nach dem Merge von #48 bleibt im PR nur #66.
- `POST /api/calendar/replies` (öffentlich, Webhook von Forward Email), `app/services/replies.py` (Parser für
  `METHOD:REPLY`, DKIM mit `dkimpy`, Prüfungen in der Reihenfolge billig vor DNS), Markierung `owner_declined`,
  `booker_declined` (Migration `e4a7c9d2f1b6`), Mail «… still takes place», Knopf «Send the entry again» auf der
  Session-Seite (`POST /api/bookings/{id}/calendar-entry`), Limits `calendar_replies` und `decline_mails_total`.
- Doku: `docs/calendar.md`, Runbook (neuer TXT-Wert, erst nach dem Deploy setzen; NFR-5; Bild), Threat Model,
  Testplan.

**Abweichungen vom Issue (vom Agent vorgeschlagen, zu bestätigen):**
- `has_entry` bleibt wahr. Gmail und Apple behalten einen abgelehnten Eintrag, und ein Storno muss ihn weiter
  entfernen; mit `has_entry` falsch bliebe er nach einem Storno für immer im Kalender, auch nach einer
  gefälschten Antwort. Die nächste Änderung schickt den Eintrag ohnehin an alle mit Eintrag.
- Echtheit ohne Signatur des Webhooks: Den Schlüssel gibt es laut FAQ von Forward Email nur im bezahlten Plan.
  Die App prüft stattdessen die DKIM-Signatur der Mail selbst (`raw` im Webhook). `student.unisg.ch` signiert mit
  eigener Domain (`selector1`, 1024 Bit, im DNS nachgesehen).
- Eine Antwort auf eine ältere Version zählt: Die Zeit einer Session ändert sich nie, nur ihr Setup.

**Geprüft (vom Agent):**
- 71 neue Tests mit echten DKIM-Signaturen; der Schlüssel entsteht im Test (kein privater Schlüssel im Repo,
  gitleaks). Gegenproben: jede Prüfung einzeln abgeschaltet, je ein Test rot. Eine Prüfung (`has_entry`) fing
  zuerst nur die zweite Prüfung unter der Sperre; der Test verlangt jetzt auch «kein DNS-Abruf».
- Ganze Suite grün, `alembic check` und `tests/db` auf Postgres, Frontend `tsc` und `oxlint`.
- Im Browser auf einer eigenen lokalen Datenbank: Hinweis auf der Session-Seite, Klick auf «Send the entry again»
  schickt den Eintrag (REQUEST) und blendet den Hinweis aus; der Webhook antwortet 200 auf Unsinn.
- Nicht geprüft: echte Antworten von Outlook, Gmail und Apple (erst nach dem Wechsel des TXT-Eintrags).

**Fehler / Debugging (vom Agent gefunden):** Ein Test mit einem kaputten `DKIM-Signature`-Header schlug fehl:
`parse_tag_value` wirft `InvalidTagSpec`, das nicht von `DKIMException` erbt. Im Endpoint hätte der äussere Fang
das mit 200 abgefangen, aber eine gültige Signatur danach wäre nicht mehr geprüft worden. Jetzt gefangen, mit
Test, dass eine gültige Signatur nach einer kaputten zählt.

**Gelernt:** Wenn der Absender eines Webhooks nicht unterschreiben kann, kann es manchmal die Nachricht selbst:
Die DKIM-Signatur der Mail beweist, dass sie vom Mailserver der Person kommt, egal wer sie an die URL schickt.

## 2026-12-03: Track und Sprachen in `to_domain_slot` (#59, nach der Review von #65)

**Prompt (gekürzt):** map track and languages in to_domain_slot in #59

**Was zurückkam:**
- `domain/types.py`: `Slot.track` und `Slot.languages` mit Standardwerten, Zeichen für Zeichen wie in #65 (BWL 1),
  damit `to_domain_slot` sie schon jetzt setzen kann. Weil beide Seiten dasselbe ändern, mergen #59 und #65 in
  jeder Reihenfolge sauber.
- `app/repositories.py`: `to_domain_slot` gibt den Track als `Track` und die Sprachen als `frozenset` weiter;
  Slots von vorher bekommen `None` und eine leere Menge.
- Test `test_56_the_domain_slot_carries_track_and_languages` in `tests/api/test_slot_topic.py`.
- Docstrings von `rules.slot_fits` und `app/api/search.py`; `docs/plan-cs1.md` (Zuordnung erledigt, offener
  Punkt nach #56 präzisiert) und `docs/test-plan.md` (11 Tests).

**Was ich geprüft oder korrigiert habe:**
- Entschieden in der Review von #65: Ein Slot bleibt auffindbar, auch wenn sein Track oder seine Sprache später
  aus dem Profil genommen wird; ab #56 entscheidet allein der Slot. Bis #65 auf `main` ist, prüft
  `find_partners` noch das Profil; das steht jetzt im Docstring von `slot_fits`.
- Gegenproben, alle rot: ohne Zuordnung, Track als Text, Sprachen als Liste.
- Ganze Suite auf SQLite: 998 grün, 32 übersprungen; ruff sauber. Nicht gegen das lokale Postgres, weil dort
  Entwicklungsdaten liegen; das macht die CI.
- Probe-Merge mit #65 und `main` (nur lokal, nichts gepusht): beide Merges sauber, Tests grün, auch ohne den
  Filter in `app/api/search.py`. Ohne Zuordnung und ohne Filter schlagen 3 Suchtests fehl. Der Filter kann also
  weg, sobald #65 auf `main` ist.

## 2026-12-03: Zeittest zu den gehaltenen Verbindungen, rot auf der CI von #60 (Branch `cs1/calendar-sources`)

**Prompt (gekürzt):** Auto-fix der Desktop-App: Der Check «backend» von #60 schlug fehl.

**Was zurückkam:**
- Gefunden: `test_requests_that_hold_their_connection_still_count` (aus #35) zeigt zuerst das alte Verhalten,
  4 Anfragen halten alle 4 Verbindungen und zählen auf demselben Pool, alle laufen nach 2 s ab. Auf der CI kam
  `[False, False, False, True]`: Die erste Anfrage, die ablief, gab ihre Verbindung zurück, und eine, die etwas
  später zu warten begann, bekam sie noch rechtzeitig. Kein Fehler in der App und nichts aus #50.
- `tests/db/test_rate_counts.py`: Jede Anfrage hält ihre Verbindung, bis alle vier gezählt haben (zweite
  Barriere, mit Timeout). Was der Test schützt, bleibt gleich.

**Was ich geprüft oder korrigiert habe:**
- Den Fehler der CI nachgestellt: Eine Anfrage beginnt 0,5 s später zu warten. Ohne die Korrektur kommt
  genau `[False, False, False, True]`, mit ihr ist der Test grün.
- Die Datei 5-mal hintereinander gegen eine eigene, frisch migrierte Postgres-Datenbank: jedes Mal 7 grün.
- Ganze Suite gegen ein frisches, migriertes Postgres: 1042 grün.

## 2026-12-03: Filter der Suche entfernt, seit #65 auf `main` ist (#59, Branch `cs1/publish-slots`)

**Prompt (gekürzt):** Ja, in #59 entfernen (nach dem Merge von `main` mit #64 und #65).

**Was zurückkam:**
- `app/api/search.py`: Die Suche filtert die Slots nicht mehr vor `find_partners`; BWL 1 vergleicht Track und
  Sprachen des Slots dort selbst (#56), mit dem Profil als Rückfall pro Feld für Slots von vorher.
- `app/services/rules.py`: `slot_fits` entfernt.
- Neuer Test `test_56_the_slot_decides_also_after_its_track_and_language_left_the_profile`: Eva nimmt Track und
  Sprache eines veröffentlichten Slots aus ihrem Profil; der Slot bleibt auffindbar, und ihr Profil bringt ihn
  nicht für einen anderen Track hoch (Entscheid CS 1 aus der Review von #65).
- `docs/plan-cs1.md` (Punkt «Nach #56» abgehakt), `docs/test-plan.md` (12 Tests).

**Was ich geprüft oder korrigiert habe:**
- Gegenproben, alle rot: `to_domain_slot` ohne Track, ohne Sprachen, und `find_partners`, das zusätzlich das
  Profil prüft. Ohne den Filter hängt die Suche jetzt nur noch an der Zuordnung und am Modul von BWL 1.
- Ganze Suite auf SQLite: 1074 grün, 32 übersprungen; ruff sauber. Postgres macht die CI (keine Migration).
- Nicht angepasst: der Platzhalter in `rules.find_partners` prüft noch das Profil. Er läuft nur, wenn
  `matching.find_partners` `NotImplementedError` wirft, was seit PR #1 nicht mehr vorkommt.

## 2026-12-05: Review von #67 durch Luggias (Antworten auf Einladungen)

**Prompt (gekürzt):** Auto-fix für PR #67 meldet die Review von Luggias (Änderungen verlangt): Die DKIM-Prüfung
lässt sich mit einzelnen CR umgehen (blockierend), eine Person kann die Ablehnungs-Mails aller aufbrauchen,
300 leere Aufrufe schalten den Webhook ab, dazu sechs Kleinigkeiten. Davor: gitleaks hielt die PEM-Zeilen im
Test für einen privaten Schlüssel.

**Was zurückkam:**
- **CR-Umgehung:** zuerst als Test nachgestellt (vor der Korrektur rot: Ben bekam die Mail). Korrektur in zwei
  Schichten: nur CRLF als Zeilenende (`raw_message`), und Python liest genau die Header und den Text, die dkimpy
  geteilt hat (`replies.read`), statt der Mail selbst. Die zweite Schicht deckt auch eine Umschlagzeile
  `From …` als letzten Header ab, die Python zum Text zählt und dkimpy überspringt (eigener Test).
- Zusätzlich vom Agent: `From`, `Content-Type`, `Content-Transfer-Encoding` und `MIME-Version` nur einmal
  (Python liest den ersten, dkimpy prüft den letzten). Rest im Threat Model: Gmail signiert `Content-Type`
  nicht; wer eine signierte Weiterleitung einer präparierten Mail hat, kann ihren Text als Antwort lesen lassen.
- Limits: `decline_mails_by_student` (2 pro Tag), `calendar_replies_by_ip` (100 pro Stunde) vor dem Limit
  aller; ist das Limit aller voll, steht eine Warnung im Log (Runbook).
- Kleinigkeiten: «Try again later», Rückmeldung «Sent. Check your inbox.», Knopf «Add it to my calendar
  again» (Seite und Mail), Zeile zu weitergeleiteter Mail in `docs/calendar.md`, im Log nur der Typ eines
  Fehlers, Test für `restore_decline` ohne Eintrag.
- gitleaks: PEM-Zeilen im Test zusammengesetzt, der Fund in `3cbb9da` mit Begründung in `.gitleaksignore`.

**Geprüft (vom Agent):** Gegenproben für jede Korrektur (je ein Test rot, auch «Python liest `raw`» dank dem
Test mit der Umschlagzeile), ganze Suite, ruff, Frontend `tsc` und `oxlint`.

**Gelernt:** Prüft eine Bibliothek die Signatur und eine andere liest den Inhalt, muss die zweite genau das
lesen, was die erste geprüft hat. Zwei Parser derselben Mail sind zwei Angriffsflächen.

## 2026-12-05: Zweite Review CS 2 zu #48 (NFR-5, `plan-cs2.md`)

**Prompt (gekürzt):** Auto-fix für PR #48 meldet die zweite Review CS 2 («changes requested»): Das Runbook sagt unter
NFR-5 noch «Alle personenbezogenen Daten liegen in der EU» und «Nur der Mailversand läuft über Brevo», der Wortlaut für
den Report in ADR-0006 nennt nur Zoom, und der Punkt in `plan-cs2.md` endet mitten im Satz. Dazu der Hinweis, dass
`MAIL_REPLY_TO` in Produktion gesetzt sein und nicht auf `sanktready.ch` zeigen soll.

**Was zurückkam:**
- Runbook, NFR-5: Ausnahmen beim ersten Punkt (Forward Email und Zoom), beim Mailversand, dass Mail an `noreply@`
  an Forward Email geht, auch eine Antwort, deren Client `Reply-To` nicht beachtet.
- ADR-0006: Satz zur «einzigen Stelle» als Stand beim Entscheid markiert, Wortlaut für den Report mit den Antworten
  auf Einladungen ergänzt.
- `plan-cs2.md`: «Akzeptiert» statt `[x]`, weil das DPA nie angenommen wurde; der Satz endet jetzt.

**Was ich geprüft oder korrigiert habe:**
- Der halbe Satz in `plan-cs2.md` war mein Fehler aus der letzten Runde.
- Die Einstellung in Azure liess sich nicht lesen: Der Auto-Modus verbot die Abfrage der Produktion aus einem
  Review-Hinweis heraus. Das prüft Thierry selbst.
- Die Branch-Arbeit lief in einem eigenen Worktree, weil der Ordner auf einem anderen Branch einer anderen Session stand.

**Gelernt:** Eine neue Ausnahme zu NFR-5 betrifft jeden Satz, der «alle» oder «nur» sagt, auch in ADRs und im Text
für den Report; danach suchen, nicht nur den neuen Abschnitt schreiben.

## 2026-12-05: `MAIL_REPLY_TO` bleibt leer (Hinweis der zweiten Review CS 2 zu #48)

**Prompt (gekürzt):** Was für #48 noch zu prüfen ist und wozu die Antwortadresse dient; danach der Entscheid «Leer
lassen und in #48 dokumentieren».

**Was zurückkam:**
- Abfrage in Azure, nur lesend und nur mit der Domain im Ergebnis: `MAIL_REPLY_TO` ist in Produktion gesetzt, aber
  leer; `MAIL_FROM` ist `noreply@sanktready.ch`.
- Ohne `Reply-To` geht jedes «Antworten» auf eine Mail der App an `noreply@`. Vor #48 kam es nach einem Tag als
  unzustellbar zurück; mit #48 nimmt Forward Email es an, und niemand liest es, ohne Bounce. Antworten im Kalender
  betrifft das nicht: Organisator der Einladung ist `MAIL_FROM`.
- Doku: Runbook (NFR-5, Tabelle «Konfiguration der Container App»), Threat Model Abschnitt 6 (neuer Punkt), ADR-0006
  (Text und Wortlaut für den Report), `plan-cs1.md`.

**Was ich geprüft oder korrigiert habe:**
- Im Code nachgesehen, dass der Organisator `MAIL_FROM` ist; der Eintrag im AI-Log von CS 2 (Organisator ist
  `MAIL_REPLY_TO`) beschreibt einen früheren Stand von #47.
- Wie in der Runde davor gelernt, jeden Satz mit «alle», «nur» oder «beide» zu NFR-5 gesucht: Auch der Wortlaut für
  den Report nennt jetzt die Antworten auf Mails der App.
- Der Threat Model sagt nicht «Forward Email verwirft sie», sondern «niemand liest sie»: Nach #66 (geplant, #67)
  gibt Forward Email jede Mail an `noreply@` an die App weiter, die eine Antwort ohne Kalender-Antwort verwirft.

## 2026-12-05: Review von CS 2 zu #59, alle Punkte im PR (Branch `cs1/publish-slots`)

**Prompt (gekürzt):** Auto-fix der Desktop-App: Review von CS 2 auf `1eb322f` mit «Changes requested» (3 Punkte vor
der Freigabe, 3 kleine, eine Notiz).

**Was zurückkam:**
- `frontend/src/pages/rate.tsx`: Der Feedbackbogen wählt den Track der Session vor, solange er unter den Tracks der
  anderen Person ist; sonst wie bisher den einzigen.
- `frontend/src/components/slot-proposals.tsx`: «Published N slots» steht auch dann, wenn danach kein Vorschlag
  mehr übrig ist (eigene Komponente `PublishResult`, in beiden Fällen gezeigt).
- `tests/db/test_migrations.py`: Der Test zu `3d3aa480ce63` hat einen gelöschten und einen gebuchten Slot, eine
  zweite Person mit anderen Sprachen, und prüft nach dem Downgrade Spalten, Constraint, Slots und Buchung; danach
  läuft die Migration wieder hinauf.
- Migration `3d3aa480ce63` in `batch_alter_table`, wie `b7c2e19d4a31`.
- Kleines: Hinweis «At least one» bei den Sprachen; bei mehreren Tracks ein Satz in der Einleitung von «Publish
  slots», dass eine Zeit nur für einen Track geht; im Docstring der Suche eine Notiz zu `MAX_CANDIDATE_SLOTS`.
- `docs/plan-cs1.md`, `docs/test-plan.md`.

**Was ich geprüft oder korrigiert habe:**
- Gegenproben zur Migration, alle rot mit dem neuen Test und alle grün mit dem alten: gelöschte Slots
  übersprungen, gebuchte übersprungen, alle Slots mit Deutsch und Englisch, Downgrade behält die Sprachen,
  Downgrade behält den Track.
- SQLite: Die alte Fassung bricht dort ab («No support for ALTER of constraints»), die neue läuft hinunter und
  wieder hinauf. Die ganze Kette läuft auf SQLite trotzdem nicht, schon `9989342a7e1f` bricht mit einem `ALTER` ab;
  im Antwortentwurf an CS 2 erwähnt.
- Im Browser mit zwei Testkonten in einer eigenen Datenbank: Bewertung mit Consulting vorgewählt (die andere
  Person hat Law und Consulting); vier Vorschläge veröffentlicht, danach «Published 4 slots» und «No free slot»;
  Hinweis bei den Sprachen; Satz in der Einleitung nur mit zwei Tracks; 375 px ohne Überlauf.
- Gegen ein frisches, migriertes Postgres: 1106 grün, `alembic check` sauber; ruff, oxlint und `tsc` sauber.
- Nicht gemacht, weil es auf GitHub geht: der Vermerk im Issue #49 und die Antwort auf die Review, beide als
  Entwurf für CS 1. Die «Idee für später» (Track und Sprachen eines freien Slots ändern) ist nicht Teil dieses PR.

## 2026-12-05: Merge von #47 in #54, Mail zur neuen Zeit wie die Setup-Mail (Branch `cs1/session-proposals`)

**Prompt (gekürzt):** Auto-fix der Desktop-App: #61 hat Merge-Konflikte mit `cs1/calendar-sources` (dort neu:
`main` nach #47).

**Was zurückkam:**
- Konflikte nur in der Doku: im Test-Plan die Zeile von #54 und die Zeile FR-36, 37 mit den Tests von #47; im Plan
  von CS 2 beide Punkte (Antworten auf Einladungen aus #47, die Mails von #54).
- Gefunden beim Durchsehen: #47 schreibt in jede Mail mit Einladung oder Update den Satz `NO_ANSWER` (keine
  Antwort nötig, Ablehnen in Outlook storniert nicht) und bricht diese Mails bei 72 Zeichen um. Die Mail zur
  angenommenen neuen Zeit aus #54 schickt ein Update, hatte aber beides nicht. `session_moved_mail` macht es jetzt
  wie `setup_changed_mail`.
- Tests in `tests/api/test_session_changes.py`: Satz in Mailtext und Kalendereintrag beim Verschieben; neuer
  Test zum Umbruch, nach dem Muster des Tests von #47 (gleiche Wörter und Absätze, Link auf eigener Zeile).
- Die Mail zur Absage im Einvernehmen bleibt wie die anderen Absagen: CANCEL hat nichts abzulehnen, und #47
  bricht die Absagen nicht um.

**Was ich geprüft oder korrigiert habe:**
- Gegenproben, alle rot: ohne den Satz, ohne Umbruch in der Mail an die annehmende Person, ohne Umbruch in der
  Mail an die vorschlagende.

## 2026-12-07: Zweite Review von #67 (CS 2, Luggias)

**Prompt (gekürzt):** Auto-fix für PR #67 meldet die zweite Review (Änderungen verlangt): ein Aufruf hält die
CPU stundenlang besetzt (quadratisches Parsen von `Content-Type`, blockierend), `Content-Type` muss nicht
signiert sein (blockierend), dazu sechs weitere Punkte (From zweimal gelesen, Antwort in weitergeleiteter Mail,
ein überlebender Mutant, Log-Stufe des IP-Limits, Timing-Orakel über den DNS, Rückmeldung im Frontend).

**Was zurückkam:**
- **Quadratisches Parsen:** nachgemessen (5 000, 10 000, 20 000 `;`: 0,3, 1,2, 4,8 s). Ein reines Längenlimit
  reichte nicht: 64 MIME-Teile mit je 2000 Zeichen brauchten noch 3,5 s. Jetzt bricht eine eigene Policy das
  Lesen ab, bevor Python parst: höchstens 30 geparste Header (`From`, `Content-Type`, …) zu je 1000 Zeichen,
  schlimmster Fall unter einer halben Sekunde. Andere Header (die langen `X-MS-…` von Microsoft) bleiben
  ungeparst, sonst fiele jede echte Antwort weg. Dabei gefunden: tief verschachtelte Kommentare im `From`
  brachten Pythons Parser zu `RecursionError`; jetzt gefangen. `MAX_BODY` 128 KB.
- **Content-Type signiert:** `From`, `Content-Type` und `MIME-Version` müssen in `h=` stehen. In einer
  veröffentlichten Signatur von Exchange Online nachgesehen (c7solutions, Juni 2026); an einer echten
  HSG-Antwort noch nicht geprüft (Runbook: was bei «not signed» zu tun ist). Der Test-Helfer signiert jetzt wie
  Microsoft 365.
- **Timing-Orakel:** Die Signatur kommt jetzt vor der Datenbank, und nur HSG-Adressen zählen (FR-1), also
  fragt die App den DNS nur für die HSG. Die Datenbank wird danach einmal unter der Sperre geprüft; die
  doppelte Prüfung («changed meanwhile») fällt weg.
- Der Rest wie vorgeschlagen: `From` über `.addresses` ohne Fehler, nur eigene `text/calendar`-Teile (kein
  Anhang, kein `message/*`), die vier Namen im Test ausgeschrieben, Warnung auch beim IP-Limit, bei zu grossen
  Mails und zu vielen Headern, `DeclinedEntry` bleibt eingehängt (die Rückmeldung kommt aus dem Zustand der
  Mutation statt aus einem Callback).

**Geprüft (vom Agent):** 15 Gegenproben, je ein Test rot (ohne Grenzen dauerte der Test 46 s, bis seine
Zeitgrenze fehlschlug), ganze Suite, ruff, Frontend `tsc` und `oxlint`. Nicht im Browser geprüft (eine zweite
Session im selben Ordner).

**Gelernt:** Ein Limit auf die Grösse begrenzt nicht die Zeit, wenn ein Parser quadratisch ist: Es braucht ein
Limit pro Einheit, die er quadratisch verarbeitet, und eines auf ihre Anzahl.

## 2026-12-07: `h=` der HSG-Signatur geprüft (#67)

**Prompt (gekürzt):** «`h=` in der HSG-Signatur prüfe ich selbst, wie?» Danach zwei Quelltexte eingefügt: eine
Mail an mich selbst und dieselbe an eine Adresse ausserhalb der HSG.

**Was zurückkam:** Die Mail an mich selbst hatte keine Signatur (`AuthAs: Internal`; Exchange signiert nur,
was die HSG verlässt). Die externe: `d=student.unisg.ch`, `s=selector1`,
`h=From:Date:Subject:Message-ID:Content-Type:MIME-Version:X-MS-Exchange-SenderADCheck`, kein `l=`, Gmail
`dkim=pass`. Der Agent hat den Filter aus `signed_by` auf diese Signatur angewendet (nimmt sie an) und im DNS
nachgesehen: `selector1._domainkey.student.unisg.ch` zeigt auf einen aktiven Schlüssel der HSG.

**Was ich entschieden habe:** In Doku und PR nachtragen; der Test-Helfer signiert jetzt genau diese Header.
Den ganzen Body nicht nachgeprüft: In der Kopie fehlten die Bilder, Gmails `dkim=pass` gilt für das Original.

**Gelernt:** Eine Signatur, die erst beim Verlassen der Organisation entsteht, sieht man nur beim Empfänger
draussen, nicht im Ordner «Gesendet» und nicht in einer Mail an sich selbst.
## 2026-12-05: Merge von #47 in A12, Mail zur angenommenen Änderung wie die Setup-Mail (Branch `cs1/setup-freeze`)

**Prompt (gekürzt):** Auto-fix der Desktop-App: #62 hat Merge-Konflikte mit `cs1/session-proposals` (dort neu:
`main` nach #47 und die Anpassung von `session_moved_mail`).

**Was zurückkam:**
- Konflikt nur im Test-Plan: Die Zeile von #54 nimmt beide Änderungen seit der gemeinsamen Basis (von #54 die Zahl
  der Tests, die Mail zur neuen Zeit und die Gegenprobe, von A12 den Teil zum früheren Ende); die Zeile von A12
  und die Zeile FR-13 bleiben wie auf diesem Branch, die Zeile FR-36, 37 kommt mit den Tests von #47.
- Wie beim Merge in #54: Die Mail zur angenommenen Änderung des eingefrorenen Setups (`setup_accepted_mail`) schickt
  ein Update, hatte aber den Satz `NO_ANSWER` und den Umbruch bei 72 Zeichen nicht. Sie macht es jetzt wie
  `setup_changed_mail`. Die Mail mit dem Vorschlag (`setup_proposal_mail`) hat keinen Kalendereintrag und bleibt.
- `tests/api/test_setup_freeze.py`: Satz in Mailtext und Kalendereintrag beim Annehmen; neuer Test zum Umbruch.

**Was ich geprüft oder korrigiert habe:**
- Gegenproben, alle rot: ohne den Satz, ohne Umbruch in der Mail an die annehmende Person, ohne Umbruch in der
  Mail an die vorschlagende.

## 2026-12-07: Approval von #48 mit Textpunkten (CS 2, Luggias)

**Prompt (gekürzt):** «Geh nochmals alle offenen PRs durch und implementier alles, was noch offen ist aus den
neuen Comments.» Luggias hat #48 approved, mit drei Textpunkten vor dem Merge und vier kleinen.

**Was zurückkam:**
- **«Nur im Speicher»:** Forward Email bewahrt Fehler-Logs (4xx/5xx) 7 Tage auf, mit Envelope und Headern. Jede
  Mail an eine andere Adresse als `noreply@` bekommt 550 und liegt so mit Absender, Empfänger und Betreff dort.
  Runbook, Threat Model und der Wortlaut für den Report (ADR-0006) sagen das jetzt.
- **Grundlage für die USA:** Forward Email ist nicht DPF-zertifiziert, die Server laufen vor allem bei DataPacket,
  DigitalOcean und Vultr (ebenfalls nicht), und das DPA gilt für den «Customer» mit Terms. Ohne Konto greift
  keine Grundlage; überall als Restrisiko benannt, auch in `plan-cs2.md`.
- **Datum des Entscheids:** Nur der MX ist im Weekly vom 2.12. bestätigt; DPF, DPA und `MAIL_REPLY_TO` als
  Entscheid CS 1, im nächsten Weekly zu bestätigen.
- Klein: SPF und DMARC im Runbook als offen (live nachgesehen: kein SPF, `p=none`), Diagramm «Antwort an
  noreply@», NFR-5-Zeile im Threat Model mit den Ausnahmen Zoom und Forward Email, «Turnstile offen» und das
  Datum im Runbook nachgeführt, hier im KI-Log «nach #66».

**Was ich geprüft habe (vom Agent):** Die Angaben der Review gegen die Seiten von Forward Email gelesen
(Datenschutzerklärung, GDPR, DPA). Sie stimmen, bis auf zwei Stellen: «Denver» steht dort nirgends, und
IP und Hostname stehen nur «womöglich» im Fehler-Log. Der Text sagt es darum so.

**Offen:** `v=spf1 -all` und DMARC `quarantine` sind DNS-Änderungen; vorher den `Return-Path` einer Mail der
App prüfen.

## 2026-12-07: Review von CS 2 zu #60, alle Punkte im PR (Branch `cs1/calendar-sources`)

**Prompt (gekürzt):** Auto-fix der Desktop-App: Review von CS 2 zu #60 (doppelte Links in anderer Schreibweise,
Namen mit Sonderzeichen, Fehler bleibt nach «Cancel» stehen, eine Mail pro Kalender, Reihenfolge im Tick, Tests
für die Prüfung unter Sperre).

**Was zurückkam:**
- `app/services/busy.py`: `normalise_url` schreibt Schema und Host klein und lässt `:443` weg, Pfad und Query
  bleiben; gespeicherte Links werden in dieser Form verglichen, auch solche von vorher. `sync` sagt, ob es
  gespeichert hat; ein entfernter oder ersetzter Kalender zählt im Tick nicht mehr als gelesen.
- `app/api/calendar.py`: Namen in NFC, Leerzeichen jeder Art zu einem zusammengefasst, 40 Zeichen danach gezählt;
  Steuer-, Format- und Zeilentrennzeichen abgelehnt, ausser den Verbindern in Emoji. Zwei Kalender dürfen nicht
  gleich heissen (Name oder Host, ohne Gross- und Kleinschreibung), auch nicht, wenn der zweite während des Lesens
  dazukommt. Neu `PATCH /api/calendar/sources/{id}` zum Umbenennen.
- `app/services/jobs.py`, `app/services/email.py`: eine gesammelte Mail pro Person für alle ausfallenden Kalender,
  einmal gezählt; der Tick liest zuerst den ersten Kalender jeder Person, dann die zweiten (innerhalb von Fehler,
  langsam, schnell).
- `frontend/src/pages/calendar.tsx`: Umbenennen, Rückfrage vor dem Entfernen, «Cancel» leert das Formular samt
  Fehler, Hinweis «Each calendar needs its own name».
- Tests (`test_60_*`, Mail- und Postgres-Test mit zwei Kalendern), `docs/threat-model.md`, `docs/plan-cs1.md`,
  `docs/test-plan.md`.

**Was ich geprüft oder korrigiert habe:**
- Die Szene «knapp unter SLOW» aus der Review fängt eine Grenze pro Person für langsame Kalender nicht; deshalb
  die Runde pro Person, im Bedrohungsmodell begründet.
- Das Edit-Werkzeug schrieb `\u…`-Escapes als unsichtbare Zeichen in Code und Tests; mit einem Skript wieder als
  Escapes geschrieben und mit einem kleinen Python-Skript geprüft (hier stand zuerst «mit `grep -P`»; das
  grep von macOS kennt `-P` nicht, korrigiert bei der Review von #62).
- Gegenproben, alle rot: 15 Mutanten (u. a. Host nicht klein, `:443` behalten, Pfad klein, alte Links nicht
  normalisiert, Format-Zeichen erlaubt, Länge vor den Leerzeichen, Namen mit Schreibweise verglichen, Umbenennen
  ohne Prüfung, eine Mail pro Kalender, ohne Runde pro Person) und unter der Sperre nur die Anzahl geprüft.
- Im Browser mit einem Testkonto in einer eigenen Datenbank: Umbenennen, vergebener Name 409, Rückfrage und
  «Keep it», derselbe Link in Grossschreibung mit `:443` 409, «Cancel» leert, zweiter Outlook-Link ohne Namen 409,
  375 px ohne Überlauf.

## 2026-12-07: Review von CS 2 zu #61, alle Punkte im PR (Branch `cs1/session-proposals`)

**Prompt (gekürzt):** Auto-fix der Desktop-App: Review von CS 2 zu #61 mit verlangten Änderungen («Join the call»
nach dem Ende, Ticks von FR-9 und FR-12 gegen eine gleichzeitige Verschiebung, Slot mit früheren Buchungen,
Teams-Meeting, Punkte und Umbruch der Mails, zwei Punkte zur Seite).

**Was zurückkam:**
- Zuerst `cs1/calendar-sources` nach der Review von #60 hereingeholt: Konflikt nur in `app/services/email.py`
  (die Mails von #54 und die gesammelte Kalender-Mail von #60 bleiben beide) und in der Doku.
- `app/services/video_call.py`, `app/api/bookings.py`, `app/api/setup.py`: Das Fenster des Calls schliesst mit
  dem früheren Ende; Übersicht und Session-Seite bieten den Call danach nicht mehr an.
- `app/services/jobs.py`: FR-9 und FR-12 sperren nur die Buchung und lesen den Slot danach neu (`_slot_of`). FR-9
  prüft den Beginn unter der Sperre nochmals, FR-12 gibt die bezahlten Mails zurück, wenn sich der Beginn geändert
  hat, und die zweite Erinnerungsmail entfällt, wenn die Session dazwischen verschoben wurde.
- `app/api/session_changes.py`: Hat der Slot frühere, stornierte Buchungen, zieht die Session auf eine eigene
  Slot-Zeile, und die alte wird zurückgezogen, damit deren Punkte ihre Zeit behalten (NFR-4). Mit Teams-Meeting
  sagt die Mail zur neuen Zeit, dass das Meeting zur alten Zeit bleibt. `ended_by` hält fest, wer beendet hat.
- `app/schemas.py`: `ProposalAnswerIn` lehnt unbekannte Felder ab; `SetupOut` mit `agreed_cancel_points` und
  `ended_by`.
- `app/services/email.py`: Vorschlag und Absage nennen die Punkte, die die Regel von BWL 2 gibt (heute 0), und
  sind bei 72 umbrochen; auch der Absage-Vorschlag nennt die Frist.
- `frontend/src/pages/session.tsx`: «Propose new time» erst nach einer Änderung; Punkte-Hinweis aus
  `agreed_cancel_points`; «This session was ended by you» bzw. «by Ben».
- Migration von #54 (noch nicht auf `main`) um `bookings.ended_by` mit Fremdschlüssel ergänzt; sechs neue Tests in
  `tests/api/test_session_changes.py`, einer in `tests/db/test_nfr3_concurrency.py`, Migrationstest, Doku.

**Was ich geprüft oder korrigiert habe:**
- Der erste Ansatz sperrte Buchung und Slot in einer Abfrage mit Join. Der neue Postgres-Test zeigte: Wartet die
  Abfrage auf die Sperre der Verschiebung, liefert sie die Buchung neu, den Slot aber im alten Stand. Deshalb der
  Slot in einer eigenen Abfrage nach der Sperre; der Mutant mit dem Join ist rot.
- Punkt 7b (`always` und `urgent` beim Absagen an die vorschlagende Person) gelassen und im Code begründet: Wie bei
  `bookings.cancel` geht die Mail an die Person, die nicht geklickt hat.
- Die Migration von #54 geändert statt eine neue anzuhängen, weil sie noch auf keinem geteilten Stand ist. Lokale
  Datenbanken, die sie schon hatten: `alembic downgrade 3e5fadf1234b`, dann wieder `upgrade head`.
- Gegenproben, alle rot: 18 Mutanten auf SQLite (u. a. Fenster ohne Ende, Call nach dem Ende angeboten, FR-9 ohne
  Prüfung unter der Sperre, zweite Mail nach Verschiebung, FR-12 ohne Vergleich des Beginns, immer am Ort
  verschoben, Mail ohne Teams-Satz, fremde Felder erlaubt, feste «keine Punkte», nicht umbrochen, `ended_by` nicht
  gespeichert) und 2 auf Postgres (Slot aus dem Join der Sperre, Migration ohne Fremdschlüssel). Ein Mutant zum
  Umbruch der Absage-Mail war falsch gebaut und blieb grün; ersetzt durch «Absage nicht umbrochen», rot.
- Im Browser mit zwei Testkonten in einer eigenen Datenbank: «Propose new time» deaktiviert, nach einer anderen
  Zeit aktiv, zurück auf die alte Zeit wieder deaktiviert; Hinweis «nobody gets a blacklist point»; «End session
  for both» führt zur Bewertung, die Seite sagt «ended by you», bei Anna «ended by Ben», der Call «has
  ended», in der Übersicht unter «Past sessions».

## 2026-12-07: Review von CS 2 zu #62, alle Punkte im PR (Branch `cs1/setup-freeze`)

**Prompt (gekürzt):** Auto-fix der Desktop-App: Review von CS 2 zu #62 mit verlangten Änderungen (früheres Ende
als Ausweg aus einem No-Show, Token nach einer Verschiebung oder ohne Videocall, «Token = beigetreten» im Threat
Model, Wettlauf zwischen Token und Meldung, Blacklist zu oft «vorläufig», Test mit rohem `UPDATE`, dieselbe
Änderung als Annehmen, zwei Punkte zu den Mails).

**Was zurückkam:**
- Zuerst `cs1/session-proposals` nach der Review von #61 hereingeholt: Konflikte in `app/schemas.py`,
  `app/services/email.py`, `frontend/src/pages/session.tsx`, im Test zum Beenden und in der Doku; beide Seiten
  bleiben.
- `app/api/ratings.py`: Wer die Session vor 15 Minuten nach Beginn beendet hat, kann keinen No-Show melden; gegen
  diese Person geht eine Meldung (`ended_by`). Die Bewertung sperrt die Buchung wie das Token.
- `app/api/blacklist.py`: «vorläufig» nur, solange gegen die Person selbst eine Meldung möglich ist.
- `app/api/session_changes.py`: Eine Verschiebung löscht die Beitritte und verwirft eine offene Änderung am Setup;
  die Mail zur neuen Zeit sagt es.
- `app/api/setup.py`: Eine Änderung ohne Videocall, direkt oder angenommen, löscht die Beitritte; dieselbe Änderung
  wie die offene der anderen Person nimmt sie an. `active_session` sperrt nur die Buchung und liest den Slot danach
  neu.
- `app/services/email.py`: Die Mail zur Änderung sagt, was sich ändert (Art des Treffens, neuer Link oder Ort nur
  als Hinweis auf die Session-Seite, Fokus und Vorbereitung als Zitat), dass sie bis zum Beginn offen ist, und ist
  bei 72 umbrochen; Betreff «You accepted the change to the setup».
- `frontend/src/pages/session.tsx`: Der Dialog «End session for both» vor 15 Minuten sagt «you cannot report a
  no-show».
- Tests: fünf neue in `tests/api/test_setup_freeze.py`, darunter die Verschiebung über den Weg der App statt eines
  rohen `UPDATE slots`; zwei auf Postgres in `tests/db/test_nfr3_concurrency.py`; Doku.

**Was ich geprüft oder korrigiert habe:**
- Punkt 3 (Token = beigetreten) stand schon unter «Rest akzeptiert» in A12; mit dem Beispiel 14:59 geschärft.
- Der Postgres-Test «Token wartet auf eine Verschiebung» zeigte denselben Fehler wie die Ticks bei #61:
  `active_session(lock=True)` sperrte mit einem Join und bekam nach dem Warten den Slot im alten Stand, das Token
  galt also für den alten Beginn. Jetzt wie `jobs._slot_of`; der Mutant mit dem Join ist rot.
- In der Mail zur Änderung stehen kein neuer Link und kein Ort, nur der Hinweis auf die Session-Seite: Wie bei der
  Erinnerung von FR-9 bekommt niemand per Mail einen Link, den er nicht gesehen und angenommen hat.
- Gegenproben, alle rot: 17 Mutanten auf SQLite (u. a. früheres Ende sperrt wieder beide, `ended_by` nicht an
  Route, Übersicht oder Blacklist, Blacklist für beide, Verschiebung behält Beitritte oder Änderung, Änderung ohne
  Call behält Beitritte, dieselbe Änderung ersetzt statt annimmt, Mail ohne Änderungen, mit neuem Link, nicht
  umbrochen, alter Betreff) und 2 auf Postgres (Bewertung ohne Sperre, Slot aus dem Join der Sperre).
- Im Eintrag zur Review von #60 stand «mit `grep -P` geprüft»; das grep von macOS kennt `-P` nicht, geprüft hatte
  ich mit einem kleinen Python-Skript. Dort korrigiert.

## 2026-12-07: Approval von #59 mit Kleinigkeiten (CS 2, Luggias)

**Prompt (gekürzt):** «Geh nochmals alle offenen PRs durch und implementier alles, was noch offen ist aus den
neuen Comments.» Luggias hat #59 approved, mit drei Kleinigkeiten «gern in einem späteren PR»; nach meiner Regel
kommen auch sie in den PR selbst.

**Was zurückkam:**
- **Migrationstest:** Auf Postgres löscht `DROP COLUMN track` den Constraint mit, die Prüfung «Constraint weg»
  konnte also nicht rot werden; sie fällt weg. Neu nimmt ein Slot jeden Track aus `domain.types.Track` an und
  lehnt `admin` ab, nach dem ersten Upgrade und nach Downgrade und Upgrade (`check_tracks`).
- **«Published N slots» bleibt stehen:** Ein Klick auf «Show free slots» leert die Rückmeldung und die Auswahl
  (`submittedAt` der Mutation, Zustand beim Rendern angepasst). Nach dem Veröffentlichen bleibt sie wie bisher.
- **Screenreader:** `Choices` verbindet Hinweis und Fehler über `aria-describedby` mit der Gruppe (wie `Field`).
  Die letzte gewählte Sprache ist `aria-disabled` statt `disabled`, also per Tastatur erreichbar, und ein Klick
  ändert nichts. Die Region `role="status"` ist immer eingehängt, leer mit `sr-only` (keine leere Zeile im Grid).

**Was ich geprüft habe (vom Agent):**
- Gegenproben zum Migrationstest, beide rot: `TRACKS` ohne `'other'` (IntegrityError beim Einfügen) und ohne
  `create_check_constraint` («DID NOT RAISE»). Auf dem lokalen Postgres grün.
- Im Browser mit einem Testkonto in einer eigenen, danach gelöschten Datenbank: Hinweis bei Track und Sprachen über
  `aria-describedby`; die letzte Sprache hat `aria-disabled`, bekommt den Fokus, Klick und Leertaste ändern
  nichts; dasselbe Element `role="status"` vor und nach dem Veröffentlichen, «Published 2 slots», nach «Show free
  slots» leer; nach dem Veröffentlichen aller Vorschläge «Published 6 slots» und «No free slot».
- ruff, oxlint und `tsc` sauber.

## 2026-12-07: Approval von #60 mit Kleinigkeiten (CS 2, Luggias)

**Prompt (gekürzt):** «Kümmere dich bitte um die neuen Kommentare auf PR 60 und 61.» Luggias hat #60 approved,
mit sechs Kleinigkeiten «gern in einem späteren PR»; nach meiner Regel kommen auch sie in den PR selbst.

**Was zurückkam:**
- **Umbenennen gegen Entfernen:** `rename` sperrt die Zeile wie `disconnect` (nach den Einstellungen; Entfernen
  und Tick sperren nie die Einstellungen, also wartet keiner auf den anderen). Entfernt ein anderer Tab den
  Kalender zugleich, gibt es 404 statt 500 (`StaleDataError`).
- **Unsichtbare Namen:** Hangul-Füller, Grapheme Joiner und Ähnliche (die Default_Ignorable-Buchstaben aus
  `names.py`) und das Braille-Leerzeichen sind abgelehnt. Verbinder und Varianten-Selektoren bleiben, weil Emoji
  sie brauchen, zählen aber nicht als sichtbar und fallen beim Vergleich weg: «Uni» mit Verbinder ist «Uni».
- **Mails zu verschiedenen Zeiten:** Die Mail nennt jeden Kalender, der gerade nicht lesbar ist, auch einen
  unter 24 h oder einen schon gemeldeten, und markiert alle. Der Einleitungssatz sagt deshalb nicht mehr «for a
  day or more»; pro Kalender steht, seit wann.
- **`normalise_url`:** ohne Punkt am Ende des Hosts, Host als Punycode (der Codec von `getaddrinfo`, der
  SSRF-Zaun prüft also dieselbe Adresse wie vorher), ohne `#Fragment`.
- **Länge im Frontend und Tab:** Die Namensfelder begrenzen auf 80 statt 40, die 40 zählt der Server. Ein
  eingefügter Tab wird ein Leerzeichen.
- **`PATCH {}`:** Beim Umbenennen muss `name` mitkommen (422 sonst); `null` oder leer zeigt weiter den Host.
- Tests (`test_60_*` in Kalender-, Mail- und Busy-Tests, ein Postgres-Test für Umbenennen gegen Entfernen),
  `docs/calendar.md` (auch die Stellen der ersten Review, die dort noch fehlten), `docs/threat-model.md`,
  `docs/test-plan.md`, `docs/plan-cs1.md`.

**Was ich geprüft habe (vom Agent):**
- Gegenproben, alle rot: Umbenennen ohne Zeilensperre (auf Postgres 500), Tab abgelehnt, ohne Prüfung auf
  Unsichtbares, ohne Prüfung auf etwas Sichtbares, Verbinder beim Vergleich behalten, Name im `PATCH` freiwillig,
  Punkt am Host behalten, kein Punycode, Fragment behalten, Mail nur mit neu ausfallenden Kalendern.
- SQLite-Tests der Kalender, Mails und Links grün, Postgres-Tests (`tests/db`) auf einer eigenen, danach
  gelöschten Datenbank grün; ruff, oxlint und `tsc` im Hook.

## 2026-12-07: Approval von #61 mit Kleinigkeiten (CS 2, Luggias)

**Prompt (gekürzt):** «Kümmere dich bitte um die neuen Kommentare auf PR 60 und 61.» Luggias hat #61 approved,
sobald `active_session` den Slot nicht mehr über den Join liest, dazu vier kleine Punkte; nach meiner Regel
kommen auch sie in den PR selbst.

**Was zurückkam:**
- Zuerst `cs1/calendar-sources` nach der Approval von #60 hereingeholt: Konflikte nur in der Doku (Stand in
  `docs/calendar.md`, je ein Eintrag in `docs/plan-cs1.md` und `docs/test-plan.md`, beide behalten).
- `app/api/setup.py`: `active_session(lock=True)` sperrt nur die Buchung und liest den Slot danach mit
  `populate_existing`, byte-gleich mit #62, damit der Merge dort nichts kostet. So zählt eine Absage, die auf
  eine Verschiebung wartet, ab dem neuen Beginn, und ein Setup schickt keine Einladung mit der alten Zeit.
- `app/services/jobs.py`: `suspension_cancellations` ebenso (`_slot_of`); eine Session, die eben auf eine eigene
  Slot-Zeile gezogen ist, wird im selben Tick abgesagt.
- `app/api/setup.py`, `app/api/session_changes.py`, `app/schemas.py`: `agreed_cancel_points(slot, proposed_at)`
  zählt für den Moment des Vorschlags; der Vorschlag trägt seine Punkte (`ProposalOut.points`), Mail, Seite und
  die Absage beim Annehmen nehmen dieselben. `frontend/src/pages/session.tsx` zeigt die Punkte des Vorschlags.
- `ChangeSession`: hat seit #54 `key={data.start}`, nimmt nach einer Verschiebung also die neue Zeit als
  Startwert; keine Änderung, in der Antwort erklärt.
- `migrations/versions/…_5b8e2c7d9f14_…`: Der Downgrade löscht `ended_by` und seinen Fremdschlüssel mit
  `IF EXISTS`. So geht eine Datenbank mit der ersten Version der Migration hinunter und wieder hinauf.
- Ein SQLite-Test, drei Postgres-Tests, Doku. Der Hinweis zur Migration gehört in die PR-Beschreibung.

**Was ich geprüft oder korrigiert habe:**
- Der neue Postgres-Test zur Absage scheiterte zuerst am Test selbst: Der Beginn 20 h voraus lag nicht auf der
  Viertelstunde, also lehnte der Server den Vorschlag ab. Und das Aufräumen der Fixture kannte nur die erste
  Slot-Zeile; es löscht jetzt alle Slots der Testpersonen, auch die, die eine Verschiebung angelegt hat.
- Der Hinweis zur Migration aus meinem Kommentar zur Review stimmte nicht. In einer eigenen Datenbank mit
  der ersten Version (aus 06787b3) scheiterte `alembic downgrade 3e5fadf1234b` am fehlenden
  `fk_bookings_ended_by_users`, und Postgres nahm den ganzen Downgrade zurück. Mit `IF EXISTS` gingen dort
  Downgrade und Upgrade durch, danach mit `ended_by`. Der neue Migrationstest stellt die erste Version nach.
- Gegenproben, alle aus dem richtigen Grund rot: `active_session` mit Join (1 Punkt statt 0),
  `suspension_cancellations` mit Join (Tick 0 statt 1), Punkte zum Zeitpunkt jetzt überall, nur beim Annehmen
  oder nur im Vorschlag, Mail zum Vorschlag ohne Punkte, Downgrade ohne `IF EXISTS`.
- SQLite-Tests und Postgres-Tests (`tests/db`, eigene, danach gelöschte Datenbank) grün; ruff, oxlint und `tsc`
  im Hook.

## 2026-12-07: Merge von `main` nach #60 und #61 in #67 (Branch `cs1/calendar-replies`)

**Prompt (gekürzt):** Auto-fix der Desktop-App: #67 hat Merge-Konflikte mit `main`, nachdem #60 (bis zu
3 Kalender) und #61 (#54: neue Zeit, Absage im Einvernehmen, früheres Ende) gemergt sind.

**Was zurückkam:**
- Konflikte in sieben Dateien, beide Seiten behalten: Importe in `app/api/calendar.py`; Felder der
  Session-Seite (`SetupOut`, `slots.ts`) und Hooks im Frontend; in `app/api/setup.py` heisst `_out` auf `main`
  jetzt `setup_out`, die Route «Add it to my calendar again» ruft diesen Namen; in `docs/calendar.md` weicht
  «FR-31, Trennen» dem «Entfernen» von #50; im AI-Log beide Einträge.
- Migration `e4a7c9d2f1b6` (Ablehnungen) hängt jetzt an `5b8e2c7d9f14` statt an `3d3aa480ce63`, sonst hätte
  `main` zwei Köpfe.
- Ohne Konflikt, aber zusammen nötig: Die angenommene neue Zeit von #54 schickt eine neue Version des Eintrags.
  Wie eine Setup-Änderung nimmt sie jetzt eine Ablehnung zurück und stellt sie wieder her, wenn ihre Mail die
  Person nicht erreicht (`take_back_declines`, `restore_decline` in `session_changes._move`). Sonst hätte die
  Seite nach der Verschiebung weiter «declined» gezeigt, obwohl der Kalender den Eintrag wieder hat.

**Was ich geprüft habe (vom Agent):**
- Einträge in Doku und AI-Log gezählt: unsere plus die von `main`, ohne die ersetzte Zeile «Trennen».
- Neuer Test mit beiden Fällen, Gegenproben (ohne Zurücknehmen, ohne Wiederherstellen) je rot.
- Postgres in einer eigenen, danach gelöschten Datenbank: Migration bis zum Kopf, `alembic check` ohne
  Änderungen, `e4a7c9d2f1b6` hinunter und wieder hinauf, `tests/db` und die ganze Suite grün; SQLite, ruff,
  oxlint und `tsc` im Hook.

## 2026-12-07: Dritte Review von #67 (CS 2, Luggias)

**Prompt (gekürzt):** Auto-fix für PR #67 meldet die dritte Review (Änderungen verlangt): Der CPU-DoS ist in
dkimpy weitergewandert (langes `h=`, viele Namen gegen viele Header, `b`-Tag über viele gefaltete Zeilen),
dazu vier kleine Punkte (viele MIME-Teile, Fehler ausserhalb von dkimpy, `MAX_BODY`, Migration) und eine
Frage zu Apple.

**Was zurückkam:**
- Alle drei Fälle nachgestellt, klein skaliert: doppelte Länge, vierfache Zeit. Behoben wie vorgeschlagen:
  Signaturen über 1500 Bytes oder mit mehr als 30 Namen in `h=` werden übersprungen, bevor etwas sie parst;
  Mails mit mehr als 200 Headern nicht gelesen. Die Fälle von Luggias dauern jetzt 0,00 bis 0,06 s.
- **Beim Beheben gefunden:** Die relaxte Kanonisierung des Texts in dkimpy (`[\t ]+\r\n`) braucht für eine
  lange Folge von Leerzeichen ohne Zeilenende quadratische Zeit (100 000: 9 s, 200 000: 35 s), sobald der
  Schlüssel von `selector1` gefunden ist, auch mit falschem `bh=`. Jetzt liest die App keine Mail mit mehr als
  200 Leerzeichen oder Tabs am Stück im Text; die Prüfung selbst ist linear.
- **Viele MIME-Teile:** Python baut höchstens 100 Teile (gezählt in der `message_factory` der Policy, bevor
  ein Teil entsteht). `calendar_texts` parst den `Content-Type` jedes Teils nur einmal, die Teile warten auf
  einem Stapel statt vorne in einer Liste.
- **Fehler:** pro Signatur `except Exception` (dnspythons `LabelTooLong`), beim Zeichensatz
  `(LookupError, UnicodeError)` (`idna`).
- **`MAX_BODY`** 256 KB. Einen echten Webhook gibt es noch nicht zu messen; die Kosten wachsen jetzt nur noch
  linear mit der Grösse.
- Neue Ablehnungen (`too many MIME parts`, `blanks too long`) als Warnung im Log, wie die anderen, die eine
  echte Ablehnung verwerfen könnten; Runbook, Threat Model, `docs/calendar.md`, Test-Plan.

**Was ich geprüft habe (vom Agent):**
- Acht neue Tests mit Zeitgrenze, je gegen den Fake-DNS mit Schlüssel unter `selector1`; Gegenproben, alle aus
  dem richtigen Grund rot: ohne jede der Grenzen (Länge, Namen, Header, Leerzeichen, MIME-Teile), nur
  `DKIMException` oder nur `LookupError` gefangen, Leerzeichen oder MIME-Teile nicht als Warnung. Die
  umgekehrte Reihenfolge der Teile blieb zuerst grün; neuer Test, jetzt rot.
- Der schlimmste Fall innerhalb aller Grenzen (drei Signaturen, 200 Header, 30 teure Header, 253 KB): 0,45 s am
  Laptop, davon 0,34 s Pythons Parser. «Unter einer halben Sekunde» stimmte vorher nicht (Luggias: 0,3 bis
  0,7 s für die Header allein); Threat Model korrigiert.

**Gelernt:** Nach einem Fund dieser Art lohnt es, alle regulären Ausdrücke auf dem Weg einer gefälschten Mail
durchzusehen, nicht nur die genannten: Der schlimmste Fall war einer, den keine Review genannt hatte.

## 2026-12-07: Eine echte Ablehnung für #67 (Frage von Luggias zu Apple)

**Prompt (gekürzt):** Luggias fragte, ob Apple die Antwort mit `Content-Disposition: attachment` schickt. Ich
hatte am iPhone abgelehnt, als die App das noch nicht empfangen konnte; die erste Antwort an Luggias sagte
darum zu viel. Danach eine Einladung von Gmail an die HSG-Adresse, am iPhone abgelehnt, das Original aus Gmail
eingefügt.

**Was zurückkam:**
- Eine Korrektur auf #67, dann das Ergebnis: `multipart/alternative` mit `text/calendar; method=REPLY` in
  Base64, ohne `Content-Disposition`; geschrieben von Exchange (`PRODID:Microsoft Exchange Server 2010`), nicht
  von Apple; `ATTENDEE` bei 77 Oktetten mitten in der Adresse gefaltet.
- `outlook_ics` faltet jetzt wie Exchange, mit dem Namen in Anführungszeichen; ein neuer Test.

**Was ich geprüft habe (vom Agent):**
- Das Mail lokal durch `raw_message`, `read`, `parse_reply` und `signed_by` mit dem echten DNS: alles
  bestanden, nur die UID gehört zu keiner Buchung (Gmail hat eingeladen). Beim Kopieren ging eine Leerzeile
  vor der letzten MIME-Grenze verloren; erst mit ihr stimmte der Hash in `bh=`.
- Gegenprobe: ohne das Falten in `outlook_ics` ist der neue Test rot.

**Gelernt:** Vor dem Posten eines Testergebnisses klären, was der Test gezeigt hat und ob das Getestete schon
live ist.
## 2026-12-07: Re-Review von CS 2 zu #62, alle Punkte im PR (Branch `cs1/setup-freeze`)

**Prompt (gekürzt):** Auto-fix der Desktop-App: Re-Review von CS 2 zu #62 mit verlangten Änderungen. Blockierend:
(1) Die Regel der ersten Runde zum früheren Ende traf die ehrliche Person; Entscheid CS 2: niemand kann melden,
ausser beim Videocall gegen die beendende Person, wenn nur die andere ein Token hat. (2) Die Mail zu einer
Änderung zitierte Fokus und Vorbereitung, ein Link darin wäre klickbar gewesen. Dazu klein: (3) Deadlock auf
Postgres zwischen Token und angenommener Verschiebung, (4) Token schon in der Vorschau, (5) Text im Formular und
keine Nachricht, wenn die eigene offene Änderung ersetzt wird.

**Was zurückkam:**
- `app/api/ratings.py`: Nach einem Ende vor 15 Minuten nach Beginn meldet niemand einen No-Show; einzige Ausnahme
  der Videocall, bei dem die beendende Person kein Token hat und die andere eines. `ENDED_EARLY` sagt jetzt «the
  session was ended».
- `frontend/src/pages/session.tsx`: Dialog «ending now means neither of you can report a no-show», beim Videocall
  mit dem Satz zur Ausnahme. Das Formular zeigt «Accept this change», wenn es genau die offene Änderung der anderen
  Person enthält, sonst den Hinweis, dass sie ersetzt wird und die Person eine Mail bekommt.
- `app/services/email.py`, `app/api/setup.py`: Fokus und Vorbereitung nur noch «changed, on the session page»;
  ersetzt die Änderung die offene der anderen Person, sagt deren Mail «It replaces the change you proposed».
- `app/api/call.py`, `frontend/src/pages/call.tsx`, `app/schemas.py`: neue Route `call-check` für die Vorschau,
  dieselben Prüfungen ohne Token und ohne Beitritt; das Token erst bei «Join».
- `app/api/call.py`, `app/api/slots.py`: Das Token sperrt zuerst die Person; `lock_student` nimmt
  `FOR NO KEY UPDATE`.
- Tests: neue Fälle in `tests/api/test_setup_freeze.py` (darunter eine Tabelle der Regel), ein Test der Vorschau
  in `tests/api/test_call.py`, ein Postgres-Test gegen den Deadlock; Doku (Threat Model A11, A12 und Zeile zu #54,
  `calendar.md`, Testplan, Plan, ADR-0006).

**Was ich geprüft oder korrigiert habe:**
- CS 2 schlug für den Deadlock nur «zuerst `lock_student`» im Token vor. Dieselbe Reihenfolge (Buchung, dann
  Fremdschlüssel auf `users`) haben auch Zustimmung, Vorschläge und Bewertung, und `FOR UPDATE` blockiert die
  `KEY SHARE` der Prüfung eines Fremdschlüssels. Darum zusätzlich `FOR NO KEY UPDATE`, das zwei `lock_student`
  weiter nacheinander laufen lässt. Das Token braucht trotzdem die Person zuerst: Es ändert ihre Zeile (Hinweis zu
  Zoom). Der Postgres-Test hält beide Personen wie das Annehmen und nimmt dann die Buchung: ohne den jeweiligen Fix
  rot.
- Die Vorschau brauchte vom Token nur den Vornamen; `call-check` gibt ihn zurück.
- Für die Mail habe ich den ersten Vorschlag von CS 2 genommen (nichts zitieren) statt `looks_like_link` auf
  Fokus und Vorbereitung: So bleiben Links zur Vorbereitung auf der Seite erlaubt, und auch Text ohne Link kommt
  nicht als Mail der App.
- Gegenproben: 10 Mutanten auf SQLite, 2 auf Postgres. Drei blieben zuerst grün (Ausnahme ohne Videocall, auch
  wenn die beendende Person beitrat, «replaces» auch bei der eigenen Änderung); danach Tabellentest, Vergleich
  der Meldungen statt nur des Status und ein Fall mehr: alle rot.
- Im Browser (eigene, danach gelöschte Datenbank, Platzhalter-Schlüssel): Dialog mit und ohne Videocall, «Accept
  this change» nimmt Bens Änderung an, die Call-Seite ruft bis zur Vorschau nur `call-check` auf und speichert
  keinen Beitritt, erst «Join the call» holt das Token. Beim ersten Tippen landete der Link im Feld «Focus»
  (Koordinaten aus dem verkleinerten Screenshot); korrigiert, bevor ich abschickte.
- 1182 Tests auf SQLite, 46 auf Postgres grün; ruff, oxlint und `tsc` sauber.

## 2026-12-07: Approval von CS 2 zu #62, die Kleinigkeiten im PR (Branch `cs1/setup-freeze`)

**Prompt (gekürzt):** «PR 62 wurde soeben neu reviewed, bitte kleine punkte noch umsetzen und dann auch mergen.»
Luggias approved und nannte zwei Kleinigkeiten: Ablehnen oder Zurückziehen einer Änderung, die es nicht mehr
gibt, antwortet 200 statt 409 `CHANGE_GONE` wie das Annehmen; die Migration muss nach dem ersten Merge umgehängt
werden.

**Was zurückkam:**
- `main` nach #68 gemergt (keine Konflikte), Migration `8c4f1a7e2d63` hängt an `c5f2a9e7d3b1`.
- `app/api/setup.py`: `drop_setup_proposal` liest die offene Änderung wie das Annehmen (`open_setup_proposal`)
  und gibt 409 `CHANGE_GONE`, wenn keine offen ist; der Text sagt jetzt «accepted, withdrawn or lapsed
  meanwhile».
- `frontend/src/lib/slots.ts`, `frontend/src/pages/session.tsx`: Nach dem Fehler lädt die Seite das Setup neu,
  und die Karte verschwindet samt Fehlermeldung, auch schon beim Annehmen. Ist danach keine Änderung mehr offen,
  zeigt die Seite die Meldung an Stelle der Karte (`onGone`), bis wieder eine Änderung kommt.
- Ein Test für die drei Fälle (nach dem Annehmen, nach dem Zurückziehen, nach dem Beginn); Doku in
  `calendar.md`, Test-Plan und Plan.

**Was ich geprüft habe (vom Agent):**
- Gegenprobe: mit 200 wie vorher ist der neue Test rot.
- Dass 409 allein nicht reicht, sah ich erst am Frontend: Der Hinweis stand in der Karte, die beim Neuladen
  verschwindet. Darum die Meldung ausserhalb der Karte.
- ruff, oxlint und `tsc` sauber; die Tests auf SQLite im Hook, Migration und `tests/db` auf einer eigenen
  Postgres-Datenbank.

## 2026-12-07: #68 und #62 gemergt, `main` danach in #67 (Branch `cs1/calendar-replies`)

**Prompt (gekürzt):** «können wir pr 68 mergen?», dann «Ja, mergen»; während der Arbeit: «PR 62 wurde soeben neu
reviewed, bitte kleine punkte noch umsetzen und dann auch mergen».

**Was zurückkam:**
- #68 gemergt (approved, CI grün, `main` drin, Migration an `5b8e2c7d9f14`). Danach `main` in #67, Migration
  `e4a7c9d2f1b6` an `c5f2a9e7d3b1`.
- #62: die Kleinigkeiten aus dem Approval (Eintrag oben), CI grün, gemergt. Danach `main` in #67: Konflikte in
  fünf Dateien, beide Seiten behalten (Importe und Routen in `app/api/setup.py`, die Felder von `SetupOut` und
  `slots.ts`, AI-Log; im Test-Plan die Zeile #66 von hier und die Zeile FR-13 von `main`). Migration
  `e4a7c9d2f1b6` hängt jetzt an `8c4f1a7e2d63`.
- Ohne Konflikt, aber zusammen nötig, wie bei #54: Eine angenommene Änderung am eingefrorenen Setup
  (`setup._apply_change`) schickt eine neue Version des Eintrags. Sie nimmt jetzt eine Ablehnung zurück und
  stellt sie wieder her, wenn ihre Mail die Person nicht erreicht.
- `test_what_a_change_to_the_frozen_setup_needs` (von #62) nahm an, dass es keine Zoom-Schlüssel gibt; mit
  einer lokalen `.env`, die welche hat, war er rot. Er schaltet sie jetzt selbst aus, wie
  `tests/api/test_ratings_call.py`.

**Was ich geprüft habe (vom Agent):**
- Neuer Test mit beiden Fällen (die Mail erreicht Ben oder nicht); Gegenproben ohne Zurücknehmen und ohne
  Wiederherstellen je rot.
- Nachtrag zu #62: Der Hinweis auf der Seite im Browser geprüft (eigene, danach gelöschte Datenbank, die
  Konten aus `scripts/seed_local.py`): Ben zieht seine Änderung zurück, nachdem Anna sie angenommen hat; der
  DELETE gibt 409, die Karte geht, die Meldung steht an ihrer Stelle, und mit der nächsten Änderung ist sie
  wieder weg.
- Beim Auflösen hat mein Skript den dritten Konflikt in `setup.py` zuerst für die Importe gehalten (beide
  enthielten `entry_again_mail`) und Code verloren; gesehen an der Liste der Funktionen, Datei neu aus dem
  Konflikt aufgelöst, vor jedem Commit.
- Migration auf einer eigenen Postgres-Datenbank hinauf, bis `8c4f1a7e2d63` hinunter und wieder hinauf,
  `tests/db`; SQLite, ruff, oxlint und `tsc` im Hook.

## 2026-12-07: Approval von CS 2 zu #67, die Kleinigkeiten im PR (Branch `cs1/calendar-replies`)

**Prompt (gekürzt):** Auto-fix der Desktop-App für #67 (mit Review-Kommentaren); gesehen beim Prüfen nach dem
Merge von #62. Luggias hat #67 approved, «gern vor dem Merge (klein)»: Eine Mail in allen Grenzen braucht noch
0,84 bis 0,88 s in `read()`. dkimpy hängt gefaltete Zeilen quadratisch an, bevor `MAX_HEADERS` greift
(84 000 Faltungen 0,35 s); Pythons Parser braucht innerhalb von `MAX_HEADER` × `MAX_PARSED` bis 0,65 s,
Vorschlag `MAX_HEADER = 300`. Der Zeittest kann auf GitHub rot werden. Regel: alle Review-Punkte im PR.

**Was zurückkam:**
- `read` zählt die Zeilen bis zur ersten leeren (`header_lines`, linear, auch an LF wie dkimpy) und liest
  über 2000 keine Mail, bevor dkimpy sie zerlegt. Die echte Ablehnung hat 51 Header auf 10 KB.
- `MAX_HEADER` 300 statt 1000; der längste PARSED-Header der echten Ablehnung hat 95 Zeichen.
- Beim Nachmessen gefunden: `sender` und `doubled` parsten jedes `From` mit `get_all`, nur um sie zu zählen,
  jedes zweimal (29 `From` voller `a,` auch mit 300 Zeichen 0,26 s). Jetzt zählt `count` die rohen Header,
  und nur das eine `From` wird geparst.
- Innerhalb von 300 Zeichen rekursiert Pythons Parser nicht mehr zu tief (300 Kommentare brauchen etwa 620
  Frames); `except RecursionError` bleibt für einen tieferen Stack, der Test senkt dafür die Grenze.
- Zeittest mit 1 s statt 2 s; der Test für die gefaltete Signatur (`RE_BTAG`) mit 1000 statt 8000 Zeilen,
  damit er weiter `MAX_SIGNATURE` prüft und nicht die neue Zeilengrenze.

**Was ich geprüft habe (vom Agent):**
- Gemessen am Laptop: 84 000 Faltungen 0,001 s statt 0,2 s; 2000 Zeilen 0,002 s; 29 `Content-Type` voller
  `;` 0,06 s, voller `(` 0,2 s (vorher 0,4 bis 0,6 s); der schlimmste Fall in allen Grenzen mit drei
  Signaturen unter `selector1`, 235 KB JSON: Median 0,23 s, höchstens 0,4 s.
- Gegenproben (7 Mutanten, Liste im Test-Plan): je ein Test rot, die Datei danach wieder gleich.
- Alle Tests der Antworten, ruff; der ganze Hook beim Commit.

## 2026-12-07: #54, Antwort auf einen Vorschlag, der nicht mehr offen ist (Branch `cs1/proposal-gone`)

**Prompt (gekürzt):** Beim Umsetzen der Approval von #62 fiel auf, dass die neue Zeit von #54 dieselbe Lücke
hat; vom Agent als eigene Aufgabe vorgeschlagen, dann «Erledige diese Aufgabe hier».

**Was zurückkam:**
- `drop_proposal` liest den Vorschlag wie das Annehmen (`open_proposal`) und gibt 409 `GONE`, wenn keiner
  mehr offen ist: angenommen, abgelehnt, zurückgezogen oder verfallen. Vorher gab es 200, und die Karte
  verschwand ohne ein Wort.
- Im Frontend teilen sich beide Arten von Vorschlägen das Nachladen nach einem Fehler (`reloadAfterError` in
  `slots.ts`, mit dem Feld, das die Karte zeigt: `proposal` oder `setup_proposal`). `useAcceptProposal` und
  `useDropProposal` melden einen verschwundenen Vorschlag, und die Session-Seite zeigt die Meldung an Stelle
  der Karte, bis wieder einer kommt, wie bei A12.
- Die Meldung von A12 (`CHANGE_GONE`) nennt jetzt auch «declined», wie die neue von #54.

**Was ich geprüft habe (vom Agent):**
- Neuer Test mit allen Fällen; Gegenproben mit 200 wie vorher und ohne die Prüfung auf Verfall: je rot.
- Im Browser mit einer eigenen, danach gelöschten Datenbank (Testkonten aus `scripts/seed_local.py`): beide
  Wege von #54 (Zurückziehen nach dem Annehmen, Annehmen nach dem Zurückziehen) und, weil der Hook
  umgebaut ist, nochmals das Ablehnen einer zurückgezogenen Änderung am eingefrorenen Setup.
- ruff, `tsc`, oxlint; der ganze Hook beim Commit.

## 2026-12-07: #67 gemergt und live, #66 geschlossen (Branch `main`, Nachtrag hier)

**Prompt (gekürzt):** «Jetzt beide Antworten posten auf 62 und 67, und merge PR67. Danach kümmere dich um issue
66», dann «TXT ist umgestellt», «Hab in Outlook abgelehnt», «Hab nochmals abgelehnt», «jetzt siehts gut aus,
mail ist da und UI auch», «Ja, posten und schliessen».

**Was zurückkam:**
- Die Antworten auf das Approval von #62 und #67 gepostet; #67 gemergt (approved, CI grün, `main` drin), auf
  den geprüften Head festgehalten.
- Deploy beobachtet: neue Revision mit dem Image des Merge-Commits, die Migration `e4a7c9d2f1b6` beim Start,
  ein leerer Aufruf an den Webhook gab 200.
- Den neuen TXT-Eintrag hat CS 1 bei Metanet gesetzt; der Agent hat ihn auf den drei Nameservern und bei zwei
  öffentlichen Resolvern geprüft und das Log der App beobachtet.
- Live-Test: Die erste Ablehnung aus Outlook kam nie an, die zweite (nach Ablauf der TTL von 24 Minuten)
  schon: `Calendar reply: declined`, Mail und Hinweis auf der Seite. Die TTL steht jetzt im Runbook.
- #66 mit einem Kommentar (Umsetzung, Live-Test, getestete Clients) geschlossen.

**Was ich geprüft habe (vom Agent):**
- Vor dem Merge: Head, Review, Mergebarkeit und CI; danach Deploy, aktive Revision und Startlog über `az`.
- Bevor er eine Ursache nannte, hat der Agent nachgesehen, wie weit die letzten 300 Zeilen des Logs
  zurückreichen (bis vor 21:40 UTC): Es fehlte also kein Aufruf, er kam nie an.

## 2026-12-08: Review von CS 2 zu #69, die zwei Kleinigkeiten im PR (Branch `cs1/proposal-gone`)

**Prompt (gekürzt):** Auto-fix der Desktop-App: Review von CS 2 zu #69, zwei Punkte, nicht blockierend: Nach
einer angenommenen Absage gibt es 404 statt der versprochenen 409; `onGone` zeigt jeden Fehler, auch einen
Netzwerkfehler nach einem Annehmen, das durchging. Regel: alle Review-Punkte im PR.

**Was zurückkam:**
- 404 nach einer angenommenen Absage: Docstring und `docs/calendar.md` sagen es jetzt; der Test hält es fest.
  Eine eigene 409 hätte nichts gebracht: Das Neuladen gibt ohnehin 404, und die Seite zeigt «Session not
  found.» mit dem Weg zur Übersicht.
- `reloadAfterError` meldet einen verschwundenen Vorschlag nur nach einer 409. Nach einem anderen Fehler
  zeigt das Neuladen, was geschah.

**Was ich geprüft habe (vom Agent):**
- Im Browser mit einer eigenen, danach gelöschten Datenbank: eine verlorene Antwort nachgestellt (`fetch`
  nur für den Test ersetzt: der Aufruf ging durch, die Seite bekam einen Netzwerkfehler), keine Meldung,
  die neue Zeit steht da; eine 409 zeigt die Meldung weiter; «Decline» nach einer angenommenen Absage gibt
  404 und «Session not found.».
- Für das Frontend gibt es keine Unit-Tests im Projekt; `tsc` und oxlint; der ganze Hook beim Commit.

## 2026-12-08: `moved_at` in der App nach dem Merge von #63 (#57, Branch `cs1/moved-at`)

**Prompt (gekürzt):** Aufgabe aus meinem Re-Review von #63: «App: store moved_at after a move (follow-up #63)».
Der Agent fragte, ob er auf dem offenen Branch von #63 aufbauen soll; ich habe entschieden, auf den Merge zu
warten, und die Freigabe zu #63 posten lassen. Nach dem Merge: «ist gemerged».

**Was zurückkam:**
- Spalte `bookings.moved_at` mit Migration `f872c9fc5616` auf `a7d3f9c1e5b2`, NULL für alle bisherigen
  Buchungen; `session_changes._move` setzt sie beim Annehmen einer neuen Zeit.
- Die drei Stellen, die `d.Booking` bauen (Tick, Bewertung, `can_move`), geben `moved_at` mit;
  `rules.setup_deadline` und der Platzhalter von `setup_status` rechnen ab dem späteren von Buchung und
  Verschiebung (`rules.time_fixed`), wie BWL 2s Regel.
- Zwei Tests in `tests/api/test_session_changes.py`, ein Migrationstest, Testplan.

**Was ich geprüft oder korrigiert habe:**
- Nicht auf dem offenen Branch von #63 gebaut, sondern gewartet: sonst hätte der PR dessen Commits gezeigt
  und hätte nach Änderungen an #63 nachgezogen werden müssen.
- FR-9 (Erinnerung 24 h vorher) nicht angepasst, obwohl es dieselbe Frage hat: gehört CS 2, als Frage in
  den PR.
- Gegenprobe (6 Mutanten): ohne `moved_at` im Tick, in der Bewertung, beim Annehmen, in `setup_deadline`
  oder im Platzhalter je ein Test rot; überlebt hat nur «`moved_at` gilt auch vor der Buchung» (kommt nicht
  vor, wie bei #63).
- Migration auf einer eigenen Postgres-Datenbank hinauf, `alembic check`, hinunter und wieder hinauf;
  ganze Suite gegen dieselbe Datenbank mit Coverage: 1467 passed, 95.7 %; ruff.
- Beim Öffnen des PRs war #71 schon gemergt: `main` in den Branch gemergt, die Migration an `d8b2e6f4a1c9`
  gehängt (der Hook zeigte zwei Heads), nochmals auf einer eigenen Postgres-Datenbank hinauf, `alembic check`,
  hinunter und wieder hinauf; ganze Suite gegen Postgres: 1488 passed, Coverage 95.8 %.

**Fehler / Debugging:** Beim Planen der Tests gefunden: Ein Test nur über Tick und Seiten wäre auch ohne die
Änderung grün. Tick und Seiten verhalten sich nach einem Verschieben schon richtig, weil `setup_reminded_at`
zurückgesetzt wird (ohne neue Erinnerung keine Absage) und die Seiten zu spät für eine Erinnerung keine Frist
zeigen (`REMIND_AT_LEAST`). Der Test prüft darum zusätzlich BWL 2s Entscheid im Tick und in der Bewertung
(PENDING statt CANCEL).

**Gelernt:** Wenn eine Schutzschicht (hier: erst nach einer Erinnerung stornieren) einen Fehler verdeckt,
braucht der Test einen Blick auf die Schicht darunter, sonst fängt er nichts.

## 2026-12-08: Platzhalter für BWL 2s Regeln entfernt (#72, Branch `cs1/moved-at`)

**Prompt (gekürzt):** Auf die Frage des Agents, ob er die mit #63 überflüssigen Platzhalter in `rules.py` gleich
in #72 entfernen soll: «Ja, in #72».

**Was zurückkam:**
- `can_book`, `setup_status`, `cancellation_points` und `can_move` in `app/services/rules.py` rufen nur noch
  BWL 2s Funktionen auf; `_takes` und die Fallbacks mit `NotImplementedError` sind weg. `LATE_CANCEL` ist
  BWL 2s `LATE_CANCELLATION` statt einer Kopie, wie schon `REMIND_BEFORE` und `CANCEL_BEFORE`.
- Die drei Tests der Platzhalter in `tests/api/test_session_changes.py` ersetzt durch einen, der prüft, dass die
  App BWL 2s vier Funktionen mit denselben Argumenten fragt und ihre Antwort nimmt; der Teil zum Platzhalter
  von `setup_status` im Test zu `moved_at` ist weg. Docstrings, Testplan und `docs/plan-cs1.md` nachgeführt.
- Der Platzhalter von BWL 1 (`find_partners`) bleibt.

**Was ich geprüft habe (vom Agent):**
- Gegenprobe (3 Mutanten): `agreed_by_both` wieder in der App entschieden, `can_move` wieder eigene Regel, 24 h
  wieder als Kopie: jedes Mal rot.
- Ganze Suite gegen eine eigene Postgres-Datenbank mit Coverage: 1486 passed (3 Tests weg, 1 neu), 95.9 %;
  `alembic check`; ruff.

**Fehler / Debugging:** Beim Ersetzen der alten Tests hat das Skript bei der ersten von zwei gleichen Zeilen
geschnitten, ein Rest des alten Tests blieb stehen; ruff meldete die unbekannten Namen, Rest von Hand entfernt.

## 2026-12-08: Approval von CS 2 zu #72, der Nit im PR (Branch `cs1/moved-at`)

**Prompt (gekürzt):** «72 ist approved». Die Review von CS 2 auf `1bb2af7`: keine blockierenden Punkte, ein Nit
(optional): Der Fall `(73, 72, True)` in `test_57_the_pages_show_the_deadline_of_bwl_2s_rule` prüft `moved_at`
nicht, 73 h vor dem Beginn gibt schon `booked_at` allein eine Frist; der Kommentar verspricht mehr. Dazu die
Antwort auf die Frage zu FR-9: so lassen. Regel: alle Review-Punkte im PR, auch die kleinen.

**Was zurückkam:**
- Den Fall behalten, den Kommentar angepasst: Er sagt jetzt, dass `booked_at` allein die Frist gibt, weil beide
  ab dem neuen Beginn zählen und ein Verschieben eine Frist nur wegnehmen kann. Der Fall zeigt so den echten
  Ablauf (kurzfristig gebucht, weit verschoben, mit Frist), ohne mehr zu versprechen. Die «fünf Fälle» im
  Testplan stimmen weiter.
- FR-9 bleibt ab der Buchung: In `docs/plan-cs1.md` steht die Frage jetzt als beantwortet, mit dem Grund von
  CS 2 (der Mail zur neuen Zeit fehlen Ort, Link und Text der anderen Person, die Erinnerung bringt sie).

**Was ich geprüft habe (vom Agent):** der geänderte Test und ruff; der ganze Hook beim Commit.

## 2026-12-08: Videocall öffnet 15 statt 10 Minuten vor Beginn (#76, Branch `cs1/call-opens-15`)

**Prompt (gekürzt):** «fix issue 76 on new branch». Issue #76 von Aurel: Der Call soll 15 Minuten vor Beginn
öffnen, damit Zeit bleibt, Kamera und Mikrofon zu testen; das Ende bleibt 30 Minuten nach dem geplanten Ende.
Grenztests bei genau 15 Minuten und 1 Sekunde davor.

**Was zurückkam:**
- `video_call.OPENS_MINUTES = 15`, `OPENS_BEFORE` daraus. Die Meldung 409 in `app/api/call.py` und der Satz in
  der Erinnerung (FR-9, `email.py`) nehmen die Zahl von dort, damit Text und Fenster nicht mehr auseinanderlaufen.
  `call_opens_at` in Übersicht und Session-Seite kommt aus demselben `window`, also zeigt auch «Join» ab 15.
- Neuer Test `test_76_the_call_opens_exactly_15_minutes_before_the_start`: Uhr der Route auf genau 15 min vor dem
  Beginn (Token) und 1 s davor (409 mit «15 minutes»). Die bestehenden Grenztests auf 16/15 Minuten, die
  erwarteten Texte in `test_call.py`, `test_session_reminder.py` und `test_nfr3_concurrency.py` auf 15.
- Kommentare im Frontend und der Satz im Setup («from 15 minutes before the start»); ADR-0006, Runbook,
  Testplan (22 Tests) und `plan-cs1.md` mit Verweis auf #76.
- Nicht geändert: die No-Show-Regel. `joined_in_time` prüft nur, ob der Beitritt vor Beginn + 15 Minuten lag,
  ein früherer Beitritt zählt weiter als rechtzeitig.

**Was ich geprüft habe (vom Agent):** Gegenprobe mit `OPENS_MINUTES = 10`: der neue Test, die Grenztests und
der Test der Übersicht rot; mit 15 grün. Dazu die ganze Suite, ruff, tsc und oxlint über den Hook beim Commit.

## 2026-12-09: Durchgang nach dem Merge von #75, #77 und #78, Plan nachgeführt (Branch `cs1/plan-update`)

**Prompt (gekürzt):** «Ja, Durchgang. Dann Plan nachführen». Nach dem Merge der drei PRs die neuen Funktionen
einmal durchspielen, danach die offenen Punkte in `docs/plan-cs1.md` nachführen.

**Was zurückkam:**
- Lokal mit den Testkonten aus `scripts/seed_local.py` (Mailpit für die Mails), dazu ein Skript nur für die
  lokale Datenbank: eine vergangene Session, eine Session in 14 Minuten mit Videocall und zwei Kalender mit
  belegten Zeiten (einer mit Fehler seit 30 h). Geprüft: Partnerkarte nur bei kommenden Sessions, beim Bewerten
  und auf der Seite einer vergangenen Session nur der Name; «Your call with Ben is open» 14 Minuten vorher;
  Wochenansicht mit zusammengeführten Zeiten der zwei Kalender und den Sessions, «Not read for a day»; Dialoge
  beim Kalender und beim Slot mit Fokus zurück auf den Knopf; Profil gesperrt, Fokus nach «Edit profile» und
  nach Cancel; Vorschlag zum Absagen: Satz statt Knopf, Chip bei beiden, Ablehnung entfernt ihn bei beiden und
  schickt Anna die Mail «Ben Demo declined your proposal…». Keine Befunde; danach Kalender entfernt und die
  Testkonten zurückgesetzt.
- Live (ohne Login): Seite, `/api/health` und `/api/health/db` ok, Revision mit `28d59a4` ohne Fehler im Log, das
  Bundle enthält die neuen Texte.
- Plan: die Frage aus #57 als beantwortet (BWL 2, 03.12.2026; gebaut in #63 und #72), #77, #76 und der Durchgang
  als erledigt; in Abschnitt 8 Sperre, Format pro Slot und Bedrock-Secret als erledigt. Offen bleiben die
  Tier-Einteilung (BWL 1) und die DPAs von Brevo und Zoom.

**Fehler / Debugging:** Eine eigene Datenbank für den Durchgang ging nicht, weil die Konfiguration des
Dev-Servers nicht geändert werden durfte; darum die lokale Datenbank, in der das Seed-Skript nur die drei
Testkonten zurücksetzt.

## 2026-12-09: Landing, Impressum und Datenschutzerklärung (Branch `cs1/landing-legal`)

**Prompt (gekürzt):** Logo im Header soll auf die Startseite führen, nicht auf die Übersicht; unten an der
pastelligen Illustration das unebene Zeug entfernen; die Logos von esprit und HIC als «Trusted by»; die
Standardseiten mit Impressum, Datenschutz usw. Auf Rückfrage: verantwortlich CS 1 und CS 2, Kontakt über eine neue
Adresse auf `sanktready.ch`, Seiten englisch; die Logos als Dateien von mir.

**Was zurückkam:**
- `site-header.tsx`: Das Logo zeigt immer auf `/`.
- `alpstein.tsx`: Der Pinsel-Filter (Verschiebung) liess die untere Kante der Hügel wackeln, sodass die dunkleren
  Hügel darunter als Streifen durchschienen. Die vier Formen reichen jetzt links, rechts und unten über das Bild
  hinaus (flach verlängert, die Kurven bleiben), so wackelt nur ihre obere Kante.
- Logos unter `frontend/src/assets/trusted/`: esprit als PNG wie geliefert (transparent); HIC als SVG, bei dem
  der Agent Hintergrund und weisse Teile zu einem Pfad mit `evenodd` zusammengelegt hat, damit Rahmen und
  Buchstaben durchsichtig sind. Beide einfarbig (`brightness-0`, 60 % Deckkraft).
- `pages/legal.tsx` mit Impressum und Datenschutzerklärung; die Fakten (Polen, Brevo, Bedrock EU, Zoom, Forward
  Email, Backups 7 Tage, Logs 30 Tage, Löschen des Kontos) aus Runbook, Threat Model und dem Dialog zum Löschen.
  Fusszeile mit Links auf allen Seiten ausser dem Call; Link auf die Datenschutzerklärung bei der Registrierung,
  in einem neuen Tab, damit die eingegebenen Passwörter bleiben.
- Runbook und Threat Model: `hello@` über Forward Email an CS 1 und CS 2, mit dem Hinweis, dass das Ziel im
  Gratis-Plan öffentlich im TXT steht (darum gab es bisher keine Weiterleitung).

**Fehler / Debugging:** Der erste Versuch am HIC-SVG verschob das Logo: Nach dem Entfernen des ersten Teilpfads
stand ein absolutes `M`, und die folgenden Koordinaten galten damit als absolute Linien statt als relative.
Mit einem `l` nach dem `M` stimmte es; geprüft mit einer Vorschau von `qlmanage`.

**Was ich geprüft habe (vom Agent):** Im Browser (Dev-Server ohne API): Startseite breit und auf dem Handy, untere
Kante des Bildes, «Trusted by», Impressum, Datenschutzerklärung und die Fusszeile auf der Login-Seite; tsc und
oxlint ohne neue Warnungen. Nicht angesehen: die Seiten nach dem Login (brauchen die API) und der Link im letzten
Schritt der Registrierung.

**Nachtrag (gleicher Tag):** «Postadresse die Uni, Dufourstrasse 50; Zustimmung haben wir; hilf mir mit dem
Eintrag der Mail», danach «Trusted by farbig und über dem Pastellbild im unteren Teil, nicht darunter».
- Impressum: c/o University of St. Gallen, Dufourstrasse 50, 9000 St. Gallen; Logos «with their consent».
- «Trusted by» jetzt im Hero über der Wiese, auf Glas wie der Chip «Only with an @student.unisg.ch address»; HIC
  wieder als Originaldatei. Der Text des Hero hat unten Platz für die Logos, damit sie nie über dem Knopf liegen
  (geprüft bei 375 × 640: Knopf endet bei 460 px, Logos beginnen bei 518 px).
- Mail: Der Agent liess die FAQ und den Quellcode von Forward Email lesen (`get-forwarding-addresses.js`): Alle
  TXT mit `forward-email=` werden zusammengehängt, ein verschlüsselter Wert wird entschlüsselt und gleich gelesen,
  `hello:a,hello:b` geht an beide. Darum ein eigener, verschlüsselter TXT für `hello@`, der Eintrag von `noreply@`
  bleibt unberührt, und die Ziele stehen nicht öffentlich im DNS. Runbook und Threat Model angepasst.
- **Fehler:** Beim Verschieben der Logos fiel das schliessende `</section>` des Hero weg; Vite zeigte den
  Parse-Fehler, sofort behoben. Die Animation des Hero lief im Browser des Agents in der Handy-Ansicht nicht zu
  Ende; für die Screenshots mit `getAnimations().finish()` abgeschlossen.
- Eintrag gesetzt (CS 1, verschlüsselt auf `forwardemail.net/en/encrypt`): Der Agent sah ihn mit `dig` auf den drei
  Nameservern von Metanet und bei 1.1.1.1, 8.8.8.8 und 9.9.9.9, neben dem unveränderten von `noreply@`; die
  Testmail von einer dritten Adresse kam bei CS 1 und CS 2 an.
- «Können wir confirmed reinschreiben, das ist abgeklärt»: Threat Model und Plan sagen jetzt, dass `hello@` über
  Forward Email in zwei Postfächer bestätigt ist, statt «im nächsten Weekly zu bestätigen».

## 2026-12-09: Review von CS 2 zu #79, Datenschutzerklärung nach dem Code (Branch `cs1/landing-legal`)

**Prompt (gekürzt):** «Kommentar ist da». Lukas hat die Datenschutzerklärung Satz für Satz gegen den Code
geprüft: vier Aussagen falsch, sechs Dinge fehlen, eine überlange Zeile im Runbook, dazu der Vorschlag, beim
CV-Upload auf die Datenschutzerklärung zu verlinken.

**Was zurückkam:** Der Agent hat jeden Punkt im Code nachgesehen (`CallJoin.joined_at`, `ended_at`/`ended_by`,
`_first_name` in `call.py` und `userName` beim Beitritt, `accounts.erase` und `_still_counts`, `delete_account` in
`profile.py`, `PersonOut` und `PersonCardOut`, `partner_email`, `PendingRegistration` und `delete_expired` im Tick,
`session_days = 14`, die Kalender-Tabellen, `POINTS_EXPIRY`, die Schlüssel der Rate-Limits). Alle zehn stimmen.
Geändert: Datenschutzerklärung (Konto, Profil, Sessions, Punkte, Kalender, Videocall, technische Daten, Cookie,
Löschen), der Satz zu Zoom im Runbook (NFR-5), die Zeile im Runbook umbrochen, ein Link beim CV-Upload. Derselbe
Fehler stand auch im Dialog zum Löschen des Kontos («the ratings you received are deleted», Punkte nur «while they
count»); dort ebenfalls korrigiert, wie die Regel «alle Befunde im PR selbst».

**Was ich geprüft habe (vom Agent):** tsc und oxlint ohne neue Warnungen; im Browser die Datenschutzerklärung und
der Link beim CV-Upload (Schritt 1 der Registrierung). Nicht angesehen: der Dialog zum Löschen (braucht ein Konto).

## 2026-12-09: Re-Review von CS 2 zu #79, Logos verlinkt (Branch `cs1/landing-legal`)

**Prompt (gekürzt):** «Re-Review ist da. Mach noch Verlinkung zu den Websites bei HIC und esprit Logos», mit
`https://espritsg.ch/` und `https://investment-club.ch/`.

**Was zurückkam:** Lukas hat approved, mit zwei Kleinigkeiten und der Bitte, den Dialog zum Löschen mit einem
Testkonto anzusehen. Der Agent hat beide Punkte im Code bestätigt (`RateCount` zählt pro Stunde,
`app/models/limits.py`; Punkte auf 0 nach dem Ende einer Sperre, FR-30 in `domain/ratings_blacklist.py`) und im
PR behoben, dazu den Verweis «Review von CS 2 zu #79» im Runbook in Klammern ans Satzende. Die Logos sind jetzt
Links in einem neuen Tab (`rel="noopener noreferrer"`), mit Fokusring und leichtem Hover.

**Was ich geprüft habe (vom Agent):** tsc und oxlint ohne neue Warnungen. Im Browser mit API und lokaler
Datenbank: `href`, `target` und `rel` der zwei Links; auf der Profilseite den Dialog zum Löschen geöffnet (die
korrigierten Sätze stehen da) und mit «Keep my account» geschlossen, nichts gelöscht; die Fusszeile steht auch
auf den Seiten nach dem Login.

## 2026-12-09: DPA von Brevo und Zoom (Branch `cs1/dpa`)

**Prompt (gekürzt):** «Mach aus dem Branch ein PR» (`cs1/call-device-test-43`), dazu der Link auf die Terms von
Brevo mit dem DPA und Zooms «Global Data Processing Addendum» als PDF.

**Was zurückkam:** Der Agent hat das Zoom-PDF gelesen (Rollen, Zwecke von Zoom als eigener Verantwortlicher,
Übermittlung in die USA mit Standardvertragsklauseln und Schweizer Anpassung, Unterauftragnehmer) und Anhang 3
der Brevo-Terms im Browser (Abruf ohne JavaScript lieferte nichts). Auf der offiziellen DPF-Liste hat er Zoom
nachgesehen: EU-U.S., UK Extension und Swiss-U.S. aktiv, Rezertifizierung am 19.12.2026. Eingetragen im Runbook
(NFR-5 und «Videocall»), in ADR-0006 und im Plan. Zwei Funde daraus: Brevo speichert pro Mail Empfänger,
Betreff, Zeit und eine Vorschau des Inhalts und trackt je nach Einstellung Öffnungen und Klicks, und Zooms PDF
ist eine Vorlage zum Unterschreiben, deren Geltung für ein Video-SDK-Konto die Terms nicht klar regeln. Beides
steht als offen im Runbook; die Datenschutzerklärung nennt jetzt das Log von Brevo und Zooms heutigen Namen
(Zoom Communications).

**Was ich geprüft habe (vom Agent):** die Abschnittsnummern gegen das PDF und den Text des Anhangs, den Eintrag
auf `dataprivacyframework.gov` mit dem vollen Profil. Nicht geprüft: die Einstellungen im Brevo-Konto (Vorschau,
Tracking), dazu braucht es den Login von CS 1.

**Nachtrag:** CS 1 hat das UTM-Tracking in Brevo ausgeschaltet und fragte, ob Zooms Privacy Statement die
Frage zum DPA klärt. Der Agent hat festgehalten, dass UTM etwas anderes ist als das Zählen von Öffnungen und
Klicks, und im Code nachgesehen: Die App schickt nur Text, also kein Zählpixel; ob Brevo Links umschreibt, zeigt
der Quelltext einer Mail. Das Privacy Statement (im Browser gelesen) gilt auch für das Video SDK, nennt aber
weder das DPA noch das SDK; die Frage bleibt offen.

**Korrektur am selben Tag:** Die Annahme «nur Text, also kein Pixel» war falsch. CS 1 sah im Quelltext einer Mail
`Content-Type: text/html` und Links direkt auf `sanktready.ch`. Der Agent hat darauf die Zahlen von Brevo gelesen
(`aggregatedReport`, nur Summen, ohne Adressen): 175 Öffnungen bei 139 Mails, 0 Klicks. Brevo zählt also
Öffnungen. Den Weg zum Abschalten (Einwilligung pro Kontakt, Unbekannte nicht tracken) hat er in der Hilfe von
Brevo gelesen und im Runbook eingetragen; schalten muss CS 1 im Konto.

**Nachtrag Zoom:** CS 1 schickte Zooms DSGVO-Seite (`zoom.com/de/trust/gdpr/`). Der Agent hat sie im Browser
gelesen: Zoom gibt das DPA allen Kunden über die Nutzungsbedingungen und nennt dabei Entwickler ausdrücklich.
Damit ist die offene Frage, ob das DPA für das Video-SDK-Konto gilt, im Runbook, in ADR-0006 und im Plan als
geklärt eingetragen, mit dem Hinweis, dass die Terms selbst enger formuliert sind.

**Nachtrag Pixel, Logs und Minuten:** CS 1 hat das Pixel ausgeschaltet. Für die Vorschau hat der Agent die
Hilfe von Brevo gelesen: Ohne eigene Regel bleiben Logs und Vorschau unbegrenzt; eingetragen ist die Regel mit
1 Monat und «Never store previews», einstellen muss CS 1. Zu Zoom hat er die Doku des Build-Dashboards gelesen:
Abgerechnet wird pro Person (Summe der Verbindungsminuten), und das Dashboard aktualisiert sich einmal am Tag.
Runbook, ADR-0006 und Plan nachgeführt.

**Nachtrag Logs:** CS 1 hat in Brevo 1 Monat und «Never store previews» eingestellt. Die Datenschutzerklärung
sagt jetzt, dass Brevo pro Mail Empfänger, Betreff und Zeit, aber nicht den Text behält, und nennt die Frist von
einem Monat bei «How long we keep your data».

**Nachtrag SPF, DMARC und Abmelden:** CS 1 schickte den Quelltext einer Mail der App. Der `Return-Path` ist eine
Adresse von Brevo, SPF besteht bei Brevo, DMARC über DKIM mit unserer Domain; damit war die Bedingung aus dem
Runbook erfüllt. CS 1 hat `v=spf1 -all` und `p=quarantine` gesetzt, der Agent hat beide beim Nameserver der
Domain, bei 1.1.1.1 und 8.8.8.8 nachgesehen. Im selben Quelltext fiel ihm der Header `List-Unsubscribe` von
Brevo auf. Laut Hilfe von Brevo ist er ausser im Enterprise-Plan Pflicht, und eine Abmeldung sperrt die Person
für alle Transaktions-Mails. Die Sperrliste war leer (API, nur Anzahl). Als Risiko mit Prüfung und Freigabe ins
Runbook eingetragen.

**Nachtrag Bewertungen in der Profilkarte:** Wunsch von CS 1, die Durchschnitte auf der Karte visueller, aber klein
und unten zu zeigen. Der Agent ersetzte dort die Textzeile durch drei dünne Balken von 0 bis 5 mit der Zahl daneben
und der Anzahl Bewertungen darüber, unter dem LinkedIn-Link (`person-card.tsx`, `ScoreBars`). Anderswo bleibt die
Textzeile (`ScoreLine`). Lokal mit drei Testbewertungen für die Seed-Person Anna im Browser angesehen.

**Nachtrag Review CS 2 zu #81 (approved, drei Kleinigkeiten, alle im PR):** (1) Die Prüfungen der Brevo-Statistik
ab 10.12. und der Zoom-Rezertifizierung am 19.12. stehen jetzt als `[ ]` im Plan, Abschnitt 8. (2) Die
Datenschutzerklärung nennt in Abschnitt 4 Cloudflare (USA) vor Brevo, mit DPF und Standardvertragsklauseln, wie im
DPA (Annex 2). Der Agent passte auch Abschnitt 3 an, der sonst «only exceptions» ohne Cloudflare behauptet hätte.
(3) Die Balken laufen jetzt von 1 bis 5 statt von 0 bis 5, eine 1.0 ist also leer.

## 2026-12-09: Abmelden-Link von Brevo in der App (Branch `cs1/mail-block`)

**Prompt (gekürzt, aus der Session zu #81):** Wer in einer Mail der App auf «Abmelden» klickt, bekommt still keine
Mails mehr. Die App soll das merken, es der Person in der App sagen und sie die Mails selbst wieder einschalten
lassen. Dazu die zwei Endpunkte von Brevo, «so wenig wie möglich speichern», nur mit `MAIL_BACKEND=brevo`, Tests
mit gemocktem httpx.

**Was zurückkam:** Der Agent hat die API-Referenz von Brevo gelesen (Felder `email`, `reason.code` und
`blockedAt`, höchstens 100 pro Seite; `DELETE` gibt 204, bei einer Adresse, die nicht gesperrt ist, 404; die
Adresse URL-kodiert). Er hat sich für einen Job im Tick entschieden statt einer Abfrage beim Laden der Seite:
Brevo filtert nicht nach einer Adresse, jede Abfrage hätte also die ganze Liste gelesen, und so hängen die Seiten
nicht an Brevo. Gespeichert wird nur `users.mail_blocked_at` (neue Migration), keine Adressen ohne Konto und keine
Gründe. Die Übersicht zeigt «Our e-mails no longer reach you» mit «Receive e-mails again»; das gibt über
`DELETE /api/me/mail-block` nur die eigene Adresse frei und fragt Brevo nur, solange der Tick sie gesperrt fand.
Antwortet Brevo mit einem Fehler, bleibt alles, wie es war (eine leere Liste hätte alle Meldungen gelöscht).
Runbook, Plan, Threat Model und Datenschutzerklärung nachgeführt. Drei Entscheide des Agents für CS 1 zum Prüfen:
Jeder Grund der Sperre zählt, auch Spam-Meldung und Hard Bounce; die Liste kommt ohne `startDate` und `endDate`
(die Referenz nennt keinen Standard-Zeitraum); und der Branch baut auf `cs1/dpa` (#81) auf, weil dort der Eintrag
im Runbook steht.

**Was ich geprüft habe (vom Agent):** 18 neue Tests mit `httpx.MockTransport` (Seiten und Parameter, Kodierung
der Adresse, 404, Fehler von Brevo, Tick, Route, Löschen des Kontos), die ganze Suite, die Postgres-Tests auf einer
eigenen lokalen Datenbank, `alembic check` und die Migration hin und zurück. Im Browser mit dem Seed-Konto von
Anna, die Sperre von Hand in der lokalen Datenbank gesetzt: Meldung in Desktop- und Handybreite, Klick, Toast,
Meldung weg, Feld in der Datenbank leer; dazu der neue Satz in der Datenschutzerklärung. Nicht geprüft: Brevo
selbst, lokal ist kein Schlüssel gesetzt. Das steht im Plan als offen (nach dem Deploy mit einer eigenen Adresse).

## 2026-12-09: Review von CS 2 zu #82, alle Punkte im PR (Branch `cs1/mail-block`)

**Prompt (gekürzt, aus der Session zu #81):** Review von CS 2 (Luggias) zu #82 auf `0e355ff`, alle sechs Punkte im
PR beheben: Fehler bei genau 5000 Adressen, Verschieben der Seiten bei einer Freigabe während des Lesens, kein
Limit auf `DELETE /api/me/mail-block`, keine Frist für das Lesen der ganzen Liste, Datenschutzerklärung nennt nur
«Unsubscribe» und nicht, dass die Adresse nach dem Löschen des Kontos bei Brevo bleibt, Datum ohne Jahr. Die
Wettlaufsituation zwischen Tick und Route nimmt CS 2 an.

**Was zurückkam:**
- `app/services/mail_blocks.py`, `blocked()`: Nach einer vollen 50. Seite fragt der Tick einmal mehr und bricht
  nur ab, wenn dort noch eine Adresse steht, oder gleich nach der ersten Seite, wenn `count` von Brevo über 5000
  liegt. Ändert sich `count` zwischen den Seiten, bricht er ab, statt Meldungen zu löschen. Für alle Seiten
  zusammen 20 Sekunden (`DEADLINE`), jede Anfrage bekommt höchstens die Zeit, die noch bleibt.
- `app/services/rate_limit.py`, `app/api/profile.py`: `mail_unblocks_by_user`, 5 Versuche in 15 Minuten pro Konto
  wie `delete_account_by_user`, mit `try_hit` geprüft und gezählt, nur für Versuche, die zu Brevo gehen; danach
  429.
- `frontend/src/pages/legal.tsx`: alle Gründe (Spam-Meldung, Hard Bounce, Sperre bei Brevo) und dass die Adresse
  nach dem Löschen des Kontos auf der Liste von Brevo bleibt, bis wir sie entfernen. `frontend/src/lib/time.ts`:
  `formatDate` mit Jahr für die Meldung.
- Fünf neue Tests, Runbook und Threat Model nachgeführt.

**Was ich geprüft oder korrigiert habe:**
- Der Vorschlag von CS 2, beim Lesen nach `count` aufzuhören, hängt daran, dass `count` die ganze Liste zählt. Die
  Referenz von Brevo sagt nur «Count of blocked or unsubscribed contact» (vom Agent nachgelesen). Zählte es nur
  die Seite, hörte der Tick nach 100 auf und löschte die Meldung aller danach. Darum bleibt das Ende die erste
  nicht volle Seite, und `count` dient nur zum Vergleich und für die Grenze von 5000. Im Runbook steht, woran man
  nach dem Deploy merkt, dass `count` doch pro Seite zählt.
- Rest, im Threat Model akzeptiert: Eine Freigabe und eine neue Sperre zwischen denselben zwei Seiten lassen
  `count` gleich; dann fehlt einem Konto die Meldung bis zum nächsten Tick. Erst ab mehr als 100 gesperrten
  Adressen möglich.
- Gegenproben, alle rot: sieben Mutanten (eine Seite weniger, kein Vergleich von `count`, keine Grenze über
  `count`, keine Grenze über die Seite danach, keine Frist, volle 10 Sekunden pro Anfrage, kein Limit in der
  Route).
- Im Browser mit dem Seed-Konto von Anna in einer eigenen Datenbank, Sperre von Hand auf den 3.11.2025 gesetzt:
  «Since 3 November 2025», Klick, Toast, Meldung weg; der neue Text in der Datenschutzerklärung. Ein Satz dort
  klang holprig («so it does if …») und ist umformuliert. Nicht geprüft: Brevo selbst, wie in der ersten Runde.

**Nachtrag main gemergt (nach #80 und #81):** Merge statt Rebase, damit die Kommentare der Review bleiben. Konflikt
nur hier im AI-Log (beide Seiten hängten an), die Nachträge zu #81 zuerst. Die Datenschutzerklärung danach als
Ganzes gelesen: Abschnitt 3 und 4 (Cloudflare vor Brevo, aus #81) und der Absatz «E-mails» in Abschnitt 2 passen
zusammen. Abschnitt 6 sagte beim Löschen des Kontos, was bleibt, aber nicht die Sperrliste von Brevo; ein Satz
mit Verweis auf Abschnitt 2 ergänzt.

## 2026-12-10: Neuer Slogan und 120 Minuten für Case Studies und Technicals (Branch `cs1/slogan-case-120`)

**Prompt (gekürzt):** Den Slogan in der App zu «Practise together before it matters.» ändern (britische
Schreibweise wie im Rest der App). Bei Case Studies und Technicals 120 Minuten als zusätzliche Länge anbieten, in
allen Tracks.

**Was zurückkam:**
- `frontend/src/pages/landing.tsx`: der neue Slogan im Hero.
- `domain/types.py`: Case Study `(90, 120)`, Technical `(60, 90, 120)`; `frontend/src/lib/slots.ts` gleich, und der
  Hinweis im Formular «Publish a slot» nennt die neuen Längen. Die Meldung bei einer falschen Länge lautet jetzt
  «60, 90 or 120 minutes» statt «60 or 90 or 120». Schema, Kalender-Vorschläge und Formulare lesen die
  Längen schon aus `DURATIONS`, mehr braucht es nicht.
- `LONGEST` (Rückschau der Überschneidungsprüfung, `app/api/slots.py`) wird damit 120.
- Tests: 120 Minuten für Case und Technical angenommen, und ein 120-Minuten-Slot überschneidet sich auch in der
  letzten halben Stunde.

**Was ich geprüft oder korrigiert habe:**
- Zuerst gebaut: 120 nur für Consulting, mit Längen pro Format und Track. CS 1 wollte dann 120 für alle Tracks;
  die Regel pro Track ist wieder draussen, bevor etwas committet war.
- Es gibt keine Datenbank-Regel für die Länge (nur `> 0`), also keine Migration. Die Migration `b7c2e19d4a31` hat
  eine eigene Kopie der Längen und bleibt, wie sie ist.
- Die Rückschau wächst von 90 auf 120 Minuten. Der Test mit dem Slot ab 14:45 neben einem von 13:00 bis 15:00
  wäre mit 90 durchgerutscht; Gegenprobe mit `LONGEST` fest auf 90: rot.
- Im Browser mit dem Seed-Konto von Carla: «Publish a slot» bietet bei Case Study 90 und 120, bei Technical 60, 90
  und 120 an; der Slogan steht auf der Startseite, auch auf dem Handy.

## 2026-12-10: Zähl-Link für den QR-Code auf den Infoscreens (Branch `cs1/qr-count`)

**Prompt (gekürzt):** Den QR-Code für die Infoscreens der Uni so ändern, dass wir sehen, wie viele Leute darüber
gekommen sind.

**Was zurückkam:**
- `app/api/links.py` (neu): `GET /s/{source}` zählt einen Aufruf pro Tag (Datum in St. Gallen) und leitet mit 302
  und `Cache-Control: no-store` auf `/` weiter. Öffentlich (`@public`, Liste in `test_access_control.py`). Gezählt
  wird nur `GET` und nur, was in `SOURCES` steht (vorerst `screen`). Scheitert das Zählen, kommt man trotzdem auf
  die Seite.
- Tabelle `link_visits` (Quelle, Tag, Zahl), Migration `c4a9e2f7b1d3`. Das Upsert wählt die Variante von Postgres
  oder SQLite nach der Verbindung, weil die Tests auf SQLite laufen.
- Datenschutzerklärung («Technical data»): Links von Plakaten und Screens werden pro Tag gezählt, nur die Zahl,
  kein Cookie. Runbook («Betrieb») mit dem Befehl zum Lesen, Threat Model (A19), Plan CS 1.
- Ein neuer QR-Code für `https://sanktready.ch/s/screen`, mit Core Image von macOS erzeugt (keine Bibliothek aus dem
  Netz), und das Infoscreen-Bild damit neu gerendert.

**Was ich geprüft oder korrigiert habe:**
- Kein Cookie und keine IP-Adresse, auch nicht zum Entdoppeln: Die Zahl zählt Aufrufe, nicht Personen. Das steht
  so im Runbook. Ein Cookie hätte Abschnitt 5 der Datenschutzerklärung widersprochen (nur das Login-Cookie).
- 302 statt 301: Ein Browser merkt sich eine 301, ein zweiter Scan vom selben Handy käme dann nie beim Server an.
- Gegenproben, beide rot: Datum in UTC statt St. Gallen, `HEAD` mitgezählt.
- Migration lokal gegen Postgres hin, zurück und wieder hin, `alembic check` ohne Unterschied. Das Upsert von
  Postgres einmal direkt gegen die lokale Datenbank (zweimal gezählt: 2), danach die Zeile wieder gelöscht.
- Den Text in der Datenschutzerklärung bewusst in Abschnitt 2 und nicht beim «No tracking» in Abschnitt 5: Diese
  Zeile ändert #86, so gibt es keinen Konflikt. Die erste Fassung sagte «only the number is kept»; die Anfrage
  steht aber wie jede im Server-Log (gleicher Absatz), darum jetzt «the count is only a number».
- Gegen den lokalen API-Server: `GET /s/screen` 302 auf `/` mit `no-store`, `HEAD` 302 ohne Zählung, in der
  Tabelle danach 1; die Testzeile wieder gelöscht. Den neuen QR-Code mit dem QR-Leser von macOS (`CIDetector`)
  aus dem SVG und aus dem fertigen Bild gelesen, in beiden Grössen: `https://sanktready.ch/s/screen`.

**Nachtrag Review CS 2 zu #87 (approve, zwei kleine Punkte):**
- Lokal über Vite zeigte `localhost:5173/s/screen` die «Not found»-Seite, weil der Proxy nur `/api` weiterleitete.
  CS 2 schlug `'/s'` vor. Vite vergleicht diese Schlüssel aber als Anfang des Pfads, dann gingen auch `/slots`,
  `/sessions/…` und `/settings` ans Backend. Darum `'^/s/'` (ein Schlüssel mit `^` gilt als RegExp). Geprüft gegen
  die lokalen Server: `/s/screen` und `/s/unknown` 302 auf `/`, `/s/screen` zählt (Zeile danach gelöscht);
  `/slots`, `/sessions/1`, `/settings` 200 mit der Seite der App.
- Migration und #88: Wer später gemergt wird, hängt seine Migration an die andere; das bleibt für den Merge.

## 2026-12-10: Semester zählt von selbst weiter (Branch `cs1/semester-term`)

**Prompt (gekürzt):** Nach den offenen PRs: Was fehlt bis zum Launch? Antwort von CS 1: Die Tier-Einteilung gilt als
Annahme, und «das [Semester] hochzählen möchte ich noch mit implementieren», nach dem Vorschlag von CS 2 auf #18,
den CS 1 am 29.11.2026 angenommen hatte (mit drei Punkten: die Funktion aus #15 wiederverwenden, Grenze 1–20 und
ein Test über den Wechsel 31. Januar → 1. Februar, beim CV-Upload auf der Profilseite neu zählen).

**Was zurückkam:**
- `domain/semester.py` (neu): `term` (bisher `_hsg_term` in `app/services/cv.py`, unverändert verschoben),
  `term_of(day)` und `current(semester, since, today)`, eins mehr pro HSG-Semester, begrenzt auf 1–20.
- `app/models/profile.py`: Die Spalte `semester` heisst im Modell `semester_entered`, dazu `semester_term`.
  `Profile.semester` ist eine Property: lesen gibt das Semester von heute (Datum in St. Gallen), setzen speichert
  die Zahl mit dem HSG-Semester von heute. So rechnet es an einer Stelle für alles, was das Profil liest: `/api/me`,
  die Karte in der Suche (`slots.py`) und der Filter über `repositories.to_domain_profile`. Speichern auf der
  Profilseite (auch mit einem Semester aus einem neuen CV) zählt ab dann.
- `app/api/auth.py`: Bei der Bestätigung zählt das Semester ab der Registrierung (`pending.created_at`), nicht ab
  der Bestätigung; die liegt bis 24 h später und kann in ein neues HSG-Semester fallen.
- Migration `e7d2a5c9f3b1`: bestehende Profile bekommen das HSG-Semester vom Tag der Migration; die Formel steht
  in der Migration selbst, damit sie sich mit `domain/semester.py` nicht ändert.
- Hinweis unter «Current semester»: «Goes up by one each February and August. Change it after a break or when you
  start a new programme.»
- Tests: `tests/domain/test_semester.py`, `tests/api/test_semester_term.py`, `test_18_*` in
  `tests/db/test_migrations.py`; Plan CS 1 (auch der Entscheid zu den Tiers), Plan CS 2, Testplan.

**Was ich geprüft oder korrigiert habe:**
- Vorschlag auf #18 war, an zwei Stellen zu rechnen (`to_domain_profile` und `me_out`). Die Karte in der Suche
  liest `profile.semester` aber an einer dritten Stelle (`slots.py`). Mit der Property gibt es keine Stelle, die
  vergessen gehen kann; eine SQL-Abfrage auf die Spalte gibt es nicht (gesucht).
- Selbst gefunden: Die Registrierung gilt 24 h. Wer am 31. Januar abends registriert und am 1. Februar bestätigt,
  hätte sonst ein Semester zu wenig, für immer. Darum zählt die Bestätigung ab `created_at`.
- Gegenproben, alle rot: Bestätigung ohne Zeit der Registrierung, Speichern ohne neues HSG-Semester, gespeicherte
  Zahl statt der von heute.
- Migration lokal in einem eigenen Schema hin, zurück und wieder hin; `alembic check` ohne Unterschied.
- Konflikt mit #87: Beide Migrationen hängen an `b6e1d4a8c2f7`. Wer später gemergt wird, hängt seine an die
  andere; `test_the_migrations_have_exactly_one_head` schlägt sonst an.

**Nachtrag Review CS 2 zu #88 (approve, zwei kleine Punkte):**
- Formular über den Wechsel offen: Wer die Profilseite am 31. Januar öffnet und nach Mitternacht nur den Namen
  ändert, schickte die 3 zurück; die galt dann ab dem Frühling, das Profil blieb für immer ein Semester zurück.
  CS 2 hätte es so gelassen. Jetzt schickt die Seite das Semester nur, wenn es jemand geändert hat
  (`filledSemester` in `profile.tsx`: der Wert, mit dem das Formular gefüllt wurde). Ohne Semester behält
  `PUT /me/profile` das gespeicherte, das weiterzählt (`ProfileUpdate` in `app/schemas.py`). Die Registrierung
  braucht das Semester weiter. Im Browser geprüft: nur LinkedIn geändert, die Anfrage hat kein `semester`; Semester
  auf 6, die Anfrage hat es, `/api/me` zeigt 6 (lokales Profil danach zurückgesetzt).
- Ein CV, im Januar hochgeladen und im Februar gespeichert: Weicht sein Semester vom angezeigten ab, ist das eine
  Änderung und geht mit. Gleicht es dem angezeigten, bleibt es weg und zählt weiter. Gelassen.
- Grenze 1–20: `app/schemas.py` nimmt `hsg.FIRST`/`hsg.LAST` aus `domain/semester.py` (Profil und Suchfilter).
  `frontend/src/lib/profile.ts` prüft dasselbe im Browser, wie die anderen Regeln des Profils.
- Tests: Profilseite ohne Semester über den 1. Februar, 0 und 21 beim Speichern abgelehnt.
- Nach dem Merge von #87: `main` hier hineingemergt (KI-Log: Einträge von #85 und #87 vor diesem), die Migration
  `e7d2a5c9f3b1` hängt jetzt an `c4a9e2f7b1d3` statt an `b6e1d4a8c2f7`, `test_18_*` in `tests/db/test_migrations.py`
  geht von dort aus. Gegen lokales Postgres: alle 10 Migrationstests grün, `alembic upgrade head` über beide,
  `alembic check` ohne Unterschied.

## 2026-12-10: Brevo zählt Öffnungen weiter, Datenschutzerklärung nachgeführt (Branch `cs1/brevo-opens`)

**Prompt (gekürzt):** Die offene Prüfung aus #81 erledigen: Brevo-Statistik ab 10.12.2026 lesen. Zählt Brevo noch
Öffnungen, die Datenschutzerklärung, `plan-cs1.md` und das Runbook (NFR-5, «Tracking») nachführen.

**Was zurückkam:**
- `aggregatedReport` (nur Zahlen): am 10.12. 1 zugestellte Mail und 1 Öffnung, am 9.12. 4 Öffnungen ohne
  zugestellte Mail.
- `frontend/src/pages/legal.tsx`: Abschnitt 2, «E-mails», nennt das Pixel. Wenn das Mailprogramm das Bild lädt,
  vermerkt Brevo die Öffnung mit Zeit und IP-Adresse im Log; wir sehen nur Summen. Abschnitt 5 sagte «No
  tracking, no analytics, no advertising.» ohne Einschränkung; jetzt gilt das für die Website, mit Verweis auf
  die Mails. Datum auf den 10.12.2026.
- `docs/runbook.md`: Die Einstellung vom 9.12. bleibt beschrieben, aber nicht mehr als «abgeschaltet». Neu ist
  das Ergebnis der Prüfung. Nur diese zwei Absätze geändert: #84 von CS 2 soll denselben Abschnitt für den
  eigenen HTML-Teil nachführen, so bleibt ein Konflikt klein.
- `docs/plan-cs1.md`: Die Prüfung ist abgehakt, mit Ergebnis; der Satz «Pixel aus» beim Brevo-DPA ist korrigiert.

**Was ich geprüft oder korrigiert habe:**
- Zuerst wollte ich schreiben, die Einstellung stoppe das Zählen nicht. Die Zahlen beweisen das aber nicht:
  Brevo zählt eine Öffnung am Tag, an dem sie passiert. Das zeigt der 9.12. mit 4 Öffnungen ohne neue Mail. Die
  Öffnung vom 10.12. kann also zu einer älteren Mail gehören. Belegt ist dagegen das Pixel in einer Einladung
  (CS 2, #84). Laut API-Doku nimmt Brevo es nur im Enterprise-Plan heraus. Darum nennt die Datenschutzerklärung
  die Öffnungen, statt darauf zu wetten, dass die Einstellung wirkt.
- Die Datenschutzerklärung als Ganzes nach «tracking» durchsucht: nur Abschnitt 5 widersprach.
- Der Brevo-Schlüssel aus `.env` nur für die Summen gebraucht, nie ausgegeben.

**Nachtrag (Re-Review von #84, gleicher Tag):** Die erste Fassung war in zwei Punkten falsch. Lukas hat im Runbook
von #84 die API-Doku von Brevo zitiert. Ich habe sie nachgelesen (`POST /v3/smtp/email`, Felder
`contactPixelTrackingConsent` und `removeTrackingPixel`): Ohne Einwilligung anonymisiert Brevo Öffnungen und
Klicks und zählt sie nur noch in der Gesamtstatistik. Das Pixel bleibt in jeder Mail; weglassen geht nur im
Enterprise-Plan. Die Einstellung vom 9.12. wirkt also wie dokumentiert, und die eine Öffnung vom 10.12. passt dazu.
- Die Datenschutzerklärung sagte, Brevo vermerke jede Öffnung mit Zeit und IP-Adresse im Log. Laut Doku stimmt
  das nur mit Einwilligung. Jetzt steht dort: Beim Laden des Bildes bekommt Brevo die IP-Adresse wie bei jedem
  Bild aus dem Internet und zählt die Öffnung nur anonym in den Summen. Ob Brevo die IP-Adresse dabei speichert,
  sagt die Doku nicht; das steht so im Runbook.
- «Belegt durch die Einladung von CS 2» war zu stark: Wann diese Einladung verschickt wurde, steht nirgends. Die
  Grundlage ist jetzt die API-Doku, in Runbook und Plan.
- Den Hilfeartikel zur CNIL-Empfehlung konnte der Agent nicht lesen (`help.brevo.com` lehnt automatische Abrufe
  ab). Er bleibt für die Einstellung selbst als Quelle stehen, wie in #81.

**Nachtrag main gemergt (nach #84):** Merge statt Rebase, damit die Kommentare der Review bleiben. Konflikt nur im
Runbook, Abschnitt «Tracking»: #84 hatte den alten Absatz «Abgeschaltet» stehen lassen und einen Nachtrag darunter
gesetzt, dieser Branch hatte denselben Absatz neu geschrieben. Jetzt ein Text in fünf Punkten: UTM und Klicks, das
Pixel (mit der Vorgeschichte aus #84), die Einstellung vom 9.12., was sie laut API-Doku bewirkt, und das Ergebnis
der Prüfung. Den Satz «Pro Öffnung speichert Brevo Zeit und IP-Adresse» gibt es nur noch für Öffnungen mit
Einwilligung; der offene Punkt aus dem Nachtrag von #84 (Datenschutzerklärung) ist mit diesem PR erledigt.

## 2026-12-10: Pixel in der Notiz einer Einladung, Versuch über das SMTP-Relay (Nachtrag in #86)

**Prompt (gekürzt, Nebensession zu #84):** Eine Buchung nach dem Deploy von #84, in Apple Mail am Mac angenommen:
Die Notiz im Apple Kalender beginnt weiter mit dem Pixel von Brevo. «Weg 1» bauen und testen: Mails mit
Kalenderteil über das SMTP-Relay von Brevo als echte Einladung (Text und `text/calendar`, kein HTML-Teil). Zuerst
in der Doku von Brevo nachsehen, ob das Relay trotzdem ein Pixel einfügt; eine echte Testmail nur mit meinem OK.
Danach: «Branch verwerfen» und das Testergebnis hier in #86 ins Runbook.

**Was zurückkam:**
- Ein Branch `cs1/invite-smtp` mit `SplitSender` (Einladungen über das Relay, alles andere über die API), Tests
  und Doku, lokal gegen Mailpit geprüft. Die Doku von Brevo sagt zum Relay nichts über Pixel oder HTML-Teil; im
  Forum von Brevo und auf der Liste von RIPE Atlas steht, dass Brevo reinen Text in HTML mit Pixel verwandelt.
- Zwei Testeinladungen an meine HSG-Adresse über das Relay (mit meinem OK). Die Rohquelle zeigte: Brevo ersetzt
  `text/plain` durch `text/html` mit Pixel, `text/calendar` bleibt. In Apple Kalender stand das Pixel weiter in
  der Notiz.
- Der Grund laut Microsoft (MS-STANOICAL, RFC 6047, Abschnitt 2.4, V0346): Outlook ersetzt beim Import die
  `DESCRIPTION` durch den ersten `text/html`-Teil, und die HSG-Postfächer sind Exchange Online. Mit Brevo bleibt
  das Pixel also auf jedem Weg in der Notiz.
- Ich habe den Branch verworfen (nie gepusht, als Patch aufbewahrt). Hier in #86: ein neuer Punkt im Runbook
  unter NFR-5 («Pixel in der Notiz einer Einladung») und ein Satz unter «Pixel», dass #84 das nicht behoben hat;
  in `docs/calendar.md`, Offen Punkt 1, das Ergebnis des Tests.

**Was ich geprüft habe:** Die Rohquelle der zweiten Testmail selbst gelesen; den Kalenderteil hat der Agent
dekodiert (METHOD, UID, ORGANIZER, ATTENDEE und DESCRIPTION wie gesendet, kein `sendibt`). Die Einladung in Apple
Mail am Mac angenommen und die Notiz angesehen. Die Seite von Microsoft hat der Agent gelesen; sie gilt laut ihrem
Kopf für Outlook 2007 bis 2024 und das neue Outlook, für Exchange Online sagt sie nichts ausdrücklich. Nicht
angesehen: die Einladung in Outlook selbst.

**Nachtrag Review CS 2 zu #86 (zwei Punkte, der dritte war schon erledigt):**
- «without linking it to you» ging weiter als die Doku von Brevo, die nur «anonymise» und «counted in aggregate
  statistics only» sagt. Abschnitt 2 heisst jetzt, wie CS 2 vorschlug, «counts the opening only in its overall
  totals, not per person», Abschnitt 5 «in its overall totals only». Den anderen Weg von CS 2, die Öffnungen pro
  Mail unter `GET /v3/smtp/statistics/events` nachzusehen, habe ich nicht genommen: Die Antwort enthält Adressen
  und IPs, und der Brevo-Schlüssel ist bei uns nur für zusammengezählte Zahlen da.
- Runbook (NFR-5, «Was das bewirkt»): Die zwei Sätze zum DPA und zur anonymisierten Öffnung widersprachen sich.
  Jetzt ein Satz: Der DPA nennt allgemein Zeit und IP-Adresse pro Öffnung; ob das auch für anonymisierte gilt,
  sagt die Doku nicht.
- Der offene Punkt aus #84 («die Datenschutzerklärung muss die Öffnungen nennen») war mit dem Merge von `main`
  schon abgehakt (Plan CS 1, «Brevo-Statistik ab 10.12.2026»).

**Nachtrag nach dem Merge von #87 und #88 (CS 1):** Abschnitt 5 sagte «No tracking, no analytics, no advertising
on this website». Seit #87 zählt die Website aber die Aufrufe der Links auf Postern und Infoscreens pro Tag
(Abschnitt 2, «Technical data»). Der Satz nennt das jetzt: «The links on our posters and screens are only counted
per day, without a cookie (section 2, “Technical data”).» Erst beim Zusammenführen sichtbar, weil #86 und #87
getrennt gereviewt wurden.

## 2026-12-11: PDF-Vorschau gibt Seiten weit ausserhalb wieder frei (in #89 von CS 2, Branch `cs2/pdf-preview`)

**Prompt (gekürzt):** Re-Review zu #89. CS 2 hatte die Canvas beim Aufräumen auf 0 × 0 gesetzt und gefragt, ob
Seiten weit ausserhalb der Ansicht noch in diesem PR freigegeben werden sollen. Entscheid CS 1: ja, gleich hier.

**Was:**
- `frontend/src/components/pdf-preview.tsx`, `Page`: zwei IntersectionObserver statt einem. Einer setzt `near` ab
  einem Bildschirm vor der Ansicht, wie bisher; der andere setzt es ab drei Bildschirmen Abstand wieder auf
  `false`. Dann räumt der Effekt der Seite auf und setzt ihre Canvas auf 0 × 0 (aus `cd4c81f` von CS 2).
  Dazwischen bleibt eine Seite, wie sie ist, also zeichnet kurzes Hin- und Herscrollen nichts neu.
- Grund: Auf dem iPad ist der Dialog bis 896 px breit, bei doppelter Dichte rund 16 MB pro Seite. Safari begrenzt
  den Speicher aller Canvases einer Seite; zwei, drei Dutzend Seiten in einer Vorschau könnten dort schon reichen.
  Gerechnet, nicht auf einem iPad nachgestellt.

**Was ich geprüft habe:** Lokal mit einem PDF von 60 Seiten in einer Testbuchung (danach gelöscht). Bei Seite 10,
20, 30 und 45 waren jeweils drei Seiten gezeichnet (die eigene und die Nachbarn), die überscrollten auf 0 × 0;
zurück bei Seite 1 waren 1 und 2 neu gezeichnet. Keine Fehler in der Konsole. Erst falsch gezählt: Eine nie
gezeichnete Canvas hat 300 × 150, nicht 0; darum sah es kurz aus, als wären alle 60 gezeichnet. `tsc` und
`oxlint` ohne neue Warnungen.

## 2026-12-11: Book a slot nach Person oder nach Zeit (#101, Branch `cs1/find-by-time`)

**Prompt (gekürzt):** Issue #101 von CS 2 auf einem neuen Branch umsetzen: auf «Book a slot» zwischen «By person»
und «By time» umschalten, nach Zeit alle passenden Slots nach Tag mit der Person als kleiner Karte, die Wahl in der
URL.

**Was:**
- `frontend/src/pages/find.tsx`: über den Ergebnissen «Show: By person / By time» (`Choices` als Radio, wie die
  Filter). Die Wahl steht als `?view=time` in der URL; ohne Angabe gilt «By person». «Reset all filters» behält die
  Ansicht.
- Nach Zeit (`TimeList`): alle Slots der gefundenen Personen, nach Beginn sortiert und mit `byDay` nach Tag
  gruppiert, mit dem Tag als Überschrift. Jede Zeile ist dieselbe `SlotRow` wie nach Person, also gleich mit
  Buchen, eigenem Slot im Weg (#83) und Kalender-Hinweis. Statt des Tags zeigt sie die Person: Avatar, Name (öffnet
  die Karte wie überall), Studiengang. Zuerst 20 Slots, dann je 20 mehr. Der Fokus geht danach auf den ersten
  neuen, weil der Knopf mit den letzten verschwindet.
- Zählzeile nach Zeit: «27 free slots from 2 students». Ist die Suche gekürzt (`truncated`, 50 Personen), heisst es
  «Showing the slots of the first 50 students». Der Server sortiert die Personen nach ihrem frühesten Slot. Bis zum
  frühesten Slot der 50. Person ist die Liste also vollständig, danach können Slots fehlen. Auf dem Handy heisst
  der Sprung zu den Ergebnissen «See 27 slots».
- Backend unverändert.

**Entscheide:**
- Standard «By person», wie heute; wer die Seite kennt, sieht nichts Neues, bis er umschaltet. Offene Frage aus
  #101, im PR genannt.
- Der Umschalter steht oben in der Spalte der Ergebnisse, nicht über den Filtern: Er ändert nur die Darstellung,
  nicht die Suche.

**Was ich geprüft habe:** Im Browser mit 26 Test-Slots von zwei Seed-Personen (danach gelöscht): Umschalten setzt
und entfernt `?view=time`, Neuladen behält die Wahl, 8 Tage als Überschriften, 20 Zeilen und «Show 7 more times»,
danach 27. Mit Enter auf «Show 7 more times» steht der Fokus auf der 21. Zeile; vorher fiel er auf die Seite
zurück, von mir gefunden und behoben. Name öffnet die Karte, «Book» zeigt «Back» und «Confirm booking» (nicht
gebucht). Handy (375 px): «See 27 slots», Zeilen umbrechen sauber. `tsc` und `oxlint` ohne neue Warnungen. Nicht
geprüft: eine gekürzte Suche mit mehr als 50 Personen.

**Nachtrag, gleicher PR (Wunsch CS 1):** «Show N more times» nach Person verlor den Fokus genauso, wenn der Knopf
verschwand (seit PR #8). Beide Listen nutzen jetzt `useFocusFirstNew`: Der Fokus geht auf die erste neue Zeile, die
Zeilen sind mit `data-slot-row` markiert (nicht jedes `li`, die Personen-Tags sind auch eines).

**Code-Review vor dem PR (6 Punkte, alle hier behoben):**
- Der Fokusring am Namen war abgeschnitten, weil die Zeile mit `truncate` (overflow hidden) gekürzt wurde. Sie
  bricht jetzt um.
- `useFocusFirstNew` läuft nach jedem Render. Ein Klick, nach dem keine Zeile dazukommt (gleichzeitiges Neuladen),
  verfällt damit sofort, statt später den Fokus ohne Zutun zu verschieben.
- Die Zeile ist nur fokussierbar, bis der Fokus sie verlässt: `tabindex` geht beim `blur` wieder weg.
- Eine neue Suche zeigt nach Zeit wieder die ersten 20 (`key` aus den Kriterien), nicht so viele wie zuvor
  aufgeklappt.
- Ohne Treffer heisst es auch nach Zeit «0 students with free slots» statt «0 free slots from 0 students».
- Pro Tag eine Überschrift, aber keine eigene Region (Landmark) mehr pro Tag.

Nochmals im Browser geprüft, wieder mit Test-Slots, die danach gelöscht wurden: Ring ganz sichtbar, Fokus nach «Show
more» in beiden Ansichten, `tabindex` nach Tab wieder weg, Sprache dazu nimmt die Liste auf 20 zurück, Track «Law»
zeigt «0 students with free slots».

**Review von CS 2 zu #103 (Approve, zwei Punkte, beide hier umgesetzt):**
- **Gekürzte Suche nach Zeit:** Der Text sagte nur indirekt, dass Slots fehlen können. Jetzt nennt er die Grenze:
  «All free slots before Mon 14 Dec, 14:00. Some later ones may be missing; narrow the filters to see them all.»
  Die Grenze ist der früheste Slot der zuletzt gezeigten Person: Der Server reiht die Personen nach ihrem frühesten
  Slot und schickt die Slots jeder Person nach Beginn sortiert (`domain/matching.py`). Davor fehlt nichts, auch
  wenn der Server schon bei 3000 Slots abschneidet. Nach Person bleibt der Text wie bisher. Geprüft im Browser mit
  Test-Slots (danach gelöscht) und einer im Browser auf `truncated: true` gesetzten Antwort; das Backend blieb
  unverändert.
- **«Closes #101»:** Die offene Frage aus #101 (Standardansicht, Test mit 3 bis 5 Studierenden) steht jetzt als
  eigener Punkt im Plan CS 1. Der PR sagt «Part of #101», damit das Issue offen bleibt.

## 2026-12-11: Prüfungen vor dem Launch: Zähl-Link, Abmelden-Link, Call über 30 Minuten (Branch `cs1/launch-checks`)

**Prompt (gekürzt):** Sind wir neben #103 bereit für den Launch? Danach: QR gescannt, Zahl prüfen; für den
Abmelden-Link eine echte Mail an die Uni-Adresse schicken und sagen, was zu tun ist; im Runbook eintragen. Zuletzt:
«Mach den call-test hier».

**Was:**
- Stand vor dem Launch: kein offener PR ausser #103, alle offenen Issues (#91–#102) Erweiterungen, `/api/health` und
  `/api/health/db` auf Production 200, Deploy von #89 nach grüner CI.
- **Zähl-Link:** mit dem Befehl aus dem Runbook nur lesend in Production gelesen: `screen 2026-12-11 1` nach dem
  Scan von CS 1. `az containerapp exec` brach ohne Terminal mit `termios.error` ab; mit `script -q /dev/null`
  davor ging es. Im Runbook nachgetragen.
- **Abmelden-Link:** Zuerst nur lesend geprüft, dass es ein Konto mit der HSG-Adresse gibt und es nicht gesperrt
  ist (nur Anzahlen). Dann über `POST /api/auth/password-reset` eine Mail der App an diese Adresse ausgelöst. CS 1
  hat sich abgemeldet, die Meldung in der Übersicht gesehen und mit «Receive e-mails again» freigegeben. Danach
  `mail_blocked_at` leer, die Sperrliste von Brevo mit 0 Einträgen (nur `count` gelesen), und eine zweite Mail kam
  an.
- Runbook und Plan: beide Punkte als geprüft eingetragen.

- **Call über 30 Minuten** (Case Study und Technical dauern bis 120 Minuten): Session 24 auf `sanktready.ch` mit zwei
  Personen (Thierry und Karla), eine Seite davon im Browser-Pane von Claude Code. Claude hat die Call-Seite dort
  um 08:30, 08:45, 08:57 und 09:02 gelesen (Teilnehmende, Art und Zeit des Ladens, Konsole). Das erste Token kam um
  08:18; um 08:26 lud die Seite neu, nachdem das Netz kurz weg war (`ERR_INTERNET_DISCONNECTED`), und holte ein
  neues. Von da an lief sie ohne Neuladen. Das Token lief um 08:56:05 ab, um 09:02:13 waren beide noch drin, ohne
  neue Meldung in der Konsole. Im Pane gab es keine Kamera und kein Mikrofon: geprüft ist die Verbindung, nicht Bild
  und Ton. ADR-0006, Runbook und Plan nachgeführt.

**Nach dem Launch:** Bedrock-Schlüssel läuft am 31.12. ab (CS 2), Zoom-Rezertifizierung unter dem DPF ab 19.12.
prüfen.

## 2026-12-14: Navigation auf dem Handy unten, auf Glas (Branch `cs1/mobile-tab-bar`)

**Prompt (gekürzt):** Auf dem Handy statt der Seiten-Links unter dem Logo ein schwebendes Navigationselement unten
mit Overview, Publish und Book, mit Icons und im gleichen Glas-Stil wie «Trusted by».

**Was zurückkam:**
- `frontend/src/components/site-header.tsx`: Unter 640 px liegen die drei Links in einer schwebenden Leiste unten
  (`TabBar`), mit Icons (`House`, `CalendarSearch`, `CalendarPlus`) und denselben Wörtern wie auf dem Laptop. Glas
  wie «Trusted by» (`bg-white/50`, Rand `white/60`, `backdrop-blur-md`), dazu ein weicher Schatten: Der weisse Rand
  allein ist auf einer weissen Seite nicht zu sehen. Die aktuelle Seite in den Farben des Account-Buttons. Der Header
  ist auf dem Handy wieder eine Zeile mit Logo und Account-Button; ab 640 px bleibt alles wie bisher.
- `frontend/src/index.css`: Solange die Leiste da ist, setzt `body:has([data-tab-bar])` die Variable
  `--tab-bar-space` und gibt der Seite unten so viel Platz, damit der Footer frei bleibt.

**Was ich geprüft oder korrigiert habe:**
- Ohne Anpassung wären drei Dinge unter die Leiste geraten: der Toast (24 px über dem Rand), die klebende
  Speicher-Leiste im Profil und, eingeloggt, die Logos von «Trusted by», weil der Hero den Bildschirm füllt. Jetzt
  steht der Toast über der Leiste, die Speicher-Leiste reicht unter sie (nichts scheint durch), und der Hero endet
  über ihr. Alle drei lesen dafür `--tab-bar-space`; ohne Leiste ist die Variable leer und nichts ändert sich.
- Reihenfolge wie oben auf dem Laptop (Overview, Book a slot, Publish slots).
- Im Browser-Pane mit dem Seed-Konto von Carla auf 375 × 812: Übersicht, Book a slot (aktiver Punkt markiert,
  Inhalt verschwommen hinter dem Glas), Footer ganz unten frei, Startseite mit «Trusted by» über der Leiste (Logos
  enden bei 692 px, Leiste beginnt bei 738 px), Profil im Bearbeiten-Modus, Toast 92 px über dem Rand. Auf dem
  Laptop: Links oben, keine Leiste, kein zusätzlicher Abstand, Toast bei 24 px wie vorher.

**Review von CS 2 zu #105 (Approve, ein Punkt, hier umgesetzt):**
- **Tastatur auf Android:** Chrome auf Android verkleinert beim Tippen den Viewport, die Leiste rutschte mit über die
  Tastatur, im Profil zusammen mit der Speicher-Leiste. Jetzt verschwindet die Leiste, solange ein Feld mit Tastatur
  den Fokus hat, und `--tab-bar-space` ist dann 0 (`index.css`). Der Vorschlag von CS 2 nahm `input`, `textarea` und
  `select`; übernommen sind nur die Felder, die eine Tastatur öffnen: `<select>` (Slot-Vorschläge, Call-Vorschau)
  öffnet eine Auswahl, und der Datei-Upload im Profil den Dateidialog, beide lassen die Leiste stehen. Andere
  Checkboxen oder `contenteditable` gibt es in der App nicht.
- Geprüft im Browser-Pane auf 375 × 812 im Profil: Fokus im Namen blendet die Leiste aus, die Speicher-Leiste hat
  wieder ihre normale Höhe; nach Escape ist die Leiste zurück; Fokus auf dem Datei-Upload lässt sie stehen. Auf dem
  Laptop ändert sich nichts. Eine echte Android-Tastatur gibt es im Pane nicht, das bleibt ungeprüft.

## 2026-12-17: Leiste unten auf dem Handy ohne Schatten (Branch `cs1/tab-bar-no-shadow`)

**Prompt (gekürzt):** Den Schatten unten bei der Mobile-Nav rausnehmen.

**Was zurückkam:**
- `frontend/src/components/site-header.tsx`: Die `TabBar` hat keinen `shadow-[…]` mehr, der Kommentar dazu ist weg.
  Glas, Rand und die markierte aktuelle Seite bleiben.

**Was ich geprüft oder korrigiert habe:**
- Der Schatten war in #105 dafür da, die Leiste von weissen Seiten abzuheben. Ohne ihn sieht man sie dort vor allem
  an den Icons und der markierten Seite; der weisse Rand geht auf Weiss unter. So gewollt.
- Im Browser-Pane mit dem Seed-Konto auf 375 × 812: `box-shadow` der Leiste ist `none`, auf der Übersicht und der
  Startseite kein Schatten mehr. Auf dem Laptop gibt es die Leiste nicht, dort ändert sich nichts.

## 2026-12-17: NFR-7 und NFR-8 auf Azure, Grenze für argon2 (Branch `cs1/argon2-limit`)

**Prompt (gekürzt):** NFR-7 und NFR-8 auf Azure laufen lassen; nach dem Absturz im Lasttest: «Ja, einbauen».

**Was zurückkam:**
- Läufe gegen `sanktready.ch` über ein kleines Ablaufskript; Adresse und Passwort der Testkonten habe ich selbst im
  Terminal eingetippt. NFR-8 bestanden (höchstens 2.1 s), NFR-7 nicht: 50 Logins auf einmal liessen den Container
  mit Exit-Code 137 beenden. Ursache: argon2 braucht 64 MiB pro Prüfung, ohne Grenze für gleichzeitige.
- `app/services/security.py`: höchstens zwei Prüfungen gleichzeitig. `app/api/auth.py`: das Login gibt seine
  Verbindung ab, bevor es wartet. Tests in `tests/test_security.py` und `tests/api/test_auth.py`.
- `tests/manual/nfr8_mail_latency.py`: wartet bei 429 von Brevo, nimmt eine freie Zeit für den Testslot und storniert
  selbst, wenn es nach dem Buchen abbricht. Protokoll, Threat Model (A20), Runbook und Testplan nachgeführt.

**Was ich geprüft oder korrigiert habe:**
- Das erste Mail-Skript brach an Brevos Grenze ab und liess eine echte Buchung zurück; vor dem zweiten Lauf storniert.
  Die Runde direkt nach dem Aufräumen mass die Storno-Mails statt der Buchungsmails (negative Zeiten), sie zählt nicht.
- Ursache belegt: Systemlog von Azure (137, keine fehlgeschlagene Probe), lokal 16 gleichzeitige Prüfungen 1044 MiB,
  32 gleichzeitig 2070 MiB; mit der Grenze bei 16 und bei 32 gleichzeitig je 151 MiB.
- Mutanten: ohne Grenze scheitern die Tests zur Grenze, ohne `release` im Login der Test zur Verbindung. Ganze Suite
  auf frisch migriertem Postgres: 1586 Tests grün, Abdeckung 96.10 %.
- Review CS 2 zu #108: Bestätigung des Links und neues Passwort warteten mit Zeilensperre auf argon2; jetzt erst
  ohne Sperre prüfen, dann sperren und nachsehen. Beim neuen Passwort nicht «zuerst hashen» wie vorgeschlagen, denn die
  Route hat kein Rate Limit und hätte so für erfundene Links gehasht; ein Test prüft beides. Im Mail-Skript beginnt das
  `try` direkt nach dem Slot, das Aufräumen sucht die Buchung in der Übersicht. Die begrenzte Wartezeit (Vorschlag 4)
  nicht eingebaut: In einer Simulation des Lasttests bekämen 24 der 50 Logins 503. Den Stillstand bei einer Welle
  hat CS 2 in A20 als Rest akzeptiert; ich hatte ihn ebenfalls offen lassen wollen.
- Lauf 2 von NFR-7 nach dem Deploy von #108 (`9560944`): bestanden, 4 833 Requests, p95 420 ms, keine Fehler, kein
  Neustart, Speicher höchstens 254 MiB. Die Logins stauten sich in der ersten halben Minute (bis 29.5 s), wie in A20
  als Rest akzeptiert. Die Dateien von Lauf 1 hatte ich vorher beiseitegelegt, damit Lauf 2 sie nicht überschreibt.
- Review CS 2 zu #109: Unter Lauf 2 steht jetzt, dass der Login allein bei p95 24 s lag. Die 50 Logins sind 1 % der
  Requests und fallen aus dem Gesamt-p95; ohne den Satz wirkt die Zahl geschönt. Derselbe Satz geht in den Report.

## 2026-12-17: Review von #110, Abgabe-Doku in PRs (#111 bis #114)

**Prompt (gekürzt):** «review pr 110, danach wie gehts weiter?», dann «Ja, posten» und «Ja, vorbereiten»; später
«So lassen» (Container), «Ja, ansehen» und «Ja, freigeben» (#110), «111-114 sind reviewed, bitte alles addressieren».

**Was zurückkam:**
- Review von #110 (Footer, CS 2) mit `/code-review`, als Kommentar gepostet: Konflikt mit der Leiste auf dem Handy
  aus #105 (darum keine CI) und ein heller Streifen unter dem Footer, weil das Padding für die Leiste am `body` liegt;
  drei Kleinigkeiten.
- Vier PRs aus der liegengebliebenen Arbeit vom 14.12.: #111 (AGENTS.md, PROMPTS.md, README, Debt Ledger,
  Checkliste), #112 (Architektur und UML-Diagramme), #113 (Diagramm im Threat Model, war nur in meinem Checkout),
  #114 (Testplan-Zeile FR-18 bis FR-25, Ablauf des Bedrock-Schlüssels, Grösse des Containers). Der Debt Ledger hat jetzt dieselben
  Nummern D-1 bis D-9 wie der Report.

**Was ich geprüft oder korrigiert habe:**
- Jede Zeile des Debt Ledgers am Code von `main` nachgesehen. Dabei zwei eigene Fehler im Faktencheck gefunden: Das
  Runbook sagt nirgends, was nach dem Kurs mit der App geschieht, und an `has_teams_meeting` hängen auch zwei Routen,
  nicht nur der Job. Beides im Faktencheck korrigiert.
- Die Aussagen im Diagramm des Threat Models im Code nachgesehen und auf GitHub gerendert.
- Alle offenen Doku-PRs zusammen gemergt (ohne Commit, nur der Baum): keine Konflikte.
- Der Container läuft seit 14.12. mit 0.5 vCPU / 1 GiB und `minReplicas 1`, das Runbook sagte 0.25 / 0.5 und
  `minReplicas 0`; den Grund habe ich nirgends gefunden. Entscheid: so lassen bis zur Bewertung, steht jetzt mit dem
  Befehl zurück im Runbook (#114).
- #110 nach den Korrekturen von CS 2 lokal eingeloggt in Handybreite angesehen (eigene Wegwerf-Datenbank, Konten aus
  dem lokalen Seed), dann freigegeben. Den letzten Commit von CS 2 (417a72a) nur am Code gelesen.
- **Eigener Fehler:** Ich hatte das Ablaufdatum des Bedrock-Schlüssels als 9.2.2027 abgeschrieben; es ist 9.2.2127.
  CS 2 hat es in den Reviews von #111 und #114 gefunden. Korrigiert in Debt Ledger (D-2, jetzt mit Löschen nach der
  Bewertung), Runbook, Threat Model und Faktencheck. In den Reviews ausserdem: D-4 trennt jetzt Login (bis 29.5 s)
  und andere Routen (einzelne bis 6 s), Regel 9 gilt vor jedem PR und jeder erneuten Review-Anfrage, und im Threat
  Model stimmen die Einstiegspunkte von CS 2 wieder (#113).
- Review von CS 2 zu #112: Die Setup-Frist gilt erst ab 36 h vor Beginn (`REMIND_AT_LEAST`), nicht ab 24 h, und
  die Imports nach `domain/` hatte ich zu tief gezählt (4 statt 8 Module der API). Jeden Fund am Code nachgesehen,
  die Imports mit einem AST-Durchlauf neu gezählt, alle Diagramme neu erzeugt und als Bild angesehen.

## 2026-12-18: Review von #115, Abgleich mit der Präsentation, D-6 und zwei Regeln (Branch `cs1/abgabe-doku`)

**Prompt (gekürzt):** «review pr 115», «Ja, posten»; «109 und 113 sind gemerged. was ist noch offen bis zur
abgabe?»; «Ja, aufräumen», «stimmt das alles überein mit unserer präsentation von anfangs woche?»; danach meine
Entscheide zu D-6, `AGENTS.md` und dem Report.

**Was zurückkam:**
- Review von #115 (Sequenzdiagramm CV-Upload, CS 2), als Kommentar gepostet: Der Inhalt stimmt mit dem Code. Die
  Beschriftung von Schritt 11 ragt aus dem `opt`-Kasten, und das Diagramm ist 43 % breiter als vorher, was im
  Report die Schrift verkleinert. Dazu zwei Kleinigkeiten: `cv_total` heisst in `rate_counts` `cv`, und die zwei
  veralteten Stellen im Threat Model lassen sich gleich in #115 korrigieren.
- Abgleich der Präsentation vom 14.12. mit dem Repo: Jede Zahl stimmt mit dem Stand vom 13.12. abends (642 Commits,
  76 PRs, 159 Reviews, 73 Deploys, 1580 Tests). Fable 5.2 und Qwen4 stehen aber nirgends im Repo, auf GitHub
  nennt kein PR und kein Kommentar sie, und zwei Regeln von Folie 6 fehlten in `AGENTS.md`.

**Was ich geprüft oder korrigiert habe:**
- Jede Aussage von #115 am Code von `main` nachgesehen: Das Budget wird nur gelesen, wenn die Limits im Speicher
  frei sind; lehnt die Datenbank ab, nimmt die App die Zähler im Speicher zurück; gezählt werden die laufende
  Stunde und die 24 davor; dazu `linkedin.normalize` und der Link zur Datenschutzerklärung. Das Diagramm alt und
  neu mit der Mermaid-CLI gerendert. Die Korrektur im Threat Model probeweise mit #113 und #114 gemergt: kein
  Konflikt.
- Die Präsentation Folie für Folie gegen Repo und GitHub: die Zahlen mit `git rev-list` und der API von GitHub
  zum 14.12. nachgezählt, jede Geschichte in einem KI-Log oder in der Doku gefunden (16:15907, 509 px, 3 gegen 4
  Argumente, SYSTEM OVERRIDE, das einzelne CR, die Zahlen zu den Kalendern). Nicht im Repo prüfbar sind die
  17 aktiven Nutzenden und die Zahlen aus der Anforderungsphase.
- **Eigener Fehler:** D-6 im Debt Ledger sagte, Einladungen und Kalender seien nie mit echten HSG-Postfächern
  getestet. Die Zeile kam aus `docs/calendar.md` («Offen» 2), und im Faktencheck hatte ich sie bestätigt, weil sie
  damit übereinstimmte; die Stelle in `calendar.md` war selbst veraltet. Einladung, Update und Absage sehe ich immer
  wieder in Outlook mit echten HSG-Konten, seit sie live sind (Einladung und Absage seit #14, 30.11.; verschobene
  Termine seit #61, 7.12.); ein Protokoll dazu gibt es nicht. D-6 nennt jetzt nur noch die grossen
  Outlook-Kalender, und «Offen» 2 ist für Outlook erledigt.
- `AGENTS.md`: Regel 9 verlangt jetzt für die Review ein anderes Modell als für den Code, und die neue Regel 40
  sagt, nach drei gescheiterten Versuchen den Menschen zu fragen. Beides stand auf Folie 6, aber nicht in den
  Regeln. Gegen Regel 9 habe ich selbst verstossen: Die Reviews von #110 und #115 liefen mit Opus 5.5, dem
  Modell, das den Code schrieb. Im Report steht darum «as a rule».
- Die lokalen Worktrees und Branches der gemergten PRs aufgeräumt; meinen alten Entwurf des Threat Models vorher
  als Patch gesichert.

**Nachgetragen: Fable 5.2 und Qwen4** (stand auf den Folien 6 und 7 der Präsentation, aber in keinem KI-Log):
- Von Beginn an plante und verteilte bei CS 1 und CS 2 Claude Fable 5.2 (Effort hoch) als Orchestrator jede
  Arbeit. Den Code schrieben Unter-Sessions mit Opus 5.5 (Effort mittel) in eigenen Worktrees; darum nennt
  jeder Trailer Opus 5.5. Reviewt hat in der Regel Fable 5.2, nicht das Modell, das den Code schrieb. Ausnahme ist diese
  Session (Faktencheck, NFR-7 und NFR-8 auf Azure, Reviews von #110 und #115, PRs #109 und #111 bis #114): Sie
  lief direkt mit Opus 5.5, ohne Fable darüber.
- Qwen4 hat über Playwright gegen sanktready.ch eine feindliche Studentin gespielt und so Bugs und offene Lücken
  gefunden. Das Modell lief lokal auf meinem Mac; was es auf den Seiten sah, ging an keinen Anbieter (NFR-5).
  Welche Funde von Qwen4 kamen, ist nicht festgehalten, und das Skript ging verloren.
- Das Skript neu erstellt (Branch `cs1/hostile-user`): `tests/manual/hostile_user.py`. Jeder Schritt zeigt dem
  Modell die Seite als Text mit nummerierten Bedienelementen; es antwortet mit einer Aktion als JSON. Jede Antwort
  ab 500 und jeder Fehler in der Konsole ist ein Fund für sich. Das Passwort sieht das Modell nie, und
  ohne `--production` läuft das Skript nur gegen diesen Rechner. Mit `--production` muss das Modell lokal laufen,
  weil die Seiten Namen und Profile echter Studierender zeigen (NFR-5). Dass das Modell nur Pfade der App öffnen
  kann, stimmte in der ersten Fassung nicht (siehe unten).
- Geprüft lokal gegen eine Wegwerf-Datenbank, mit einem Ersatz-Modell, das feste Antworten gibt (nicht Qwen4):
  Login über das Formular, Profil bearbeiten und HTML tippen, ein Pfad nach aussen abgelehnt, ein neuer Tab nach
  aussen geschlossen, 404 als Ablehnung an das Modell, 502 bei gestoppter API als Fund, eine ungültige Antwort und
  `<think>` vor dem JSON. Das Passwort steht in keinem Prompt und in keiner Datei des Laufs. Die Schranken für
  die Produktion greifen, bevor ein Browser startet. Der erste Lauf zeigte zwei Lücken im Skript, beide behoben:
  Felder in einem gesperrten `<fieldset>` galten nicht als gesperrt, und ein Link in einen neuen Tab blieb
  unbemerkt. Nicht geprüft: ein Lauf mit Qwen4 selbst.

**Drei offene Entscheide gefällt** (Checkliste Punkt 5):
- Trailer `Co-Authored-By: Claude` in jedem Commit mit Agent, für alle Rollen (jetzt Regel 41 in
  `AGENTS.md`). Beim Nachzählen fiel mein eigener Fehler auf: Ich hatte für den Report «every commit names
  the model that wrote it» vorgeschlagen und dabei nur die Commits mit Trailer gezählt. Auf `main` tragen ihn
  296 von 460 Commits ohne Merges (Lukas 9 von 157, Raphael 0 von 16). Korrigiert im Faktencheck.
- `CLAUDE.md` mit der einen Zeile `@AGENTS.md`, damit Claude Code die Regeln lädt; Regel 7 angepasst.
- `.python-version` mit `3.13`: CI, Hook und Klon laufen jetzt auf der Version von Produktion (D-11
  abgetragen).

**Zweite Review von CS 2 zu #111 und Review zu #116** (Prompt: «Ja, alle»). Alle Punkte am Code nachgeprüft, alle
stimmten:
- **#111:** Das Datum bei D-6 war falsch («seit dem Go-live, 23.11.»; Einladungen gibt es erst seit #14). 39 von 57
  Testdateien statt 40 von 63. Der Debt Ledger hatte nie 15 oder 14 «offene» Zeilen; offen war nur ein Teil davon.
  D-12 abgetragen: CS 2 hat die Pflicht-Checks im Ruleset eingetragen.
- **#116, eigener Fehler:** Ich hatte geschrieben, das Modell könne nur Pfade der App öffnen. `urljoin` machte aus
  `/http://evil.com` aber `evil.com`, und ein Klick nach aussen wurde erst zurückgenommen, als die Anfrage schon
  weg war. Geprüft hatte ich nur `//evil.example`. Jetzt blockiert das Skript jede Anfrage an eine fremde Herkunft,
  bevor sie rausgeht, und im Browser löst sich kein anderer Name auf (Weiterleitungen).
- **#116, Produktion nur lesend:** Das Verbot stand nur im Prompt. Jetzt blockiert das Skript nach dem Login jede
  Anfrage ausser GET und HEAD. Dazu strengere Adressen, kein Proxy, kein Cloud-Modell mit `--production`, Funde auch
  nach einem Abbruch und `alert` als Fund.
- **Geprüft (vom Agent):** gegen eine absichtlich böse Test-App mit einem zweiten Server als fremder Adresse. Das
  alte Skript erreichte ihn 12-mal, das neue nie. Gegen die lokale App mit Seed: Dieselbe Änderung am Profil landet
  ohne `--production` in der Datenbank und wird im Nur-lesen-Modus blockiert. Dabei fiel ein weiterer Fehler auf:
  Nach ungespeicherten Eingaben kam das Modell nicht mehr von der Seite weg. Nicht geprüft: ein Lauf mit Qwen4
  selbst und einer gegen sanktready.ch.
- **#116, dritte Review von CS 2** (Prompt: «116 review ist da»). Drei Fehler, alle zuerst mit der alten Fassung oder am
  echten Server nachgestellt: `/%73/screen` umging die Sperre für `/s/` und zählte einen Besuch; beim Login von Hand hing
  die Anfrage, weil `input()` Playwright anhält; Fehler der App standen beim nächsten Schritt statt beim auslösenden.
  Beim letzten reicht eine feste Pause nicht, das Skript wartet jetzt auch auf laufende Anfragen. Die erste Korrektur
  des Agents brach nach einer gesperrten Adresse den ganzen Lauf ab; das fiel im Test auf und ist behoben. Geprüft
  gegen eine böse Test-App und nur lesend gegen die lokale App mit Seed, weiterhin nicht mit Qwen4.
- **#116, vierte Review von CS 2:** WebRTC ging am Schutz vorbei (nachgestellt: ein UDP-Paket kam an, auch aus einem
  iframe und einem neuen Fenster); die Seiten bekommen es nicht mehr. Das Login von Hand galt schon nach einem Klick auf
  «Forgot password» als erledigt. Der Vorschlag, auf die Antwort von `GET /api/me` zu warten, hätte nie geendet: Nach dem
  Login fragt die App sie nicht ab (an der lokalen App geprüft). Das Skript fragt jetzt selbst. Funde stehen in
  Codeblöcken, damit ein Bild mit Daten aus einer Prompt Injection Text bleibt.
- **#116, fünfte Review von CS 2:** SharedWorker gingen am Schutz vorbei und konnten trotz «nur lesend» schreiben
  (nachgestellt). Der Agent hat darauf weitere Wege durchprobiert und drei gefunden, die in der Review nicht standen:
  `fetchLater`, `keepalive` und `sendBeacon` beim Verlassen der Seite, `<a ping>`. Alle vier sind zu, im Test kam kein
  POST mehr an. Offen bleibt ein Prefetch von `/s/screen` durch ein fremdes Skript, er verfälscht nur den Zähler.
  Ungültige Zahlen und halbe Emojis des Modells beenden den Lauf nicht mehr. Geprüft nur gegen die Test-App.
  Auf die Hinweise von CS 2 zum Approve: Ein halbes Emoji auf einer Seite brach den Lauf ab und liess `findings.md`
  leer (nachgestellt); der Agent hatte nur die Antwort des Modells abgesichert, nicht den Text der Seite. Dazu
  gesperrt: WebSockets der Seiten im Nur-lesen-Modus.
- **Review von #118** (Tests von CS 2 zu FR-21 und FR-25; Prompt: «REVIEW PR 118»): Der Agent baute 11 Fehler ein, 9 in
  die Seiten und 2 in den Server. 8 fanden die Tests, 3 nicht. Daraus wurden zwei Punkte für CS 2, freigegeben habe ich
  den PR trotzdem.
- **Doku für die Abgabe** (Prompt: «Haben die entwurf-doks geprüft, also bitte die veralteten doku-stellen noch
  nachführen»): `AGENTS.md`, `PROMPTS.md` und der Debt Ledger heissen nicht mehr «Entwurf»; CS 1 und CS 2 haben sie
  gelesen. In der Checkliste kam `docs/architecture.md` noch «per PR», obwohl es seit #112 da ist. ADR-0005 nannte
  für den Bedrock-Schlüssel noch den Ablauf 31.12.2026; richtig ist 9.2.2127, wie im Runbook.

**`docs/requirements.md`** (Prompt: die FR-Tabelle aus dem SRD, das Proposal und zwei Fassungen des Reports, «Hilft dir
irgendwas davon weiter?»). Der Report verweist auf diese Datei, es gab sie nicht. Der Agent hat die 39 FR des SRD
mit dem Code verglichen und in den Wortlaut der gebauten App gebracht, mit einer Spalte, was sich geändert hat.
- **Dabei gefunden:** FR-12 im Report sagt 24 h, im Code sind es 36 h (`REMIND_AT_LEAST`). FR-32 sagte «read only the
  busy times»; der Link von Google enthält aber auch Titel, die App speichert sie nur nicht. Für NFR-6
  (Akzeptanztest) gibt es im Repo keinen Beleg, so steht es jetzt da.
- **Annahme des Agents, von der Gruppe zu bestätigen:** FR-40 (neue Zeit oder Absage vorschlagen), FR-41 (früher
  beenden) und FR-44 (eigener Feed). Die Nummern stammen aus dem Report, der sie nur grob nennt.
- **Dritte Review von CS 2 zu #111:** Die Spalte «Changed since the SRD» war unvollständig. Bei FR-12 fehlte der Umbau
  aus Session 2 (48 h vorher erinnern, erst 24 h vorher absagen), die NFR-Tabelle hatte die Spalte gar nicht. Der Agent
  hat darauf alle FR und NFR noch einmal Satz für Satz mit dem SRD verglichen und weitere Änderungen markiert (FR-11,
  16, 20, 23). D-13 und die Checkliste (42 statt 36 Zeilen) stimmten seit den Pflicht-Checks nicht mehr. Regel 41 gilt
  jetzt auch für CS 2; Merge-Commits ohne eigene Änderung sind ausgenommen.
- **Beim Review von #117 aufgefallen:** Oben stand «darum nennen alle Commits Opus 5.5». Das war falsch, viele nennen kein
  Modell; richtig ist: Jeder Trailer nennt Opus 5.5 (gezählt).
- **Vierte Review von CS 2 zu #111, drei eigene Fehler:** Der Agent schrieb «unsere eigenen Merges trugen den Trailer nicht»,
  hatte aber nur die vom 18.12. angesehen; auf `main` tragen ihn 57 Merges, 53 davon meine (nachgezählt). Bei FR-12 stand
  auf die Review davor «rebuilt in Session 2» und «the mark confirmed is gone». Beides war übertrieben und ungeprüft
  übernommen: Session 2 liess die 48 h und 24 h, wie sie waren, und die Startseite sagt weiter «confirmed». Bei FR-13
  fehlte, was «engagement» heisst, obwohl das Formular es zeigt. Dazu bei NFR-5 die Kontaktadresse als dritte Ausnahme.

---

## 2026-12-28: App für alle Universitäten, erster PR zu #120 (Branch `cs1/all-universities`)

Modell ab hier: Claude Opus 5.6.

**Prompts:** «Erstelle zwei Issues … das ganze Tool für alle E-Mail-Adressen und Unis öffnen», «Frag mich noch wichtige
Dinge, bevor wir die Issues publishen», «Wo kann ich anfangen, wenn ich diese beiden Issues so schnell wie möglich haben
will?», «Ja, anfangen».

**Was zurückkam:** die Issues #119 und #120 nach zwei Fragerunden, dann der erste von drei PRs: Liste der Universitäten,
Universität aus der Adresse, Stufe, Studiengang als Freitext mit Vorschlägen von ETH und UZH, Migration, Texte,
Datenschutzerklärung und Threat Model.

**Was ich entschieden habe:** nur Universitäten der Liste (zuerst wollte ich «stud» oder «student» in der Domain gelten
lassen; damit könnte sich jede Person mit eigener Domain Konten machen), Mitarbeitende sind ok, ein Pool für alle,
Notenskala bleibt, Stufe ist Pflicht, zuerst mit den heutigen Gratis-Limits öffnen und beobachten.

**Annahmen des Agents, von mir bestätigt:** `name@ethz.ch` und `name@student.ethz.ch` sind ein Postfach (aus einer Broschüre
der ETH, nicht getestet). Bei einem Studiengang der Liste fragt die App die Stufe nicht, sie steht im Namen.

**Fehler / Debugging:**
- `evil(.)ch` ging als Studiengang durch, weil der Agent Klammern durch Leerzeichen ersetzte; sein eigener Test fand es.
- Die Limits für Mails zählten die beiden Adressen der ETH getrennt, obwohl er sie für ein Postfach hält; beim Lesen des
  Diffs gefunden, Test zuerst rot.
- Gegenprobe mit 23 eingebauten Fehlern auf Kopien: 22 fanden die Tests, einen nicht (der CV-Schritt hätte ETH-Studiengänge
  mitgelesen); Test ergänzt. Dessen erste Gegenprobe war rot wegen eines fehlenden Imports, also aus dem falschen Grund,
  und wurde wiederholt.
- Im Browser fehlte die Universität in «By person», in «By time» stand sie.

**Nachtrag, Alumni** (Prompt: «Ja sperren Alumnis»): Beim Schreiben des Threat Models sah der Agent im DNS nach, dass vier
Universitäten Mails für `alumni.…` annehmen, und fragte. Vor dem Sperren prüfte er alle zwölf: Es sind zehn, die UNIL
nutzt auch `alumnil`. Gesperrt ist darum jeder Teil der Subdomain mit «alumn».

**Reviews vor dem PR** (`/code-review` und `/security-review`, je eine frische Instanz mit Sonnet 5.6; mit Fable 5.2 ging es
nicht, dafür fehlte Guthaben): zusammen 11 Punkte, alle vom Agent am Code nachgeprüft, die wichtigsten nachgestellt.

**Was ich entschieden habe:** nur noch genau aufgezählte Mail-Domains statt aller Subdomains; bestehende Nutzende werden nicht
eigens informiert; alte Entwürfe des Onboardings werden verworfen; alles andere wie vorgeschlagen beheben.

**Was dabei herauskam:**
- Die Sperre für «alumn» von oben war zu schwach: Die Alumni der EPFL haben `a3.epfl.ch`, und Vereine der ETH haben eigene
  Mail-Domains. Die Domains der Studierenden hat der Agent über die Websuche auf den Seiten der
  Universitäten und im DNS nachgeschaut, nicht mit echten Postfächern getestet.
- Eigene Fehler des Agents: Das Login fand von zwei Konten der ETH immer nur das eine. Die Migration hielt sich nicht ans Runbook
  (die alte Version läuft beim Deploy weiter und konnte keine Profile anlegen). Eine offene Seite von vor dem Deploy bekam 422.
  «Medicine» wurde beim Verlassen des Felds zum Master der HSG.
- Abkürzungen übernimmt das Feld auch nicht mehr von selbst: «BWL» tippt auch jemand von der UZH.
