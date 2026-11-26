# KI-Log: Aurel (BWL 3)

Ein Eintrag pro Arbeitsschritt mit dem Agent. Kurz halten, aber nichts beschönigen: Gerade Fehler und
Korrekturen sind für die Abschnitte 2–8 des Einzelreports wertvoll.

Modul `domain/ratings_blacklist.py` (FR-14, FR-15, FR-26, FR-28, FR-30, Teil FR-29), PR #12.
Werkzeug in allen Einträgen: Claude Code (VS-Code-Erweiterung, Agent-Modus), Modell Claude Opus 5.5.
Die sachlichen Teile (Prompt, Ergebnis, Diffs, Fehler) hat Claude mitgeschrieben; Bewertungen und
«Gelernt» ergänze ich selbst.

---

## 2026-11-19: CLAUDE.md und Setup

**Werkzeug:** Claude Code (Opus 5.5)
**Prompt (gekürzt):**
> Lies report.pdf und aufteilung.pdf und erstelle eine CLAUDE.md für dieses Projekt. Ich bin BWL 3 und
> baue das Modul ratings_blacklist. Nimm die Arbeitsregeln aus Abschnitt 3 der Aufteilung auf, halte
> sie kurz und zeig sie mir, bevor du speicherst.

**Was zurückkam:** Entwurf einer CLAUDE.md mit Rolle, Arbeitsregeln und offenen Punkten. Danach das Setup:
Branch `feature/ratings-blacklist`, `.venv` mit pytest (Python 3.14), `domain/types.py` als vorläufige
Kopie aus Abschnitt 5.1, das Modul als Stub mit den Signaturen aus Abschnitt 5.4.
Getroffene Annahmen, in der Gruppe zu bestätigen:
- Genau 7 Tage nach Ende gilt noch als «within 7 days».
- `rated_id` muss die andere teilnehmende Person sein.
- `status` ignoriert Punkte nach `now`; genau am Enddatum ist die Sperre vorbei.
- 4 Monate = Kalendermonate.

**Was ich geprüft oder korrigiert habe:**
- Nachgefragt, warum `docs/SRD.tex` genannt wird. Die Datei gibt es im Repo nicht; der Name stand nur als
  Quellenangabe in report.pdf. Danach verweist die CLAUDE.md auf die Tabellen in report.pdf.
- Bewertung: passt so

**Fehler / Debugging:**
- PDFs liessen sich zuerst nicht lesen (kein poppler, kein pypdf). Lösung: Text über PDFKit von macOS
  (`osascript`) extrahiert.
- Die KI schrieb zuerst, R-1 spreche für Kalendermonate. Beim Nachrechnen: 10.11.2026 + 4 Monate und
  + 120 Tage ergeben beide den 10.3.2027, R-1 entscheidet also nichts. Ausserdem verstösst
  python-dateutil gegen die Modulregel «nur Standardbibliothek». Von der KI selbst bemerkt und korrigiert.

**Gelernt:** _(selbst ergänzen)_

---

## 2026-11-19: Tests zuerst (FR-14, FR-15, FR-26, FR-28, FR-30)

**Werkzeug:** Claude Code (Opus 5.5)
**Prompt (gekürzt):**
> Du kannst es so umsetzen wie du gesagt hast

**Was zurückkam:** `tests/test_ratings_blacklist.py` mit 41 Tests: R-1 bis R-4 aus der Aufteilung und
Grenzfälle je FR (genau 7 Tage, Dritte, Selbstbewertung, Scores 0/6/-1, No-Show mit Score, Reihenfolge
der Eingabe, Sperrende genau am Stichtag, Punkte während der Sperre, zweite Sperre, Monatsende).
`41 failed` mit `NotImplementedError`, wie erwartet.

**Was ich geprüft oder korrigiert habe:**
- **Korrektur:** Die KI hatte angenommen, dass Punkte während einer Sperre mitzählen (Anzeige 6 Punkte).
  Meine Entscheidung: Ausschlaggebend ist der Moment, in dem 3 Punkte überschritten werden; ab dort
  gilt die Sperre, danach geht es bei 0 weiter. Punkte während der Sperre werden ignoriert. Der Test
  erwartet seitdem `Status(4, 10.3.2027)`.
- Die KI hat R-1 bis R-4 Zeile für Zeile mit der Tabelle in Abschnitt 5.4 verglichen: Alle stimmen. R-4
  («eine Fehlermeldung») ist als *genau eine* umgesetzt.
- Bewertung: _(selbst ergänzen)_

**Fehler / Debugging:** –

**Gelernt:** _(selbst ergänzen)_

---

## 2026-11-19: point_from_rating (FR-26)

**Werkzeug:** Claude Code (Opus 5.5)
**Prompt (gekürzt):**
> schau selbst nochmal nach ob es passt mit der pdf, wenn es passt, dann starte mit schritt 2

**Was zurückkam:**
```diff
-    raise NotImplementedError
+    if not rating.no_show:
+        return None
+    return Point(student_id=rating.rated_id, reason=Reason.NO_SHOW,
+                 booking_id=rating.booking_id, at=rating.submitted)
```
3 Tests grün (gesamt 38 failed, 3 passed). `at=rating.submitted` war eine Annahme; seit der Review
von PR #12 zählt der Punkt ab dem Beginn des Slots (siehe Eintrag vom 26.11.).

**Was ich geprüft oder korrigiert habe:** _(selbst ergänzen)_

**Fehler / Debugging:** –

**Gelernt:** _(selbst ergänzen)_

---

## 2026-11-19: validate_rating (FR-13, FR-14, FR-26)

**Werkzeug:** Claude Code (Opus 5.5)
**Prompt (gekürzt):**
> ja, weitermachen

**Was zurückkam:** Zuerst ein zusätzlicher Test: In Python ist `True == 1`, ohne eigene Prüfung ginge
`punctuality=True` als Score 1 durch (True, 3.5 und "4" sind ungültig). Dann die Funktion; jede Prüfung
erzeugt höchstens eine Fehlermeldung, damit R-4 genau stimmt:
1. Gehört die Bewertung zu dieser Buchung?
2. Bewertende Person beteiligt, und bewertet sie die *andere*?
3. Zeitfenster bis 7 Tage nach Ende.
4. Schon eine Bewertung derselben Person für diese Buchung?
5. No-Show ohne Scores, sonst alle vier als ganze Zahl 1–5.

27 passed, 17 failed (scores und status fehlten noch).

**Was ich geprüft oder korrigiert habe:** _(selbst ergänzen)_

**Fehler / Debugging:** –

**Gelernt:** _(selbst ergänzen)_

---

## 2026-11-19: scores (FR-15)

**Werkzeug:** Claude Code (Opus 5.5)
**Prompt (gekürzt):**
> weiter mit schritt 4

**Was zurückkam:** No-Shows herausfiltern; bei weniger als 3 Bewertungen `None`, sonst je ein
Durchschnitt für Pünktlichkeit, Engagement und Vorbereitung. Performance bleibt privat (FR-16).
32 passed, 12 failed (status fehlte noch).

**Was ich geprüft oder korrigiert habe:** _(selbst ergänzen)_

**Fehler / Debugging:** Annahme der KI: Es kommen nur validierte Bewertungen an. Eine Bewertung ohne
No-Show mit fehlendem Score hätte zum Absturz geführt; behoben am 24.11. (B1).

**Gelernt:** _(selbst ergänzen)_

---

## 2026-11-19: status (FR-28, FR-30)

**Werkzeug:** Claude Code (Opus 5.5)
**Prompt (gekürzt):**
> weiter mit schritt 5

**Was zurückkam:** Punkte bis `now` nach Zeit sortiert addieren. Ein Punkt in einer laufenden Sperre
wird ignoriert (mein Entscheid). Ein Punkt nach dem Ende einer Sperre setzt vorher auf 0 zurück
(FR-30). Bei mehr als 3 Punkten gilt die Sperre ab diesem Moment. Zunächst 4 Kalendermonate über eine
eigene Funktion `_add_months` (nur Standardbibliothek); seit Session 2 sind es 120 Tage.
44 passed, Coverage 100 % (Zeilen und Zweige).

**Was ich geprüft oder korrigiert habe:** _(selbst ergänzen)_

**Fehler / Debugging:** –

**Gelernt:** 100 % Coverage heisst nur, dass jede Zeile und jeder Zweig einmal lief. Ob die Regeln
fachlich stimmen, zeigen nur die erwarteten Werte aus den FRs. _(selbst ergänzen)_

---

## 2026-11-22: Git, KI-Log und erster Push

**Werkzeug:** Claude Code (Opus 5.5)
**Prompt (gekürzt):**
> kannst du in diesem branch meine änderungen comitten und pushen? wichtig ist, dass nichts in den
> main kommt

**Was zurückkam:** Auf meinen Wunsch hielt Git das KI-Log vorerst lokal (`.gitignore`). Weil es noch in
älteren Commits steckte, hat die KI es vor dem ersten Push aus der lokalen History entfernt
(`git filter-branch`, mit Backup-Branch und Kopie des Logs) und nur `feature/ratings-blacklist`
gepusht; `main` blieb unberührt.

**Was ich geprüft oder korrigiert habe:** _(selbst ergänzen)_

**Fehler / Debugging:** –

**Gelernt:** _(selbst ergänzen)_

---

## 2026-11-24: Sonderfälle geprüft und behoben (FR-14, FR-15, FR-26, FR-28)

**Werkzeug:** Claude Code (Opus 5.5)
**Prompt (gekürzt):**
> Teste mein gesamtes Modul nochmal auf seine Funktion und auch für Sonderfälle. Überlege dir zuerst, in
> welchen Sonderfällen das Modul vielleicht fehlschlagen könnte und prüfe diese Fälle dann.

**Was zurückkam:** 16 mögliche Schwachstellen gesammelt und mit einem Prüfskript ausserhalb des Repos
ausprobiert. Gefunden:
- **D1:** Derselbe Punkt doppelt gespeichert (Doppelklick) → 5 statt 3 Punkte, Sperre zu Unrecht.
- **D2:** Punkte zweier Studierender in einer Liste werden zusammengezählt.
- **B1:** `scores` stürzt bei einer Bewertung mit fehlendem Score ab.
- **A3:** Kaputte Buchung (Besitzer = buchende Person) erlaubt eine Selbstbewertung.
- **A6:** No-Show mit Freitext war erlaubt.
- Dazu Absprachen für den Einbau: `existing` nur gespeicherte Bewertungen, erst validieren, dann Punkt.

Danach tests first: 6 neue Tests (5 rot), dann je ein Fix pro FR. 50 passed, Coverage 100 %.

**Was ich geprüft oder korrigiert habe:**
- Mir D1 und D2 genauer erklären lassen (wie doppelte Punkte und gemischte Listen entstehen können).
- Entschieden: D1, D2, B1 und A3 beheben; A6: ein No-Show enthält keinen Freitext.
- Bewertung: _(selbst ergänzen)_

**Fehler / Debugging:** Folgefehler des D1-Fixes, von der KI selbst gefunden: Ein `set` hat keine feste
Reihenfolge; bei zwei Punkten zur gleichen Sekunde hätte die angezeigte Punktzahl zwischen 4 und 5
schwanken können. Lösung: Sortierung nach (Zeit, Buchung, Grund); mit 5 Hash-Seeds geprüft.

**Gelernt:** _(selbst ergänzen)_

---

## 2026-11-24: Pull Request #12

**Werkzeug:** Claude Code (Opus 5.5), GitHub CLI
**Prompt (gekürzt):**
> Erstelle einen Pull Request auf GitHub – achte darauf, dass alles gut beschrieben ist … orientiere
> dich an den anderen Pull Requests

**Was zurückkam:** Draft-PR #12 nach dem Format der BWL-PRs (#1, #11), mit Entscheidungen, Annahmen zum
Bestätigen, Sonderfällen, Hinweisen für CS 2 und der Antwort auf die Frage von BWL 1 zu `scores()`.
Reviewer: thierrysuhner, Luggias.

**Was ich geprüft oder korrigiert habe:** _(selbst ergänzen)_

**Fehler / Debugging:** Ohne `gh` konnte die KI den privaten Repo-Stand nicht lesen und den PR nicht
anlegen; erster Versuch über einen vorausgefüllten Link im Browser, nach Installation von `gh` direkt.

**Gelernt:** _(selbst ergänzen)_

---

## 2026-11-26: Review von PR #12 eingebaut (FR-13, FR-26, FR-28)

**Werkzeug:** Claude Code (Opus 5.5), uv, ruff
**Prompt (gekürzt):**
> Ich habe 2 Kommentare von den Reviewern zum Pullrequest bekommen … Baue die Änderungen so ein wie sie
> drin stehen und erkläre es mir davor kurz. Danach stell den PR von Draft auf Ready for Review.

**Was zurückkam:**
- `main` in den Branch gemergt; `domain/types.py`, `domain/__init__.py` und `.gitignore` von `main`
  übernommen (`Slot.format`, `Booking.booked_at`, alle Zeiten aware UTC).
- Sperre 120 Tage statt 4 Monate (Session 2, Punkt 6); `_add_months` und `calendar` entfernt.
- Bewerten ab dem Beginn der Session statt nach dem Ende (Entscheid CS 1).
- `point_from_rating(rating, booking)`: Der No-Show-Punkt zählt ab dem Beginn des Slots, nicht ab der
  Bewertung (Entscheid CS 1).
- Tests nach `tests/domain/` verschoben und auf `domain.testing.utc` umgestellt; die Zeitzonen-Hinweise
  im Modul entfernt (projektweit geregelt).
- Persönliche CLAUDE.md aus dem Repo genommen (lokal als `CLAUDE.local.md` in `.git/info/exclude`);
  dieses Log nach Vorlage committet.
- Ergebnis: `uv run pytest --cov`: 317 passed, 7 skipped, gesamt 94 %; ruff check und format grün.

**Was ich geprüft oder korrigiert habe:**
- Offen für die Gruppe (Kommentar CS 2): Ein No-Show lässt sich ohne Beleg vergeben; zwei gegenseitige
  No-Shows ergeben 4 Punkte und damit eine Sperre. Noch nicht entschieden, darum nicht eingebaut.
- Bewertung: _(selbst ergänzen)_

**Fehler / Debugging:**
- Der Test zum Monatsende (31.10. → 28.2.) taugte nicht mehr: Mit 120 Tagen ergibt sich zufällig
  dasselbe Datum. Ersetzt durch einen Test, der 120 Tage von 4 Monaten unterscheidet
  (1.12.2026 → 31.3.2027 statt 1.4.2027).
- `uv` fehlte lokal; mit Homebrew installiert, damit ruff und der pre-commit-Hook wie in der CI laufen.

**Gelernt:** _(selbst ergänzen)_

---

## 2026-11-26: Missbrauch von No-Shows verhindern (FR-26, FR-28)

**Werkzeug:** Claude Code (Opus 5.5)
**Prompt (gekürzt):**
> bau variante 1 und 2 ein

**Was zurückkam:**
- **Variante 2:** Ein No-Show lässt sich erst 15 Minuten nach Beginn melden (`NO_SHOW_DELAY`). Normale
  Bewertungen sind weiter ab Beginn möglich.
- **Variante 1:** Melden sich beide gegenseitig als No-Show, bekommt niemand Punkte. Neue Funktion
  `mutual_no_shows(ratings)` liefert die betroffenen Buchungen. `status` hat dafür den optionalen
  Parameter `mutual_no_show_bookings` und lässt deren No-Show-Punkte weg. Bisherige Aufrufe
  funktionieren unverändert.
- Tests first: 10 neue Tests (zuerst rot, weil `mutual_no_shows` fehlte), danach 63 passed, Modul
  100 %, gesamt 327 passed, 94 %.

**Was ich geprüft oder korrigiert habe:**
- Entschieden: Varianten 1 und 2 aus dem Kommentar von CS 2 umsetzen.
- Bewertung: _(selbst ergänzen)_

**Fehler / Debugging:** Designfrage statt Fehler: Die erste No-Show-Meldung erzeugt sofort einen
gespeicherten Punkt, die zweite kann Tage später kommen. Punkte dürfen nicht gelöscht werden
(ADR-0003, NFR-4). Lösung: Die Punkte bleiben als Verlauf gespeichert, `status` rechnet jedes Mal neu
und lässt gegenseitige No-Shows weg. Kommt die zweite Meldung später, hebt der nächste Aufruf eine
Sperre von selbst wieder auf.

**Gelernt:** _(selbst ergänzen)_
