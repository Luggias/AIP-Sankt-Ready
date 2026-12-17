# Systemtest NFR-7 (Last) und NFR-8 (Mail-Zeiten)

- **Verantwortlich:** CS 1 (Thierry), mit BWL 2
- **Ablauf:** `docs/runbook.md`, Abschnitt «Lasttest und Mail-Zeiten»
- **Skripte:** `tests/manual/nfr7_load.py` (Locust), `tests/manual/nfr8_mail_latency.py`
- **Für den Report:** Tabelle 5 (Testfälle) und Abschnitt 5
- **Gelaufen:** 17.12.2026 gegen `https://sanktready.ch`, vom Rechner von CS 1 aus. NFR-8 und Lauf 1 von NFR-7
  mit Image `d913b3c` (main nach #107), Lauf 2 mit `9560944` (main nach #108). Zeiten in UTC. Sechs Testkonten `+lt1` bis `+lt6` (Plus-Adressen von CS 1), nach Lauf 2 gelöscht.

## NFR-7: Lasttest

**Anforderung:** 50 Personen gleichzeitig, 95 % der Antworten unter 2 Sekunden.

**Vorgehen:** 50 simulierte Studierende, 5 neue pro Sekunde, 5 Minuten. Login einmal, dann alle 1 bis
5 Sekunden ein Klick: Übersicht, Suche, eigene Slots, eigenes Profil, Startseite; dazu Slot veröffentlichen
und löschen. Keine Mails, kein CV-Upload, keine Buchungen (NFR-3 prüft das Buchen unter Last).
Sechs Konten statt drei: Die Suche erlaubt 300 pro Konto und Stunde (`searches_by_student`), und 50
Personen suchen in 5 Minuten rund 1400-mal.

**Probelauf lokal (29.11.2026):** 20 Personen, 40 Sekunden, gegen den eigenen Rechner: 293 Requests,
p95 120 ms, keine Fehler. Am langsamsten ist der Login (argon2, gewollt). Zeigt nur, dass das Skript
funktioniert; massgebend ist der Lauf auf Azure.

**Probeläufe auf Azure (17.12.2026):** 3 Personen, 30 Sekunden: 33 Requests, p95 550 ms, keine Fehler.
6 Personen gleichzeitig: keine Fehler, aber jeder Login 2.5 bis 3.1 Sekunden (sechs argon2 auf 0.5 vCPU).

| Lauf | Datum | Container | Requests | p50 | p95 | Fehler | CPU / Speicher (max.) | Ergebnis |
|---|---|---|---|---|---|---|---|---|
| 1 | 17.12.2026, 19:56 | 0.5 vCPU / 1 GiB, `minReplicas 1` | 1 719 | 75 ms | 1 100 ms | 51 (2.97 %), alle 503 | Container um 19:56:11 mit Exit-Code 137 beendet (Speicher), siehe unten | **nicht bestanden** |
| 2 | 17.12.2026, 21:04 | 0.5 vCPU / 1 GiB, `minReplicas 1`, mit #108 | 4 833 | 80 ms | 420 ms | 0 | 0.47 vCPU / 254 MiB (Minutenwerte), kein Neustart | **bestanden** |

Lauf 2 ist über alle Requests bestanden. Der Login allein lag bei p95 24 s (das letzte 29.5 s), weil sich alle
50 Personen in den ersten 10 Sekunden einloggen und höchstens zwei Passwörter gleichzeitig geprüft werden
(A20, als Rest akzeptiert). Die 50 Logins sind 1 % der Requests und fallen darum aus dem 95. Perzentil.

**p95 pro Endpunkt (Lauf 1):**

| Endpunkt | Requests | Fehler | p50 | p95 |
|---|---|---|---|---|
| `POST /api/auth/login` | 50 | 32 | 7 800 ms | 10 000 ms |
| `GET /api/overview` | 402 | 3 | 84 ms | 170 ms |
| `GET /api/search` | 463 | 6 | 75 ms | 160 ms |
| `GET /api/slots/mine` | 239 | 2 | 59 ms | 140 ms |
| `GET /api/me` | 231 | 5 | 53 ms | 130 ms |
| `POST /api/slots`, `DELETE /api/slots/[id]` | 119, 118 | 1, 0 | 72 ms, 57 ms | 150 ms, 130 ms |
| `GET /` (Frontend) | 97 | 2 | 48 ms | 140 ms |

**Beobachtungen und Folgen:**
- **Absturz durch gleichzeitige Logins.** Bis 19:56:08 waren alle 50 Personen gestartet, ihre Logins liefen
  gleichzeitig. Um 19:56:11 hat Azure den Container mit Exit-Code 137 beendet (Systemlog:
  `ContainerTerminated … ProcessExited`), keine fehlgeschlagene Probe davor; um 19:56:22 neu gestartet
  (`RestartCount` 1). Alle Requests in diesen Sekunden bekamen 503; 32 Personen stiegen aus, weil ihr Login
  scheiterte, der Rest des Laufs hatte nur noch 18.
- **Ursache: argon2 braucht 64 MiB pro Prüfung.** `app/services/security.py` nimmt die Standardwerte der
  Bibliothek (`memory_cost` 65 536 KiB, `time_cost` 3, `parallelism` 4). Der Login läuft im Threadpool
  (bis 40 Threads), also ohne Grenze für gleichzeitige Prüfungen. Lokal gemessen (Spitze des Prozesses):
  1 Prüfung 82 MiB, 8 gleichzeitig 532 MiB, 16 gleichzeitig 1 044 MiB, 32 gleichzeitig 2 070 MiB. Mit den
  rund 180 MiB der App ist 1 GiB ab etwa 13 gleichzeitigen Logins voll. Die Kennzahlen von Azure (pro
  Minute) zeigen die Spitze nicht: höchstens 185 MiB und 0.12 vCPU.
- **Auch ein Angriff:** Gut ein Dutzend gleichzeitige Login-Versuche mit beliebigen Adressen reichen, denn
  auch unbekannte Adressen prüfen gegen einen Dummy-Hash. Die Login-Limits zählen pro 15 Minuten und
  bremsen das nicht. Gehört ins Threat Model.
- **Ohne die Logins ist die App schnell:** Nach dem Neustart lag jeder Endpunkt bei p95 höchstens 170 ms
  (18 Personen). Die Spitzen bis 26 Sekunden sind Requests, die auf den Neustart warteten.
- **Folge:** Höchstens zwei argon2-Prüfungen gleichzeitig (`security.MAX_PARALLEL_HASHES`), und Login,
  Bestätigung und neues Passwort geben Verbindung und Sperre ab, bevor sie warten (#108, Threat Model A20).

**p95 pro Endpunkt (Lauf 2):**

| Endpunkt | Requests | Fehler | p50 | p95 |
|---|---|---|---|---|
| `POST /api/auth/login` | 50 | 0 | 13 000 ms | 24 000 ms |
| `GET /api/overview` | 1 251 | 0 | 95 ms | 470 ms |
| `GET /api/search` | 1 274 | 0 | 81 ms | 280 ms |
| `GET /api/slots/mine` | 628 | 0 | 64 ms | 380 ms |
| `GET /api/me` | 674 | 0 | 55 ms | 180 ms |
| `POST /api/slots`, `DELETE /api/slots/[id]` | 323, 323 | 0, 0 | 75 ms, 58 ms | 230 ms, 180 ms |
| `GET /` (Frontend) | 310 | 0 | 49 ms | 160 ms |

**Beobachtungen zu Lauf 2:**
- **Kein Absturz:** `RestartCount` 0, im Systemlog kein `ContainerTerminated`. Speicher höchstens 254 MiB statt
  über 1 GiB, CPU in der Minute der Logins 0.47 von 0.5 vCPU.
- **Die Logins stauen sich:** 50 in 10 Sekunden, zwei gleichzeitig durch argon2. Ein Login dauerte im Median
  13 Sekunden, das letzte 29.5 Sekunden. In dieser ersten halben Minute warteten auch die anderen Routen
  (einzelne bis 6 Sekunden), weil die wartenden Logins Threads halten; danach war jede Route bei p95 höchstens
  470 ms. Als Rest akzeptiert (A20, Entscheid CS 2): Eine Wartezeit mit 503 hätte hier bei 3 Sekunden etwa die
  Hälfte, bei 10 Sekunden etwa 10 der 50 Logins abgewiesen.
- Die Schlusszeile von Locust zählt 4 839 Requests (p95 420 ms, 0 % Fehler); die Tabellen stammen aus der CSV.

## NFR-8: Mail-Zeiten

**Anforderung:** Mails kommen innerhalb von 2 Minuten an.

**Vorgehen:** Mails über die API auslösen; die Zeiten aus dem Log von Brevo: angenommen (`requests`) und vom
Mailserver der HSG angenommen (`delivered`). Massgebend ist `delivered`. Nicht gemessen: Mails aus dem
Tick-Job (FR-12, FR-29), die bewusst bis zu 10 Minuten später kommen.

| Lauf | Datum | Mail | Runden | angenommen (max.) | zugestellt (max.) | Ergebnis |
|---|---|---|---|---|---|---|
| 1 | 17.12.2026, 19:31–19:36 | Passwort zurücksetzen (FR-24) | 3 | 0.5 s | 2.1 s | bestanden |
| 2 | 17.12.2026, 19:49–19:55 | Buchung, an beide (FR-8) | 3, davon 2 gültig | 0.5 s | 1.9 s | bestanden |
| 2 | 17.12.2026, 19:49–19:55 | Storno (FR-10) | 3 | 0.5 s | 1.1 s | bestanden |

**Beobachtungen und Folgen:**
- **Brevo begrenzt sein Ereignis-Log** auf 2 Abfragen pro Sekunde und 5 pro längerem Fenster (Header
  `x-sib-ratelimit-*`). Das Skript fragte alle 5 Sekunden und brach nach der ersten Mail mit 429 ab. Jetzt
  fragt es alle 15 Sekunden und wartet bei 429. Die Zeiten stammen aus den Zeitstempeln von Brevo, das
  Warten ändert sie nicht.
- **Der Abbruch hat eine echte Buchung zurückgelassen** (`+lt2` auf einen Slot von `+lt1` am 16.1.2027);
  das Löschen des Slots hat die App zu Recht verweigert. Vor Lauf 2 storniert (ohne Punkt) und gelöscht.
  Jetzt storniert das Skript selbst, wenn es zwischen Buchen und Stornieren abbricht.
- **Fester Termin:** Das Skript nahm immer 09:00 UTC in 30 Tagen; die Testkonten haben eigene Slots, also
  409. Jetzt nimmt es die erste freie Zeit.
- **Runde 1 der Buchung ungültig:** Die Storno-Mails vom Aufräumen (von Hand, ausserhalb des Skripts) drei
  Sekunden vorher standen beim Schnappschuss noch nicht im Log von Brevo und wurden als Buchungsmails
  gezählt (negative Zeiten). Im Skript selbst misst jede Runde erst, wenn die Mails der vorigen
  zugestellt sind; die übrigen Runden sind nicht betroffen.
