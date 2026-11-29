# ADR-0002: Hosting auf Azure for Students, Mail über Brevo

- **Status:** beschlossen; die Region ist ersetzt durch ADR-0004 (Poland Central)
- **Datum:** 2026-11-22
- **Verantwortlich:** CS 1
- **Betrifft:** NFR-5, NFR-7, NFR-8; FR-1, FR-2, FR-8, FR-9, FR-12, FR-23, FR-24, FR-30

> **Nachtrag 23.11.2026:** Die Region ist jetzt **Poland Central** statt Switzerland North, weil Azure
> dort keinen Postgres-Server für das Studenten-Abo anlegt. Details und alle Versuche in ADR-0004. Die
> übrigen Entscheide gelten weiter. Ausserdem: Image in GHCR (mit GitHub-Token), Deploy per OIDC über
> eine Managed Identity, Umgebung im Modus WorkloadProfiles (siehe `docs/runbook.md`).

> **Nachtrag 28.11.2026:** Die Domain ist jetzt **`sanktready.ch`** statt `sanktready.tsuhner.com`,
> der Absender `noreply@sanktready.ch`. Registrar und DNS: zuerst Swizzonic, am selben Tag zu Metanet
> umgezogen. Die alte Adresse ist abgeschaltet, nicht weitergeleitet. `www.sanktready.ch` leitet in
> der App auf `sanktready.ch` weiter. Einträge und Befehle im Runbook, Abschnitt «Eigene Domain».

## Kontext

NFR-5 verlangt, dass personenbezogene Daten nur in der Schweiz oder der EU liegen. Das Budget ist
null; Hintergrundjobs (Erinnerungen, Fristen, Löschungen) müssen zuverlässig laufen.

## Entscheid

- **App:** Azure Container Apps auf dem Abo «Azure for Students» (100 $ Guthaben, keine Kreditkarte),
  Region **Switzerland North** für alle Ressourcen (Ressourcengruppe, Container Apps Environment,
  Log Analytics Workspace, Postgres). Eine Azure Policy des Studenten-Abos erlaubt nur
  `polandcentral`, `francecentral`, `switzerlandnorth`, `belgiumcentral`, `germanywestcentral`.
- **Datenbank:** Azure Database for PostgreSQL Flexible Server, Burstable `Standard_B1ms` (in Switzerland North verfügbar).
  Gratis im Studenten-Abo: bis zu 750 h und 32 GB pro Monat (im Portal bestätigt, Listenpreis 20.81 $/Monat).
- **Jobs:** `POST /internal/tick` (mit Secret), alle 10 min von einem Container Apps Job aufgerufen.
  Kein Scheduler im App-Prozess.
- **Mail:** Brevo Free (300 Mails/Tag, Daten in der EU), nicht Azure Communication Services, um das
  Guthaben zu schonen. Absender `noreply@sanktready.tsuhner.com` mit DKIM und DMARC.
- **Domain:** `sanktready.tsuhner.com` per A-Eintrag (kein CNAME, weil der Brevo-TXT auf demselben Namen liegt).

## Betrachtete Alternativen

| Option | Vorteile | Nachteile |
|---|---|---|
| Render Hobby + Free-Instanz (Frankfurt) + Neon | gratis, schnell eingerichtet | schläft nach 15 min ein, 0.1 CPU (NFR-7 knapp), 5 GB Datenvolumen/Monat |
| Fly.io, Koyeb | Frankfurt verfügbar | kein Gratis-Angebot bzw. Kreditkarte nötig |
| Resend für Mail | gute Entwickler-Erfahrung | Kontodaten in den USA (NFR-5) |
| Azure Communication Services für Mail | alles in Azure | verbraucht Guthaben |

Render + Neon bleibt als Rückfalloption dokumentiert (`docs/plan-cs1.md`, Abschnitt 6).

## Folgen

- Das Abo hängt an einer Person (CS 1); das Team erhält Zugriff per RBAC.
- Budget-Alerts bei 20 $ und 50 $; `minReplicas: 0` ausser bei Demo und Lasttest.
- NFR-5: Die Daten liegen in der Schweiz; nur der Mailversand über Brevo läuft in der EU.
- Kostenregeln, damit Postgres gratis bleibt: nur ein B1ms-Server (die 750 h gelten für alle Server
  zusammen), Speicher fix 32 GiB ohne Autogrowth, kein High Availability, kein geo-redundantes Backup,
  alle Ressourcen in `switzerlandnorth` (Datenverkehr zwischen Regionen kostet extra).
- Der Mail-Versand läuft über ein `EmailSender`-Interface; ein Anbieterwechsel ist ein neuer Adapter.
