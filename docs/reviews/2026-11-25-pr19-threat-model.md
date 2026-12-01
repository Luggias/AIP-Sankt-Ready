# Review PR #19: Threat Model und Angriffe (Paket S)

- **PR:** [Luggias/AIP-Sankt-Ready#19](https://github.com/Luggias/AIP-Sankt-Ready/pull/19), Branch `cs2/threat-model`, Basis `main`
- **Autor:** Lukas (CS 2)
- **Datum:** 25.11.2026 (geöffnet) bis 29.11.2026 (Freigabe)
- **Reviewer:** Thierry (CS 1) mit Claude Code (Abgleich der Doku mit dem Code, Tests auf dem Stand mit `main`,
  gitleaks über alle 142 Commits aller Branches ohne Fund), von Thierry ausgewählt und entschieden. Lukas vor dem PR
  mit eigenem `/code-review` (ohne Befund).
- **Ablauf:**
  1. Review von CS 1 (28.11.): 2 Punkte vor dem Merge, 3 kleine.
  2. Umsetzung `12b51fd`, `94e8cca`.
  3. Zweite Review von CS 1 (29.11.): freigegeben, mit zwei Kleinigkeiten.

## Erste Review von CS 1 (28.11.2026)

Alle fünf Punkte umgesetzt in `12b51fd` und `94e8cca` (davor `main` gemergt).

Die Tests prüfen, was sie sollen (Gegenprobe: Nimmt `client_ip` den linken, gefälschten Eintrag, schlägt A3 fehl).

| # | Schwere | Befund | Lösung |
|---|---|---|---|
| T1 | vor dem Merge | Die Grenze von 21.45 $ pro Tag hält nicht: Die Zähler leben im Speicher, nach einem Neustart (`minReplicas 0`) beginnen sie bei null; Budget-Alarm und Guthaben stoppen nichts. | Kontingent von Bedrock abgefragt (10 Anfragen und 6 Mio. Tokens pro Minute, bis rund 1 544 $ pro Tag über die App). Was am Ende begrenzt, ist das Spend Limit des AWS-Kontos (20 $ pro Monat, greift mit Verzögerung); Notfall im Runbook. |
| T2 | vor dem Merge | Die Begründung für A4b nimmt an, dass sich die Person selbst angreift; eine indirekte Injection über eine CV-Vorlage fehlt. | A4b nennt die indirekte Injection und was sie begrenzt (nur erlaubte Werte, nur eigenes Profil, jeder Wert sichtbar; das Modell hat keine Werkzeuge). |
| T3 | klein | Der Server prüft Sprachen nur auf das Format (`xx` geht durch). | Im Code behoben: 63 Codes in `domain/languages.py` für `ProfileIn`, Suche und `clean()`, Test hält Server und Formular gleich, A4 prüft `["xx", "zz"]`. |
| T4 | klein | In Abschnitt 3 fehlen Zeilen (Passwort raten, Mails an fremde Postfächer, Brevo-Budget, Meeting-Link, CV-Upload für alle sperren). | Zeilen ergänzt; dabei gefunden und als Rest aufgenommen: Konten lassen sich vorübergehend aussperren. |
| T5 | klein | Der Docstring von A1 beschreibt einen anderen Angriff als der Test. | Korrigiert. |

## Zweite Review von CS 1 (29.11.2026, auf `94e8cca`)

| # | Schwere | Befund | Lösung |
|---|---|---|---|
| T6 | klein | Die Zeile «SSRF beim Kalender-Abruf» ist nach `7536188` in #14 veraltet; der Kalender-Link fehlt als sensibles Asset. | In PR #27 nachgetragen. |
| T7 | klein | «Nur Doku und Tests, kein Produktivcode» in der PR-Beschreibung stimmt nicht mehr. | Beschreibung am 1.12.2026 auf GitHub korrigiert (beim Schreiben dieser Protokolle aufgefallen). |

## Ergebnis

Freigegeben von Thierry (CS 1) am 29.11.2026 (378 Tests grün auf dem Stand mit `main`), gemergt am selben Tag.
