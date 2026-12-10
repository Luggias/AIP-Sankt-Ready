# Session 2: Entscheide der Gruppe

- **Datum:** 2026-11-24
- **Protokoll:** CS 1 (Thierry)
- **Grundlage:** Abschnitt «Heute zu entscheiden» der Session-Übersicht

## 1. `domain/types.py` und `matching.Criteria` (ganze Gruppe)

**Beschlossen:** Alle Änderungen sind übernommen.
- `programme` statt `major`
- `target_firms`
- `Criteria` mit mehreren `languages` und `programmes`: Eine Person passt, wenn mindestens ein Wert übereinstimmt.
- optionaler Filter `firm`

`find_partners` bekommt zusätzlich `scores` (FR-15).

**Folgen:**
- PR #8 kann auf `main`.
- BWL 1 passt PR #1 an (Liste im Kommentar auf PR #1) und baut auf `main` auf, sobald #8 gemergt ist.
- Bis BWL 3 Bewertungen liefert, übergibt die App leere `scores`.
- FR-5 spricht noch vom «reliability score». BWL 1 passt den Wortlaut im Report an die drei Scores aus FR-15 an.

## 2. CV-Upload mit Claude, PR #7 (ganze Gruppe)

**Beschlossen:**
- Die Abhängigkeit `anthropic` ist in Ordnung.
- Claude läuft über **Amazon Bedrock** in einer EU-Region. Damit verlassen die Daten die EU nicht (NFR-5).
- Das Budget beträgt **100 $**.

**Folgen:**
- CS 2 (Lukas) richtet Bedrock ein und stellt #7 von der Anthropic API auf Bedrock um.
- Das Limit von 100 $ wird beim Anbieter gesetzt (Budget-Alarm in AWS). Die Grenzen im Code bleiben: 25 000 Tokens pro CV, 200 Uploads pro Tag.
- Die Zugangsdaten setzt CS 1 als Secret in Azure.
- #7 wird nach dem Test mit echtem Zugang und der Lösung des Konflikts mit `main` gemergt.

## 3. Regeln für Slots und FR-12 (BWL 2)

**Beschlossen:** Die Werte aus Paket D bleiben:
- Start in der Zukunft, höchstens 90 Tage voraus, auf die Viertelstunde
- höchstens 30 offene Slots pro Person
- keine Überschneidungen

Zur Dauer siehe Punkt 4.

**FR-12:** Wird eine Session weniger als 24 Stunden vor Beginn gebucht, gilt die Frist nicht, und es gibt kein automatisches Storno. Für alle anderen Buchungen gilt FR-12 wie geschrieben: Erinnerung 48 Stunden vorher, Storno 24 Stunden vorher, wenn nicht beide zugestimmt haben.

**Ergänzt nach der Review von PR #8 (CS 1, 25.11.2026):** Storniert wird nur, wenn die Erinnerung vorher verschickt wurde. Im normalen Betrieb ändert das nichts, denn die Erinnerung geht 48 Stunden vor Beginn raus. Es greift nur, wenn der Tick-Job vor der Frist nicht lief (Ausfall, oder Buchungen von vor dem Deploy). Dann wusste niemand von der Frist, und die Session bleibt bestehen, wie eine kurzfristige Buchung.

**Wortlaut von FR-12 für den Report:**

> FR-12: 48 hours before a session, both students receive a reminder if they have not both agreed to the setup. If they still have not both agreed 24 hours before the start, the booking is cancelled automatically, without points for anyone, provided the reminder was sent. Sessions booked less than 24 hours before the start have no such deadline.

**Folgen:**
- BWL 2 berücksichtigt das in `setup_status`. Die Bedingung mit der Erinnerung steht im Tick-Job (`app/services/jobs.py`), nicht in `setup_status`; BWL 2 muss dafür nichts ändern.
- CS 1 baut die Frist in den Tick-Job ein.
- Der Wortlaut von FR-12 im Report wird durch den Text oben ersetzt.

## 4. Format pro Slot (ganze Gruppe)

**Beschlossen:** Das Format gehört zum Slot, nicht zur Person. Ein Slot hat genau ein Format. Je Format gilt eine Dauer:

| Format | Dauer |
|---|---|
| Case Study | 90 oder 120 min (120 seit 10.12.2026, CS 1) |
| Technical | 60, 90 oder 120 min (120 seit 10.12.2026, CS 1) |
| Personal Fit | 30, 45, 60 oder 90 min |

Das Profil verliert das Feld `formats` ganz. Es bleibt auch nicht als Vorliebe zum Vorbelegen (Rückfrage an CS 1, 24.11.2026).

**Folgen:**
- `domain/types.py`: `Slot` bekommt `format`, `Profile.formats` fällt weg.
- Onboarding und Profilanzeige (`PersonOut`) fragen bzw. zeigen kein Format mehr.
- Die Suche filtert nach dem Format der Slots, nicht mehr nach dem Profil. Das Format bleibt ein Pflichtfilter der Suche, wie bisher (Rückfrage an CS 1, 24.11.2026).
- Betrifft FR-3, FR-4 und FR-5, die Datenbank (Migration), das Formular «Publish a slot» und die Tests von BWL 1.
- CS 1 hat es in PR #8 gebaut (24.11.2026), zusammen mit der Frist von FR-12.

## 5. Tier-Einteilung der Firmen (BWL 1)

**Noch offen:** BWL 1 prüft die Liste in `domain/firms.py`. Danach passt CS 2 den Wortlaut von FR-3b an.

## 6. Sperrdauer (FR-28, BWL 3)

**Beschlossen:** 120 Tage. Der Wortlaut «one semester (four months)» wird auf 120 Tage geändert.

## 7. Bachelor-Abkürzungen

**Bestätigt:** BWL, VWL, BIA, BLaw, BLE und BCS stimmen so, wie Studierende sie nennen.

## Nebenbei geklärt: Name im Profil (PR #1, Punkt 4)

BWL 1 schreibt, `Profile` in `domain/types.py` habe kein Feld für den Namen, obwohl FR-3 einen verlangt. Die App hat den Namen aber:
- **Gespeichert:** in `profiles.name` (`app/models/profile.py`).
- **Pflichtfeld im Onboarding:** Vor- und Nachname, geprüft in `app/schemas.py`.
- **Angezeigt:** bei jedem Slot und jeder Buchung (`PersonOut`).

Das Fach-Modell braucht den Namen nicht, weil niemand nach Namen filtert oder sortiert. Darum fehlt er dort mit Absicht: Die BWL-Module bekommen nur die Daten, die sie brauchen. FR-3 ist erfüllt, und BWL 1 muss nichts ändern.
