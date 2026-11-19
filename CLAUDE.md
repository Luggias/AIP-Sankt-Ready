# Sankt Ready – CLAUDE.md

Sankt Ready: Plattform für HSG-Studierende (nur @student.unisg.ch), um gegenseitig
Mock-Interviews (Consulting, Law, IB, PE) zu buchen, sich zu bewerten und
Unzuverlässige per Blacklist zu sperren. Gruppenprojekt "AI for Programming" (HSG, HS 2026).
Präsentation 15.12.2026, Abgabe von Code und Einzelreports 30.12.2026.

Anforderungen (FR/NFR): Tabellen 1 und 2 in docs/angabe/report.pdf
(Originalquelle docs/SRD.tex ist noch nicht im Repo)
Aufteilung und Modul-Schnittstellen: docs/angabe/aufteilung.pdf

## Meine Rolle: BWL 3 (Aurel), Modul `domain/ratings_blacklist.py`
- Owner von FR-14, 15, 26, 28, 30 und meinem Teil von FR-29 (Sperrstatus)
- Review: CS 2 (Code, baut das Modul ein), BWL 2 (fachlich)
- Außerdem: Klassendiagramm (Ausschnitt), NFR-2 und NFR-4, Backup-Video der Demo
- Funktionen: `validate_rating`, `scores`, `point_from_rating`, `status` (Signaturen
  und Docstrings stehen in aufteilung.pdf, Abschnitt 5.4; nicht eigenmächtig ändern)
- Testfälle R-1 bis R-4 (Abschnitt 5.4) sind die Mindestabdeckung.

## Arbeitsregeln
- **Module:** nur `domain/types.py` und die Standardbibliothek importieren. Keine Datenbank,
  kein Web-Framework, keine Abhängigkeit zu anderen Modulen. `types.py` gehört CS 1.
- **Tests zuerst:** Erst pytest-Tests aus den FRs schreiben, dann die Funktion bauen.
  Erwartete Werte kommen aus den FRs, nicht aus dem, was der Code zurückgibt.
- **Git:** ein Branch pro Modul/Feature, Pull Request mit Review. Nie direkt auf `main`
  pushen, Merges machen nur CS 1 und CS 2. Vor jedem Commit alle Tests laufen lassen.
- **Commit-Messages** beginnen mit der FR-Nummer, z.B. `FR-28: suspension after 4 points`.
- **KI-Log:** Prompt, Antwort, Korrekturen, Diffs und Fehlermeldungen kommen in
  `docs/ai-log/aurel.md`. Daraus entsteht der Report, also laufend mitschreiben.
- **Umgebung:** Devcontainer bzw. GitHub Codespaces.

## Arbeitsweise mit dem Agent
- Vor Änderungen den Plan zeigen und nennen, welche Dateien angefasst werden.
- Kleine Schritte, einer pro FR. Auch mit fehlerhaften Eingaben testen.
- Keine neuen Pakete ohne Rückfrage. Keine echten Studierendendaten, Passwörter oder Keys
  ins Repo (NFR-5).

## Offen (Session 1)
- Sperre "4 Monate": Kalendermonate oder 120 Tage? R-1 unterscheidet das nicht
  (10.11.2026 + 4 Monate = + 120 Tage = 10.3.2027). python-dateutil verstößt gegen die
  Modulregel (nur Standardbibliothek); Kalendermonate also selbst mit `calendar` rechnen.
- FR-12 (48h/24h) widersprüchlich, FR-35 fehlt, FR-5 nennt einen "reliability score", den es nicht mehr gibt.
