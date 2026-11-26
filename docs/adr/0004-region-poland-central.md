# ADR-0004: Region Poland Central statt Switzerland North

- **Status:** beschlossen, ersetzt die Regionswahl in ADR-0002
- **Datum:** 2026-11-22
- **Verantwortlich:** CS 1 (Thierry)
- **Betrifft:** NFR-5, NFR-7, Paket C

## Kontext

Geplant war: alles in **Switzerland North**, die stärkste Aussage für NFR-5. Beim Einrichten am
22.11.2026 hat Azure den PostgreSQL Flexible Server dort für unser Abo (Azure for Students) abgelehnt:

| Versuch | Ergebnis |
|---|---|
| B1ms, Switzerland North, CLI, ohne Zone | `SkuNotAvailable` |
| B1ms, Switzerland North, CLI, Zone 1 | `SkuNotAvailable` |
| B1ms, Switzerland North, CLI, ohne Zusatzoptionen | `SkuNotAvailable` |
| B2s, Switzerland North, CLI | `SkuNotAvailable` |
| B1ms, Switzerland North, **Portal** (durch CS 1) | `SkuNotAvailable` |
| B1ms, Germany West Central | «The location is restricted from performing this operation» |
| B1ms, France Central | gescheitert |
| B1ms, **Poland Central** | **erfolgreich** (Testserver danach gelöscht) |

Die Capability-API meldete B1ms in Switzerland North als verfügbar, in allen drei Zonen. Die Ablehnung
kommt also vom Angebot oder von der Kapazität für Studenten-Abos, nicht von unserer Konfiguration.
Die Policy des Abos erlaubt nur `polandcentral`, `francecentral`, `switzerlandnorth`,
`belgiumcentral` und `germanywestcentral`.

## Entscheid

**App, Tick-Job, Datenbank und Logs liegen alle in Poland Central** (`polandcentral`, EU).
Die Ressourcengruppe `rg-sanktready` und die Deploy-Identity bleiben bestehen; wo die Metadaten einer
Gruppe liegen, schränkt ihre Ressourcen nicht ein.

## Betrachtete Alternativen

| Option | Vorteile | Nachteile |
|---|---|---|
| **Alles in Poland Central** | eine Region: keine Latenz und keine Kosten zwischen Regionen; Gratis-Kontingent B1ms gilt | Daten in der EU statt in der Schweiz |
| App Schweiz, Datenbank Polen | App «in der Schweiz» | Daten trotzdem in der EU; rund 25–30 ms pro Abfrage zusätzlich; Kosten für Datenverkehr |
| Neon Free (AWS Frankfurt) | gratis, Rückfalloption aus dem Plan | weiterer Anbieter und weiteres Konto; Daten ebenfalls in der EU |
| Später erneut in der Schweiz versuchen | Schweiz bleibt möglich | ungewiss, ob und wann; Risiko für die Präsentation am 15.12. |

## Folgen

- **NFR-5 bleibt erfüllt:** Die Anforderung verlangt Server «in der Schweiz oder der EU». Die Aussage im
  Runbook lautet jetzt: Alle personenbezogenen Daten liegen in Polen (EU), der Mailversand läuft über Brevo (EU).
- Für den Report ist das eine gute Episode: Der Plan ist an einer Plattformgrenze gescheitert, die erst
  beim Einrichten sichtbar wurde, und wurde mit einer dokumentierten Abwägung angepasst.
- Die Umgebung ist im Modus `WorkloadProfiles` (nur Consumption-Profil) angelegt. Den neuen
  Standardtyp «express» kann man nicht nutzen: Er kennt keine Jobs und hat keine statische IP für die Domain.
- Ein späterer Umzug in die Schweiz ist ein neues Deployment desselben Images plus `pg_dump`/`pg_restore`.
