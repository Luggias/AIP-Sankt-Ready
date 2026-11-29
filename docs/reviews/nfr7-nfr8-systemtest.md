# Systemtest NFR-7 (Last) und NFR-8 (Mail-Zeiten)

- **Verantwortlich:** CS 1 (Thierry), mit BWL 2
- **Ablauf:** `docs/runbook.md`, Abschnitt «Lasttest und Mail-Zeiten»
- **Skripte:** `tests/manual/nfr7_load.py` (Locust), `tests/manual/nfr8_mail_latency.py`
- **Für den Report:** Tabelle 5 (Testfälle) und Abschnitt 5

## NFR-7: Lasttest

**Anforderung:** 50 Personen gleichzeitig, 95 % der Antworten unter 2 Sekunden.

**Vorgehen:** 50 simulierte Studierende, 5 neue pro Sekunde, 5 Minuten. Login einmal, dann alle 1 bis
5 Sekunden ein Klick: Übersicht, Suche, eigene Slots, eigenes Profil, Startseite; dazu Slot veröffentlichen
und löschen. Keine Mails, kein CV-Upload, keine Buchungen (NFR-3 prüft das Buchen unter Last).

**Probelauf lokal (29.11.2026):** 20 Personen, 40 Sekunden, gegen den eigenen Rechner: 293 Requests,
p95 120 ms, keine Fehler. Am langsamsten ist der Login (argon2, gewollt). Zeigt nur, dass das Skript
funktioniert; massgebend ist der Lauf auf Azure.

| Lauf | Datum | Container | Requests | p50 | p95 | Fehler | CPU / Speicher (max.) | Ergebnis |
|---|---|---|---|---|---|---|---|---|
| 1 | | 0.25 vCPU / 0.5 GiB, `minReplicas 1` | | | | | | |
| 2 (falls nötig) | | 0.5 vCPU / 1 GiB | | | | | | |

**p95 pro Endpunkt (Lauf 1):**

| Endpunkt | Requests | p50 | p95 |
|---|---|---|---|
| `POST /api/auth/login` | | | |
| `GET /api/overview` | | | |
| `GET /api/search` | | | |
| `GET /api/slots/mine` | | | |
| `GET /api/me` | | | |
| `POST /api/slots`, `DELETE /api/slots/[id]` | | | |
| `GET /` (Frontend) | | | |

**Beobachtungen und Folgen:**

## NFR-8: Mail-Zeiten

**Anforderung:** Mails kommen innerhalb von 2 Minuten an.

**Vorgehen:** Mails über die API auslösen; die Zeiten aus dem Log von Brevo: angenommen (`requests`) und vom
Mailserver der HSG angenommen (`delivered`). Massgebend ist `delivered`. Nicht gemessen: Mails aus dem
Tick-Job (FR-12, FR-29), die bewusst bis zu 10 Minuten später kommen.

| Lauf | Datum | Mail | Runden | angenommen (max.) | zugestellt (max.) | Ergebnis |
|---|---|---|---|---|---|---|
| 1 | | Passwort zurücksetzen (FR-24) | 3 | | | |
| 2 | | Buchung, an beide (FR-8) | 3 | | | |
| 2 | | Storno (FR-10) | 3 | | | |

**Beobachtungen und Folgen:**
