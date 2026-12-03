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

---

## 2026-11-26: Lücke in Variante 1, Optionen an die Gruppe (FR-26, FR-28)

**Werkzeug:** Claude Code (Opus 5.5), GitHub CLI
**Prompt (gekürzt):**
> Ich habe nun folgendes Review bekommen, ich denke es wäre am besten, wenn man Variante 1 anders löst,
> was denkst du? … formuliere schön die Optionen, die es gibt, und schreibe in den PR, dass es eine
> Entscheidung für die Gruppe ist

**Ausgangslage (zweite Review-Runde CS 2):** Variante 1 («gegenseitige No-Shows geben keine Punkte»)
hat eine Lücke: Wer wirklich nicht erscheint, meldet innerhalb der 7 Tage die andere Person ebenfalls als
No-Show, und beide Punkte fallen weg. Beispiel: B verpasst die Session am 10.12. um 14:00, A meldet B um
14:20, B meldet A am 12.12., `status()` zählt keinen Punkt.

**Warum das wichtig ist (Risiken):**
- **FR-26 wird wirkungslos:** Die Blacklist trifft nur, wer den Trick nicht kennt. Er spricht sich
  in einer kleinen Gruppe schnell herum.
- **Fairness:** Wer zuverlässig erscheint, trägt das Risiko. Unzuverlässige verursachen weiter
  ausgefallene Sessions, ohne Folgen.
- **Vertrauen in die Plattform:** Ein Kernversprechen von Sankt Ready ist, dass Unzuverlässige
  gesperrt werden. Ist der Trick bekannt, fehlt dieser Anreiz.
- **Gegenrisiko jeder strengeren Regel:** Wer zu Unrecht als No-Show gemeldet wird, darf nicht
  automatisch bestraft werden. Darum gibt es Variante 1 überhaupt.
- Kleinere Punkte aus der Review: Ohne Default für `mutual_no_show_bookings` fällt ein vergessenes
  Argument sofort auf, statt still falsch zu rechnen. Eine rückwirkend aufgehobene Sperre braucht eine
  Mail «Sperre aufgehoben» (Paket G, CS 2).

**Was zurückkam:** Eine Einschätzung der KI und ein Kommentar auf PR #12 mit vier Optionen, gepostet nach
meiner Freigabe (https://github.com/Luggias/AIP-Sankt-Ready/pull/12#issuecomment-7204061329):
- **A: so lassen.** Die Lücke kommt ins Threat Model; der Trick bleibt beliebig oft möglich.
- **B: Variante 1 entfernen.** Jede Meldung zählt 2 Punkte; wer zu Unrecht gemeldet wird und
  zurückmeldet, wird ebenfalls bestraft.
- **C: zählen pro Person** (Vorschlag CS 2). Ab der zweiten gegenseitigen Meldung im Semester 1 Punkt;
  mild, Sperre erst nach fünf Tricks, «Semester» im Modul nicht definiert.
- **D: einmal frei pro 120 Tage** (Empfehlung BWL 3). Die erste gegenseitige Meldung einer Person in
  120 Tagen gibt keine Punkte, jede weitere zählt normal; nach drei Tricks gesperrt.

**Was ich geprüft oder korrigiert habe:**
- Selbst eingeschätzt, dass Variante 1 anders gelöst werden sollte; vor dem Posten nachgefragt, ob ein
  Kommentar eine Freigabe zurücksetzt (nein, nur neue Commits könnten das, und es gab noch keine
  formale Freigabe); den Entwurf freigegeben.
- **Entscheid der Gruppe:** Option D, nach Rücksprache in der Gruppe (28.11.2026). CS 2 hat am
  27.11. im PR für D gestimmt; ich hatte D als Owner des Moduls empfohlen. Umsetzung siehe nächster
  Eintrag.

**Fehler / Debugging:** –

**Gelernt:** _(selbst ergänzen)_

---

## 2026-11-28: Option D umgesetzt, einmal frei pro 120 Tage (FR-26, FR-28)

**Werkzeug:** Claude Code (Opus 5.5), uv, ruff, GitHub CLI
**Prompt (gekürzt):**
> Ich habe von Lukas folgenden Kommentar bekommen … Ich würde das in dem Fall so umsetzen, aber schreib
> in den PR oder in ein anderes Dokument, auf das die anderen auch Zugriff haben, dass es nach
> Rücksprache so entschieden worden ist.

**Was zurückkam:**
- **Regel:** Die erste gegenseitige No-Show-Meldung einer Person innerhalb von 120 Tagen gibt keine
  Punkte, jede weitere in diesen 120 Tagen zählt normal (2 Punkte). Gemessen ab Beginn des Slots
  (`Point.at`), wie bei `point_from_rating`. Liegt der letzte Freifall mehr als 120 Tage zurück, ist die
  nächste Meldung wieder frei.
- **Klarstellung CS 2 umgesetzt:** Der Freifall gilt für beide Beteiligten, auch die ehrliche Person
  verbraucht ihn, weil das System nicht weiss, wer lügt. Steht im Docstring von `status`.
- **Review-Punkt 2 (CS 2):** `mutual_no_show_bookings` ist jetzt ein Pflichtparameter (nur mit Namen,
  ohne Default). Ein vergessenes Argument gibt sofort einen `TypeError`.
- Tests zuerst: 8 neue Tests, 5 davon zuerst rot (zweite Meldung in 120 Tagen, genau 120 Tage, beide
  Beteiligten, drei Tricks, Pflichtparameter). Danach 71 passed, Modul 100 % (Zeilen und Zweige),
  gesamt 335 passed, 94 %.
- Entscheid im PR dokumentiert (Kommentar auf PR #12, Abschnitt in der PR-Beschreibung).

**Was ich geprüft oder korrigiert habe:**
- Entschieden, Option D wie von CS 2 präzisiert umzusetzen, und verlangt, dass der Entscheid für die
  Gruppe sichtbar festgehalten wird.
- Bewertung: _(selbst ergänzen)_

**Fehler / Debugging:**
- ruff meldete SIM102 (zwei verschachtelte `if`) und zu lange Zeilen in den Tests. Lösung: Bedingungen
  zusammengefasst, `ruff format` bricht die Zeilen um.
- Zwei Annahmen der KI, markiert mit `[assumption]`: Genau 120 Tage nach dem Freifall zählt die Meldung
  noch («mehr als 120 Tage»), und das Fenster läuft unabhängig vom Reset nach einer Sperre weiter.

**Gelernt:** _(selbst ergänzen)_

---

## 2026-11-28: Review-Runde 3 (CS 2) und 2 (CS 1) eingebaut (FR-26, FR-28, FR-30)

**Werkzeug:** Claude Code (Opus 5.5), uv, ruff
**Prompt (gekürzt):**
> ja gehe so bei 1, 2 und 3 vor – bevor du aber pushst, lass mich die Antwort, die du im PR posten
> würdest, noch durchlesen

**Ausgangslage:** CS 2 hat freigegeben, mit zwei Testvorschlägen. CS 1 hat einen Mutationstest gemacht:
32 eingebaute Fehler, 29 von den Tests gefunden. Er nennt vier Punkte, Punkt 1 vor dem Merge.

**Was zurückkam:**
- **Stornierte Buchungen (CS 1, Punkt 1):** `Booking` hat keinen Status, darum sieht `validate_rating`
  keine Stornierung. Ohne Prüfung gäbe ein No-Show für eine nie stattgefundene Session 2 Punkte. Neuer
  Hinweis im Modulkopf: Nur nicht stornierte Buchungen dürfen bewertet werden; Paket G lädt nur aktive
  Buchungen.
- **Punkt genau am Sperrende (CS 1, Punkt 2):** Test von CS 1 übernommen.
- **Gemessen ab Slot-Beginn (CS 2, Punkt 1):** Der bisherige Test unterschied Slot-Beginn und
  Meldezeit nicht, beide lagen 121 Tage auseinander. Jetzt kommt die zweite Meldung 15 Minuten nach
  ihrem Slot, die Meldungen liegen nur 115 Tage auseinander.
- **Gegenseitiger No-Show während der Sperre (CS 2, Punkt 2):** neuer Test.
- **Gegenprobe mit Mutationen:** Jeder der drei Fehler kurz eingebaut, und jeder wird jetzt von einem
  Test gefunden: `<=` statt `<` bei der Sperre; Option D vor der Sperre geprüft; Punkt mit
  `submitted` statt Slot-Beginn. Danach das Original wiederhergestellt.
- Ergebnis: 73 Tests im Modul, 100 %; gesamt 337 passed, 94 %; ruff grün.

**Was ich geprüft oder korrigiert habe:**
- Entschieden, Punkt 1 als Hinweis für den Einbau zu lösen statt `types.py` zu ändern; verlangt, die PR-Antwort
  vor dem Push und dem Posten zu lesen und selbst freizugeben.
- Bewertung: _(selbst ergänzen)_

**Fehler / Debugging:** Der naheliegende Test für «No-Show während der Sperre» (der gegenseitige No-Show
in der Sperre liegt weniger als 120 Tage nach dem Freifall) wäre auch bei vertauschter Prüfung grün
geblieben, weil er dann ohnehin nicht frei ist. Lösung: Der No-Show in der Sperre liegt mehr als
120 Tage nach dem Freifall (134 Tage). So würde er den Freifall nur bei der falschen Reihenfolge
verbrauchen. Mit der Mutation nachgeprüft.

**Gelernt:** _(selbst ergänzen)_

---

## 2026-11-28: Code-Review vor dem Push: Befunde #2, #3, #4, #6 (FR-15, FR-26, FR-28)

**Werkzeug:** Claude Code (Opus 5.5), `/code-review` (Stufe high), uv, ruff
**Prompt (gekürzt):**
> kontrolliere den Code nochmal /code-review, sobald Code-Review alles freigibt, fahre fort …
> baue 3, 4, 6 und 2 so ein; notiere in meinem PR und AI-Log nochmal genau, was das Problem von 2 ist

**Was zurückkam:** Das Code-Review hat nicht alles freigegeben, sondern 7 Befunde gemeldet. Darum zuerst
nicht gepusht. Bewertet:
- **#2 (inhaltlich, siehe unten):** eingebaut.
- **#3:** `point_from_rating` prüfte nicht, ob Bewertung und Buchung zusammengehören. Bei falscher
  Buchung bekäme der Punkt Buchungsnummer und Datum zweier verschiedener Sessions. Jetzt
  `ValueError`.
- **#4:** `scores` mittelt alles, was es bekommt. Neuer Hinweis für den Einbau: nur die *erhaltenen*
  Bewertungen übergeben.
- **#6:** `feedback = None` (NULL aus der Datenbank) liess `validate_rating` abstürzen. Jetzt gilt
  None als leer.
- **Nicht geändert:** #1 (Fenster ab dem letzten Freifall statt rollierend; so von CS 2 in der
  Freigabe bestätigt), #5 (rückwirkend aufgehobene Sperre; bewusste Folge von Option D, Threat Model
  A11, Mail in Paket G), #7 (Doku-/Setup-Commits ohne FR-Nummer; so auch auf `main` üblich, schon
  gepusht, kein Force-Push).

**Problem von #2:** Eine Bewertung ist ab Beginn der Session möglich, ein No-Show erst ab 15 Minuten,
und jede Person bewertet eine Buchung nur einmal. Beispiel: Die Session findet statt und endet früh.
B bewertet A nach 10 Minuten normal mit Scores, A meldet B nach 15 Minuten als No-Show. B hat seine
eine Bewertung schon verbraucht und kann nicht zurückmelden. Bisher erkannte `mutual_no_shows` nur
gegenseitige No-Show-Meldungen als Widerspruch, darum bekam B die vollen 2 Punkte, ohne sich wehren
zu können.

**Warum ein Freifall hier Sinn ergibt:** Eine normale Bewertung mit Scores sagt «die Session hat
stattgefunden», eine No-Show-Meldung gegen dieselbe Person sagt «sie war nicht da». Beides kann nicht
stimmen, die Kombination ergibt keinen Sinn. Das ist derselbe Widerspruch wie bei einer gegenseitigen
Meldung: Einer von beiden lügt, und das System weiss nicht, wer. Darum muss es ein Freifall nach
Option D sein und nicht automatisch 2 Punkte.

**Umsetzung:** `mutual_no_shows` liefert zusätzlich Buchungen, in denen eine Person als No-Show
gemeldet wurde, die selbst eine normale Bewertung abgegeben hat. In `status` gilt für diese
Buchungen die Regel von Option D. Den Freifall verbraucht **nur die gemeldete Person (B)**, weil nur
sie einen No-Show-Punkt hat. Die Meldende (A) behält ihren Freifall.
- Ein alter Test («No-Show plus normale Bewertung = nicht widersprüchlich») widersprach dem neuen
  Entscheid und wurde angepasst. Der Fall ist jetzt im neuen Test abgedeckt.
- Tests zuerst: 5 neue (3 zuerst rot). Danach 78 Tests im Modul, 100 % (Zeilen und Zweige), gesamt
  342 passed, ruff grün.

**Was ich geprüft oder korrigiert habe:**
- **Mein Entscheid zu #2:** Eine No-Show-Meldung gegen jemanden, der die Session normal bewertet hat,
  ist widersprüchlich und fällt unter den Freifall von Option D. Den Freifall verbraucht nur die
  gemeldete Person. Die Alternative («beide verbrauchen ihn») hätte einen zusätzlichen Parameter in
  `status` gebraucht; ich habe mich für die einfache Variante entschieden.
- **Zur Besprechung in der Gruppe:** Das erweitert die beschlossene Option D. Offen ist auch die
  Asymmetrie: Wer andere wiederholt fälschlich meldet, verbraucht dabei keinen Freifall.
- Gefragt, wem der Freifall abgezogen wird; #3, #4 und #6 zum Einbau freigegeben.
- Bewertung: _(selbst ergänzen)_

**Fehler / Debugging:** –

**Gelernt:** `/code-review` vor dem Push ist sehr hilfreich. Obwohl alle Tests grün waren und die Coverage
bei 100 % lag, fand es echte Fehler: `point_from_rating` hätte bei einer falschen Buchung einen Punkt mit
Daten zweier verschiedener Sessions erzeugt (#3), und eine leere Rückmeldung aus der Datenbank hätte
`validate_rating` abstürzen lassen (#6). Die Tests prüfen nur, woran ich beim Schreiben gedacht habe; das
Code-Review schaut unabhängig auf den Code und findet auch Fälle, an die ich nicht gedacht habe. Nicht jeder
Befund ist berechtigt (#1, #5, #7 habe ich begründet nicht übernommen), darum bewerte ich jeden selbst. Seither
lasse ich es vor jedem Push laufen, und es hat in fast jeder Runde noch etwas gefunden, das ich ausbessern
konnte.

---

## 2026-11-28: #2 zurückgenommen, als Restrisiko behandelt (FR-26, FR-28)

**Werkzeug:** Claude Code (Opus 5.5), `/code-review` (Stufe high)
**Prompt (gekürzt):**
> oder wäre es smart, die vorherige Änderung rückgängig zu machen und es als Restrisiko zu behandeln? …
> Im Fall von einem gegensätzlichen No-Show kann allerdings der Fall sein, dass sich die Personen bei
> einem persönlichen Treffen in der realen Welt nicht finden, da sie keinen genauen Treffpunkt
> vereinbart haben.

**Was zurückkam:** Das zweite Code-Review hat in meiner Umsetzung von #2 eine neue Hintertür gefunden:
Wer wirklich nicht erschienen ist, wird korrekt als No-Show gemeldet und schickt *danach* eine normale
Bewertung mit erfundenen Scores. Damit galt die Buchung als widersprüchlich, die Person bekam den
Freifall, und die meldende Person erhielt gefälschte Scores. Die KI schlug vor, die Regel zu schärfen
(nur wenn die normale Bewertung vor der Meldung kam). Ich habe stattdessen entschieden, #2 ganz
zurückzunehmen.
- `mutual_no_shows` erkennt wieder nur echte gegenseitige No-Show-Meldungen. Der Fall «No-Show gegen
  eine normale Bewertung» ist als Restrisiko mit einem eigenen Test dokumentiert: Die gemeldete Person
  bekommt 2 Punkte.
- Weiter drin: #3, #4, #6 sowie zwei Hinweise für den Einbau aus dem zweiten Review.
  `mutual_no_shows` braucht die Bewertungen beider Beteiligten; die Datenbank sollte nur einen Punkt
  pro Person, Grund und Buchung erlauben.
- Ergebnis: 77 Tests im Modul, 100 % (Zeilen und Zweige), gesamt 341 passed, ruff grün.

**Was ich geprüft oder korrigiert habe:**
- **Entscheid:** #2 nicht umsetzen, sondern als Restrisiko behandeln. Es geht an CS 2 fürs Threat
  Model und ist ein Punkt für die Gruppe.
- **Neue Frage an die Gruppe:** Sollen die gesammelten Punkte jedes Semester zurückgesetzt werden?
  Heute gehen sie nur nach einer Sperre auf 0 (FR-30); sonst bleiben sie stehen.
- Bewertung: _(selbst ergänzen)_

**Fehler / Debugging:** Meine erste Umsetzung von #2 hat ein Problem gelöst und dabei ein neues
geschaffen. Gefunden hat es das zweite Code-Review vor dem Push, nicht die Tests: Die Tests prüften nur
den beabsichtigten Fall, nicht den Missbrauch.

**Gelernt:** Ich wollte #2 zuerst einbauen, weil eine normale Bewertung und eine No-Show-Meldung gegen
dieselbe Person keinen Sinn ergeben und B sich nicht wehren konnte. Nach dem zweiten Code-Review habe
ich es doch nicht gemacht:
1. Der Freifall hätte eine neue Hintertür geöffnet (hinterher normal bewerten).
2. Anders als bei gegenseitigen No-Shows gibt es hier keinen ehrlichen Fall. Zwei Personen, die sich
   ohne genauen Treffpunkt verpassen, melden sich *beide* als No-Show; «normal bewertet» und «nicht da»
   schliessen sich dagegen aus, einer lügt sicher.
3. Eine einzelne falsche Meldung gibt 2 Punkte und sperrt allein niemanden (Sperre erst ab mehr als 3).

Ein Freifall ist nur dort sinnvoll, wo es auch ein ehrliches Missverständnis geben kann. Jede neue
Ausnahme sollte ich darauf prüfen, ob sie sich missbrauchen lässt, nicht nur darauf, ob sie das
ursprüngliche Problem löst.

---

## 2026-11-29: Review CS 1, dritte Runde: Restrisiko, Test der Annahme, Punkte verfallen (FR-15, FR-28, FR-30)

**Werkzeug:** Claude Code (Opus 5.5), `/code-review` (Stufe high), uv, ruff
**Prompt (gekürzt):**
> Lass Punkt 1 als Restrisiko, aber begründe es im AI-Log und im PR; bau den Test für die Annahme ein und
> prüfe es mit einem eingebauten Fehler. … du kannst Punkt 4 eigentlich auch schon einbauen, gehe aber
> sicher, dass du im AI-Log das Ganze erwähnst und begründest.

**Ausgangslage:** CS 1 hat zum zweiten Mal einen Mutationstest gemacht (12 eingebaute Fehler, 11
gefunden). Keiner seiner vier Punkte blockiert den Merge.

**Was zurückkam:**
- **Punkt 1, Rache-Bewertung (Restrisiko):** B fehlt, A meldet B als No-Show, danach bewertet B A mit
  1/1/1/1. Die Bewertung ist gültig und zählt in den öffentlichen Scores von A (5, 5, 1 → 3,67). Ein neuer
  Test hält das Verhalten fest; der Code bleibt unverändert.
- **Punkt 2, Test der Annahme:** «Das Fenster für den Freifall läuft unabhängig vom Reset nach einer
  Sperre weiter.» Das kann nur an der Grenze greifen: Freifall und Sperre beginnen im selben Moment, und
  genau 120 Tage später kommt der nächste gegenseitige No-Show (nicht frei, 2 Punkte). Neuer Test dafür.
- **Punkt 4, Punkte verfallen (FR-30):** Nach 120 Tagen ohne neuen Punkt gehen alle Punkte auf 0,
  zusätzlich zum Reset nach einer Sperre. Umsetzung in `status` nach dem Vorschlag von CS 1:
  - `last_point` merkt sich den letzten Punkt, der gezählt hat.
  - Liegt ein neuer Punkt 120 Tage oder mehr danach, verfallen die alten zuerst.
  - Am Ende: Ohne laufende Sperre und nach 120 Tagen ohne Punkt ist der Stand 0.
  - Grenze wie bei der Sperre: Genau nach 120 Tagen sind die Punkte weg. Ein freier gegenseitiger
    No-Show und ein Punkt während einer Sperre zählen nicht als neuer Punkt.
  - Die App ruft weiterhin nur `status` auf und muss nichts ändern.
- Tests zuerst: 6 neue Tests (die 3 für den Verfall zuerst rot); alle bisherigen Erwartungswerte
  unverändert. Danach 83 Tests im Modul, 100 % (Zeilen und Zweige), gesamt 347 passed, ruff grün.
- **Gegenprobe mit 6 eingebauten Fehlern:** Jeder wird jetzt gefunden. Getestet: Reset setzt auch den
  Freifall zurück (Punkt 2 von CS 1), `>` statt `>=` beim Verfall (in der Schleife und am Ende),
  freier No-Show als neuer Punkt, Verfall am Ende fehlt, Verfall in der Schleife fehlt. Danach das
  Original wiederhergestellt.

**Was ich geprüft oder korrigiert habe:**
- **Entscheid Punkt 1, so lassen (Restrisiko):**
  1. Scores erscheinen erst ab 3 Bewertungen, ein einzelner Ausreisser verdünnt sich.
  2. Die Alternative («Bewertung nach einer No-Show-Meldung zählt nicht») liesse sich umgekehrt
     missbrauchen: Wer zuerst falsch meldet, blendet die ehrliche Bewertung der anderen Person aus.
  3. Das ist dieselbe Abwägung wie bei #2: Jede neue Ausnahme ist selbst angreifbar, und der Schaden ist
     begrenzt.

  Geht als Restrisiko an CS 2 fürs Threat Model (A11).
- **Entscheid Punkt 4, schon jetzt einbauen:** Ohne Verfall summieren sich alte oder einzelne falsche
  Vorfälle unbegrenzt; mit zwei späten Absagen Jahre später wäre jemand gesperrt. 120 Tage passen zur
  Sperrdauer und zum Fenster von Option D. Weil es FR-30 ändert, braucht es noch das OK der Gruppe
  (Wortlaut im Report: «After a suspension ends, or after 120 days without a new point, the points go
  back to 0.»). Stimmt die Gruppe nicht zu, lässt es sich mit einem Commit zurücknehmen.
- Bewertung: _(selbst ergänzen)_

**Fehler / Debugging:** Für Punkt 2 hatte CS 1 «eine Sperre, die vor Ablauf der 120 Tage endet»
vorgeschlagen. Das geht nicht: Eine Sperre beginnt frühestens beim Freifall und dauert 120 Tage. Der Test
nutzt deshalb die einzige Stelle, an der die Annahme greift: Freifall und Sperre beginnen im selben
Moment, und der nächste gegenseitige No-Show kommt genau 120 Tage später.

**Gelernt:** _(selbst ergänzen)_

---

## 2026-11-29: Code-Review vor dem Push: späte Meldungen, #4 und #6 (FR-15, FR-26, FR-28, FR-30)

**Werkzeug:** Claude Code (Opus 5.5), `/code-review` (Stufe high)
**Prompt (gekürzt):**
> 2 und 3 stellen aus meiner Sicht kein Problem dar. 1 finde ich auch okay … er hat sich im vergangenen
> Semester nicht fair ggü. anderen benommen und ist deswegen dann direkt im neuen Semester gesperrt, das
> ist fair … Behebe 4 und 6, so wie von dir vorgeschlagen.

**Was zurückkam:** Das Code-Review gab nach dem Einbau von Punkt 4 (Verfall) nicht frei, darum zuerst
nicht gepusht. Drei wichtige Befunde haben eine gemeinsame Ursache: Ein No-Show-Punkt ist auf den
Slot-Beginn datiert (Entscheid CS 1), kann aber bis 7 Tage nach der Session gemeldet werden, und
`status` rechnet immer neu. Eine späte Meldung kann deshalb rückwirkend etwas ändern:
1. Scheinbar verfallene Punkte zählen wieder. Beispiel: Am Tag 121 zeigt `status` 0, am Tag 125 kommt
   eine Meldung für eine Session vom Tag 119, und die alten Punkte sind zurück.
2. Ein anderer gegenseitiger No-Show wird zum Freifall.
3. Eine Sperre beginnt (und endet) früher als im Moment, in dem sie ausgelöst wurde.

Behoben, je mit Test und gegen einen eingebauten Fehler geprüft:
- **#4:** `mutual_no_shows` zählte jede Buchung mit zwei verschiedenen Meldenden als gegenseitig. Eine
  ungültige Meldung einer unbeteiligten Person hätte einen echten No-Show zum Freifall gemacht. Jetzt
  heisst gegenseitig: A meldet B und B meldet A. Meldungen gegen sich selbst zählen nicht.
- **#6:** `scores` prüfte nur, ob die Scores gesetzt sind. Ein ungeprüfter Datensatz mit `True`, 0 oder
  9 hätte die öffentlichen Durchschnitte verfälscht. Jetzt dieselbe Prüfung (ganze Zahl 1–5) wie in
  `validate_rating`.
- Ergebnis: 86 Tests im Modul, 100 % (Zeilen und Zweige), gesamt 350 passed, ruff grün.

**Was ich geprüft oder korrigiert habe:**
- **Entscheid zu 1–3, so lassen:** Bei 2 und 3 sehe ich kein Problem. Zu 1: Die Punkte waren nie
  wirklich verfallen, der neue No-Show (Tag 119) lag noch in den 120 Tagen und wurde nur später
  gemeldet. Das Fehlverhalten gehört in den alten Zeitraum. Ist die Person deswegen direkt im neuen
  Semester gesperrt, ist das fair gegenüber den anderen. Dazu kommt ein Hinweis für den Einbau:
  `status` als vorläufig anzeigen, bis 7 Tage nach der letzten Session der Person vergangen sind.
- **Festgehalten, nicht geändert:** Die beiden 120-Tage-Grenzen sind verschieden. Ein gegenseitiger
  No-Show genau 120 Tage nach dem Freifall ist noch nicht frei («mehr als 120 Tage», CS 2), Punkte sind
  genau nach 120 Tagen verfallen («genau nach 120 Tagen weg», CS 1). Das geht an die Gruppe, falls sie
  es angleichen will.
- Die Verfall-Tests kommen aus dem Vorschlag von CS 1, nicht aus dem heutigen FR-30. Das ist bewusst
  so; es braucht noch das OK der Gruppe (siehe vorheriger Eintrag).
- Bewertung: _(selbst ergänzen)_

**Fehler / Debugging:** –

**Gelernt:** _(selbst ergänzen)_

---
---

# Issue #29: `scores()` soll die Anzahl der Bewertungen mitliefern (FR-15, FR-26)

Ab hier arbeite ich an Issue #29 (von CS 2, 30.11.2026), Branch `bwl3/scores-count`. PR #12 mit dem
Modul ist am 29.11. in `main` gemergt.

## 2026-12-01: Start von Issue #29, das Problem

**Werkzeug:** Claude Code (Opus 5.5)
**Prompt (gekürzt):**
> führe mich durch Issue #29 durch … Gehe so vor, wie du vorgeschlagen hast … Mache im AI-Log klar,
> dass ab jetzt an diesem Issue gearbeitet wird, und beschreibe das Problem, das wir hier lösen.
> Zu deinen Fragen: 1. setze die Empfehlung mit einer neuen Funktion um; 2. Ja

**Problem 1, die Anzahl hinter den Scores:** Die App zeigt in der Suche und auf der Buchungsseite neben
den Durchschnitten «from N ratings». Dafür braucht sie die Anzahl der Bewertungen, die `scores()`
mitzählt: kein No-Show, alle drei öffentlichen Scores ganze Zahlen von 1 bis 5. `scores()` gibt diese
Zahl nicht heraus. CS 2 zählt sie darum mit einem Umweg (`rules._with_scores`): `scores()` wird für jede
Bewertung einzeln aufgerufen (dreifach kopiert) und gezählt, wie oft ein Ergebnis kommt. Das stimmt,
hängt aber davon ab, wie sich `scores()` bei kopierten Bewertungen verhält. CS 1 merkte in der Review von
PR #28 an: Ändert sich die Regel, passt «from N» womöglich nicht mehr zu den Durchschnitten.
→ **Lösung:** eine neue Funktion `ratings_with_scores(received) -> int`. `scores()` bleibt unverändert,
damit nichts bricht (auch nicht die Suche von BWL 1). Beide nutzen dieselbe interne Regel, darum können
Anzahl und Durchschnitte nie auseinanderlaufen.

**Problem 2, No-Show ohne vereinbartes Setup:** Die Regel «Ein No-Show ist nur möglich, wenn beide dem
Setup zugestimmt haben» steht heute nur in der App (`no_show_allowed` in `app/api/ratings.py`). Ohne
sie könnte man jemanden sperren lassen: einen Slot kurz vor Beginn buchen, kein Setup vereinbaren, den
anderen als No-Show melden, zweimal (A12 im Threat Model). Fachlich gehört sie in `validate_rating`.
→ **Lösung:** `validate_rating` lehnt einen No-Show ab, wenn nicht beide in `Booking.agreed` stehen. Der
Teil zum Videocall («ohne Zoom-Schlüssel kein No-Show») bleibt in der App, weil er von App-Einstellungen
abhängt und das Modul nur `types.py` und die Standardbibliothek nutzen darf.

**Vorbereitung:**
- `main` aktualisiert und den neuen Branch nach dem Muster der Gruppe benannt (`<rolle>/<thema>`, z. B.
  `cs1/call-ui`, `bwl2/booking-rules`).
- Beim `git pull` hat iCloud 155 Kopien mit «2» im Namen angelegt (ältere Stände der Dateien) und eine
  Kopie von `.git/index`. Geprüft: Zu jeder Kopie gibt es die echte, versionierte Datei, und
  `git fsck` ist sauber. Die Kopien nach `~/sankt-ready-icloud-duplikate-2026-12-01` verschoben, nicht
  gelöscht. Danach 753 Tests grün.

**Was ich geprüft oder korrigiert habe:**
- Entschieden: neue Funktion statt geänderter Signatur von `scores()`; die No-Show-Regel gleich mit in
  diesen PR.
- Verlangt, dass der Branch-Name zu den Namen der Gruppe passt und meine Rolle enthält.
- Bewertung: _(selbst ergänzen)_

**Fehler / Debugging:** iCloud und Git vertragen sich schlecht. Das Repo liegt in iCloud Drive, und bei
vielen gleichzeitigen Dateiänderungen (Pull) entstehen Konfliktkopien. Abhilfe auf Dauer: das Repo
ausserhalb von iCloud klonen.

**Gelernt:** Ein Git-Repository gehört nicht in einen synchronisierten Ordner wie iCloud Drive. iCloud
und Git schreiben gleichzeitig in dieselben Dateien, und iCloud legt dann eigene Kopien an («Dateiname 2»,
auch im versteckten `.git`-Ordner) oder eigene Hilfsdateien. Das ist mir mehrmals passiert: `.coverage 2`
nach einem Testlauf (28.11.) und 155 Kopien nach dem Pull von `main` (01.12.). Solche Kopien können
unbemerkt in einen Commit geraten (`git add -A`) oder Tests und Werkzeuge stören. Die Versionierung und
das Backup übernimmt ohnehin GitHub. Beim nächsten Projekt klone ich das Repository darum von Anfang an in
einen lokalen, nicht synchronisierten Ordner (z. B. `~/dev/`).

---

## 2026-12-01: `ratings_with_scores` (FR-15, Issue #29, Teil 1)

**Werkzeug:** Claude Code (Opus 5.5), uv, ruff
**Prompt (gekürzt):**
> 1. setze die Empfehlung mit einer neuen Funktion um

**Was zurückkam:**
- Neue Funktion `ratings_with_scores(received) -> int`: Sie zählt die Bewertungen, die `scores()`
  mittelt.
- Die Regel «Bewertung mit Scores» (kein No-Show, alle drei öffentlichen Scores ganze Zahlen 1–5) steht
  jetzt in einer einzigen internen Funktion `_has_scores`, die `scores()` und `ratings_with_scores()`
  beide nutzen. `scores()` selbst verhält sich unverändert.
- Tests zuerst (5 neue, davon einer mit 5 Fällen), zuerst rot, weil die Funktion fehlte:
  - zählt nur gültige Bewertungen
  - leere Liste → 0
  - Performance zählt nicht mit
  - `scores()` liefert genau dann `None`, wenn die Anzahl unter 3 liegt
  - Der Durchschnitt stammt genau aus den gezählten Bewertungen.
- Gegenprobe mit drei eingebauten Fehlern, jeder gefunden: Anzahl mit eigener Regel, Anzahl zählt alles,
  `scores()` mit eigener Regel.
- Ergebnis: 95 Tests im Modul, 100 %; ruff grün.

**Was ich geprüft oder korrigiert habe:** _(selbst ergänzen)_

**Fehler / Debugging:** –

**Gelernt:** _(selbst ergänzen)_

---

## 2026-12-01: No-Show nur mit vereinbartem Setup (FR-26, Issue #29, Teil 2)

**Werkzeug:** Claude Code (Opus 5.5), uv, ruff
**Prompt (gekürzt):**
> 2. Ja … Nimm Option A wie du empfohlen hast.

**Was zurückkam:**
- `validate_rating` lehnt einen No-Show ab, wenn nicht beide Beteiligten in `Booking.agreed` stehen.
  Sonst könnte man jemanden sperren lassen: kurz vor Beginn buchen, kein Setup vereinbaren, No-Show
  melden, zweimal (A12 im Threat Model).
- Tests zuerst (3 neue, zusammen 5 Fälle):
  - No-Show mit nur einer oder keiner Zustimmung → genau eine Fehlermeldung
  - No-Show mit beiden Zustimmungen → gültig
  - Eine normale Bewertung ohne vereinbartes Setup bleibt gültig.
- **Konflikt mit der App:** Die Route (`app/api/ratings.py`, CS 2) prüfte dieselbe Regel selbst und hängte
  ihre Meldung an. Bei einem No-Show ohne Setup kamen dadurch zwei Meldungen mit derselben Aussage, und
  zwei API-Tests von CS 2 (sie prüfen den Anfang der Meldung) wurden rot. Nichts committet, drei Optionen
  vorgelegt.
- **Option A umgesetzt:**
  - Das Modul verwendet den Wortlaut der App («A no-show can only be reported when you both agreed on
    the setup. You can still rate the session.»).
  - Die Route prüft nur noch den Videocall-Teil, der App-Einstellungen braucht. Die Konstante
    `NO_AGREED_SETUP` fällt weg.
  - Ergebnis: eine Meldung statt zwei; die Tests von CS 2 bleiben unverändert grün.
  - *Später geändert (siehe die zwei nächsten Einträge):* Die Route prüft wieder die ganze Regel als
    zweite Absicherung, und der Text steht nur noch einmal, als Konstante im Modul.
- Gegenprobe mit drei eingebauten Fehlern, jeder gefunden, teils auch von den API-Tests: Regel fehlt im
  Modul; eine Zustimmung reicht; Regel gilt auch für normale Bewertungen.
- Ergebnis: 100 Tests im Modul, Modul und Route 100 %; gesamt 767 passed; ruff grün.

**Was ich geprüft oder korrigiert habe:**
- Entschieden: Option A. Das ist die kleinste vollständige Lösung, auch wenn sie eine Datei von CS 2
  ändert (wird im PR klar genannt, CS 2 ist Reviewer).
- Bewertung: _(selbst ergänzen)_

**Fehler / Debugging:** Die erste Fassung brach zwei API-Tests von CS 2. Ursache: Dieselbe Regel stand an
zwei Stellen, und beide meldeten. Gefunden, weil vor dem Commit die ganze Testsuite lief, nicht nur die
Tests des Moduls.

**Gelernt:** _(selbst ergänzen)_

---

## 2026-12-01: Code-Review vor dem Push, zweite Absicherung (FR-26, Issue #29)

**Werkzeug:** Claude Code (Opus 5.5), `/code-review` (Stufe high)
**Prompt (gekürzt):**
> Vor du den Code pushst, lass Code-Review nochmals den Code prüfen.

**Was zurückkam:** 5 Kleinigkeiten, 2 davon übernommen:
- **Zweite Absicherung in der Route:** Mit Option A hing der Schutz gegen A12 allein am Modul. Würde die
  Regel dort später gelockert, fiele er unbemerkt weg. Jetzt prüft die Route wieder die ganze Regel
  (`no_show_allowed`), meldet sich aber nur, wenn `validate_rating` nichts gemeldet hat. So bleibt es bei
  einer Meldung, und die Regel steht doppelt. Gegenprobe: Fehlt die Regel im Modul, werden die
  Modul-Tests rot, die API-Tests von CS 2 bleiben grün (die Route schützt allein).
- **Neuer Testfall:** Zustimmung einer unbeteiligten Person plus nur einer beteiligten → Fehler. Sonst
  bliebe eine Abkürzung wie «zwei Zustimmungen reichen» unbemerkt. Mit Mutation geprüft.
- Nicht geändert, im PR genannt:
  - Die App ruft `ratings_with_scores` noch nicht auf (CS 2 stellt das laut Issue selbst um).
  - Erweiterte Schnittstelle und geänderter Docstring (so von CS 2 im Issue gewünscht).
  - Die API-Tests von CS 2 prüfen den Anfang des Meldungstexts (Hinweis an CS 2).
- Ergebnis: 101 Tests im Modul, Modul und Route 100 %; gesamt 768 passed; ruff grün.

**Was ich geprüft oder korrigiert habe:** _(selbst ergänzen)_

**Fehler / Debugging:** –

**Gelernt:** _(selbst ergänzen)_

---

## 2026-12-01: Code-Review, zweite Runde (FR-26, Issue #29)

**Werkzeug:** Claude Code (Opus 5.5), `/code-review` (Stufe high)
**Prompt (gekürzt):** – (gleicher Auftrag: vor dem Push das Code-Review laufen lassen)

**Was zurückkam:** wieder nur Kleinigkeiten, 3 übernommen:
- **Rückschritt durch die zweite Absicherung behoben:** Mit «nur melden, wenn das Modul nichts gemeldet
  hat» fehlte bei einem No-Show mit zusätzlichem Fehler (z. B. Freitext) die Videocall-Meldung. Die
  Person hätte zweimal korrigieren müssen. Jetzt kommt die Videocall-Meldung immer; nur «beide müssen
  zustimmen» wird unterdrückt, wenn das Modul schon etwas gemeldet hat.
- **Ein Text statt zwei:** Die Meldung steht als Konstante `NO_SHOW_NEEDS_AGREED_SETUP` im Modul; die
  Route übernimmt sie, statt eine eigene Kopie zu führen.
- **KI-Log:** Beim Eintrag «Option A» steht jetzt, dass er durch die späteren Einträge überholt ist.
- **Neuer API-Test** für die zweite Absicherung: Meldet das Modul nichts, lehnt die Route den No-Show ohne
  Setup trotzdem ab, ohne Punkt. Mit Mutation geprüft (ohne die Zeile in der Route wird er rot).
- Nicht geändert: Die App ruft `ratings_with_scores` noch nicht auf, das übernimmt CS 2. Darum im PR
  «Refs #29» statt «Closes #29». Erweiterte Schnittstelle und Docstring wurden im Issue gewünscht.
- Ergebnis: Modul und Route 100 %; gesamt 769 passed; ruff grün.

**Was ich geprüft oder korrigiert habe:** _(selbst ergänzen)_

**Fehler / Debugging:** Meine eigene Korrektur aus der ersten Runde (`and not errors`) hatte einen
Nebeneffekt, den erst die zweite Runde gefunden hat: Sie unterdrückte auch die Videocall-Meldung.

**Gelernt:** _(selbst ergänzen)_

---

## 2026-12-01: Letzte Code-Review-Runde vor dem Push (FR-26, Issue #29)

**Werkzeug:** Claude Code (Opus 5.5), `/code-review` (Stufe high)

**Was zurückkam:** nur Kleinigkeiten, 3 übernommen:
- Route: Die Meldung «beide müssen zustimmen» kommt, sobald sie in den Fehlern noch fehlt (Vergleich mit
  der gemeinsamen Konstante, nicht mit einem Wortlaut), statt nur bei sonst leerer Fehlerliste. So erfährt
  die Person alle Gründe auf einmal.
- Kommentar in der Route an das Verhalten angepasst.
- Die Modul-Tests zur Zustimmung prüfen die genaue Meldung statt nur «eine Meldung».
- Nicht geändert, im PR genannt: App nutzt `ratings_with_scores` noch nicht (CS 2); erweiterte
  Schnittstelle (im Issue gewünscht).
- Ergebnis: 769 passed, Modul und Route 100 %, ruff grün. Danach gepusht und PR angelegt.

**Was ich geprüft oder korrigiert habe:** _(selbst ergänzen)_

**Fehler / Debugging:** –

**Gelernt:** _(selbst ergänzen)_

---

## 2026-12-01: Reviews von CS 1 und CS 2 zu PR #40 eingebaut (FR-15, FR-26, Issue #29)

**Werkzeug:** Claude Code (Opus 5.5), uv, ruff, `/code-review` (Stufe high)
**Prompt (gekürzt):**
> führe mich durch beide Kommentare durch … fahre so fort wie du vorgeschlagen hast, also C hier
> erledigen und D Lukas überlassen

**Ausgangslage:** CS 2 hat freigegeben (mit zwei kleinen Bitten), CS 1 gibt frei, sobald vier kleine
Punkte drin sind. Beide sehen A und B gleich, bei C und D widersprechen sie sich.

**Was zurückkam:**
- **A, Kommentar zur Videocall-Meldung (beide):** Der Kommentar in der Route sagte «immer». Tatsächlich
  kommt die Meldung nur, wenn beide zugestimmt haben. Kommentare an das Verhalten angepasst (das Verhalten
  bleibt, weil sich das Setup nach Beginn nicht mehr ändern lässt).
- **B, Test für die doppelte Meldung (beide):** Zuerst nachgeprüft: Mit `else:` statt
  `elif NO_AGREED_SETUP not in errors:` kam die Meldung doppelt, und alle 59 Tests blieben grün, weil die
  zwei API-Tests nur den Anfang des Textes prüften. Die Tests prüfen jetzt auf Gleichheit mit
  `ratings_blacklist.NO_SHOW_NEEDS_AGREED_SETUP`; mit `else:` werden sie rot.
- **C, `ratings_with_scores` in der App (CS 1):** `rules.public_scores` nutzt jetzt
  `ratings_blacklist.ratings_with_scores`, der Umweg `_with_scores` ist gelöscht. Damit ist Issue #29 mit
  diesem PR erledigt («Closes #29»); CS 2 muss dafür nichts mehr tun.
- **D, Threat Model A12 (CS 1):** Nicht geändert. CS 2 hat angekündigt, A12 selbst nachzuführen, und das
  Threat Model ist seine Datei.
- Ergebnis: 769 passed; Modul und Route 100 %, die geänderte Zeile in `rules.py` abgedeckt; ruff grün.

**Was ich geprüft oder korrigiert habe:**
- Entschieden: C in diesem PR erledigen (eine Zeile, Bedingung von CS 1 für die Freigabe), D CS 2
  überlassen (seine Datei, von ihm angekündigt).
- Bewertung: _(selbst ergänzen)_

**Fehler / Debugging:** Mein eigener Kommentar aus der letzten Runde («every reason at once») beschrieb
das Verhalten falsch. Beide Reviewer haben es bemerkt. Der Test, der eine doppelte Meldung finden
sollte, fehlte; erst die Mutation `else:` zeigte die Lücke.

**Gelernt:** Widersprechen sich die Kommentare verschiedener Reviewer, hier CS 1 und CS 2 bei C und
D, entscheide ich mich klar und schreibe die Entscheidung ausdrücklich in den PR: wer was erledigt und
warum. Ohne diese Klarheit warten womöglich beide aufeinander, oder zwei Personen ändern dieselbe
Stelle. Hier stand im PR deshalb ausdrücklich, dass C in diesem PR erledigt ist und CS 2 dafür nichts
mehr tun muss, und dass CS 2 das Threat Model (D) wie angekündigt selbst nachführt.

---
---

# Issue #36: Teilfeedback pro Ziel-Track (FR-13)

Ab hier arbeite ich an Issue #36 (von CS 2, 30.11.2026), Branch `bwl3/sub-feedback`.

## 2026-12-01: Start von Issue #36, das Problem und die Kriterien

**Werkzeug:** Claude Code (Opus 5.5)
**Prompt (gekürzt):**
> Ich will zuerst verstehen, wie die aktuelle Software aufgebaut ist bezüglich Arten von Interviews –
> kann man sich spezifisch für Technische und Personal-Fit-Interviews anmelden? Je nachdem müsste es ja
> dann auch andere Kriterien geben. … Kriterien passen vorerst so. Gehe so vor wie vorgeschlagen.

**Problem:** FR-13 verlangt bei der Interview-Performance «detailed sub-feedback points per target
track». `Rating` hat dafür kein Feld. CS 2 hat die App-Seite in PR #39 gebaut (Formular, Speicherung,
Anzeige nur für die bewertete Person, FR-16). Die Prüfregel steht dort vorläufig in
`rules.sub_feedback_errors`, mit einem Anschluss für eine Funktion `validate_sub_feedback` in meinem
Modul. Sein Entwurf ordnete die Kriterien nur nach dem **Track**.

**Was die Analyse der Software ergab:**
- Jede Session hat genau **ein Format**: Case Study, Technical oder Personal Fit (Entscheid Session 2,
  Punkt 4). Das Format ist ein Pflichtfilter der Suche, beide üben dasselbe Format abwechselnd.
- Der **Track** gehört zur Person, nicht zur Session. Für das Teilfeedback wählt die bewertende Person
  einen Track der anderen.
- Folge: Kriterien nur nach Track vermischen die Formate. «Rechnen» lässt sich in einer Personal-Fit-Session
  nicht bewerten; IB mischte technisches Wissen und die Story «Why IB».

**Was ich geprüft oder korrigiert habe:**
- Gefragt, ob man sich für einzelne Interviewarten anmelden kann. Entschieden: Die Kriterien hängen von
  **Format und Track** ab, damit jedes Kriterium in jeder Session Sinn ergibt.
- Geprüft, ob Case Studies über die Tracks ähnlich sind. Sie sind es nicht:
  - Consulting: Geschäftsproblem
  - IB: Modell aufsetzen und erklären
  - PE: These aufstellen und begründen
  - Law: Fallbearbeitung ohne Rechnen

  Darum auch bei Case Study **eigene Kriterien pro Track**. So ist die Struktur einheitlich: jedes Format
  für jeden Track, je 4 Kriterien. Personal Fit ist für alle Tracks gleich.
- Kriterien vorerst festgelegt; **die Gruppe muss sie noch absegnen** (vielleicht hat jemand weitere Ideen).
- **Vorschlag an die Gruppe:** den Track auch auf die Session festlegen. Dann kann man sich gleichzeitig auf
  IB und Consulting vorbereiten, und die Kriterien sind pro Session eindeutig.
- Bewertung: _(selbst ergänzen)_

**Fehler / Debugging:** –

**Gelernt:** Bei Details der Geschäftslogik, hier den Kriterien für das Teilfeedback, muss ich das
Fachliche selbst genau verstehen. Die KI füllt Lücken mit Vorschlägen, die plausibel klingen, aber
unscharf oder falsch sind. Der erste Entwurf ordnete die Kriterien nur nach Track und vermischte damit
die Formate. Der nächste Vorschlag nannte Case Studies über die Tracks «weitgehend gleich» und fasste IB
und PE zusammen. Erst durch meine Rückfragen und Hinweise auf Fehler in der Logik wurde das Ergebnis gut:
Kann man sich für einzelne Formate anmelden? Sind Cases wirklich ähnlich? Bei IB baut man Modelle, bei
PE stellt man Thesen auf. Darauf hat die KI gut reagiert, die Analyse vertieft und die Vorschläge sauber
angepasst. Für mich heisst das: Fachliche Entscheidungen treffe ich selbst und prüfe jede Annahme der KI
gegen mein eigenes Verständnis, statt den ersten Vorschlag zu übernehmen.

---

## 2026-12-01: Kriterien und `validate_sub_feedback` (FR-13, Issue #36)

**Werkzeug:** Claude Code (Opus 5.5), uv, ruff
**Prompt (gekürzt):**
> Kriterien passen vorerst so. Gehe so vor wie vorgeschlagen. Klarer Hinweis im PR reicht, begründe es
> auch.

**Was zurückkam:**
- `SUB_LEVELS` («strong», «ok», «work_on») und `SUB_FEEDBACK[format][track]`: je 4 Kriterien pro Format
  und Track, mit englischen Schlüsseln. Case Study und Technical haben pro Track eigene Kriterien,
  Personal Fit ist für alle gleich.
- `validate_sub_feedback(no_show, format, track, points) -> list[str]`:
  - Ein No-Show hat kein Teilfeedback.
  - Punkte brauchen einen Track.
  - Jedes Kriterium gehört zum Format der Session und zum gewählten Track.
  - Jede Stufe ist eine der drei.

  Ob der Track einer der bewerteten Person ist, prüft die App.
- Die Funktion verlangt das **Format** als Pflichtargument. Der vorbereitete Anschluss von CS 2 (PR #39)
  übergibt es noch nicht; Hinweis und Begründung im PR.
- Tests zuerst (14 Testfunktionen, mit allen Kombinationen 40 Fälle), zuerst rot, weil die Funktion fehlte:
  - Struktur der Tabelle (jedes Format, jeder Track, je 4); Case und Technical pro Track verschieden, Fit gleich
  - jedes Kriterium in seinem Format und Track gültig
  - Kriterium eines anderen Tracks / eines anderen Formats ungültig
  - unbekannte Stufen; Punkte ohne Track; No-Show mit Teilfeedback
- Gegenprobe mit 6 eingebauten Fehlern, jeder gefunden: Format ignoriert, Track ignoriert, Kriterien nicht
  geprüft, Stufen nicht geprüft, No-Show nicht geprüft, Punkte ohne Track erlaubt.
- Ergebnis: 120 Tests im Modul, 100 % (Zeilen und Zweige); ruff grün.

**Was ich geprüft oder korrigiert habe:** _(selbst ergänzen)_

**Fehler / Debugging:** Bei der Gegenprobe meldete «Track ignoriert» zuerst den falschen Test. Ursache: Die
eingebauten Fehler «Format ignoriert» und «Track ignoriert» waren genau gleich lang, und die Datei wurde
in derselben Sekunde neu geschrieben. Python erkannte die Änderung nicht und verwendete die
zwischengespeicherte kompilierte Fassung (`__pycache__`) des vorherigen Fehlers. Mit gelöschtem Cache und
`PYTHONDONTWRITEBYTECODE=1` wiederholt: Beide Fehler werden von ihrem eigenen Test gefunden.

**Gelernt:** _(selbst ergänzen)_

---

## 2026-12-01: Code-Review vor dem Push, Zusammenspiel mit PR #39 (FR-13, Issue #36)

**Werkzeug:** Claude Code (Opus 5.5), `/code-review` (Stufe high)

**Was zurückkam:** zwei wichtige Befunde, beide zum Zusammenspiel mit dem noch offenen PR #39 von CS 2:
1. **Absturz nach dem Merge beider PRs:** Der Anschluss der App ruft `validate_sub_feedback(no_show,
   track, points)` mit drei Argumenten auf, die Funktion erwartete vier (mit Format). Jede Bewertung hätte
   einen Fehler 500 ergeben.
   → Behoben: `format` ist jetzt ein optionales Argument mit Namen (`format=`). Ohne Format prüft die
   Funktion vorerst nur, ob das Kriterium zum Track gehört; mit Format vollständig.
2. **Die neuen Kriterien lassen sich erst speichern, wenn CS 2 umstellt:** Seine vorläufige Liste in der
   App (`rules.SUB_FEEDBACK`, nur nach Track, alte Schlüssel) prüft immer zusätzlich, das Frontend hat
   dieselben Listen. → Im Modul nicht lösbar. CS 2 soll in PR #39 `SUB_FEEDBACK` aus dem Modul als
   einzige Quelle nehmen und `format=` mitgeben. Klar begründet im PR.

Dazu übernommen:
- gleicher Wortlaut wie der Platzhalter der App (sonst zwei fast gleiche Meldungen)
- robust gegen kaputte Eingaben (unbekanntes Format oder unbekannter Track als Text → Fehlermeldung
  statt Absturz; `points = None` → kein Teilfeedback)

Nicht geändert, im PR genannt: neue Funktion und Konstanten in der Schnittstelle (der Anschluss von CS 2
sucht genau diese Funktion).
- Tests zuerst (4 neue; die bestehenden Aufrufe auf `format=` umgestellt). Gegenprobe mit 8 eingebauten
  Fehlern, jeder gefunden. Ergebnis: 125 Tests im Modul, 100 %; ruff grün.

**Was ich geprüft oder korrigiert habe:** _(selbst ergänzen)_

**Fehler / Debugging:** Beim Umstellen der Testaufrufe hat ein Suchen-und-Ersetzen das Format entfernt
statt es ans Ende zu schieben. Die Datei wurde aus dem letzten Commit wiederhergestellt und die Ersetzung
mit einem Skript wiederholt, das die Argumente einzeln zerlegt.

**Gelernt:** _(selbst ergänzen)_

---

## 2026-12-01: Code-Review, zweite Runde, und PR (FR-13, Issue #36)

**Werkzeug:** Claude Code (Opus 5.5), `/code-review` (Stufe high), GitHub CLI

**Was zurückkam:**
- Die zwei wichtigen Befunde betreffen wieder die Abstimmung mit PR #39 und lassen sich nur dort lösen:
  - Die App-Liste hat andere Schlüssel; CS 2 muss `SUB_FEEDBACK` aus dem Modul übernehmen.
  - Ohne Format ist die Prüfung nur eine Übergangslösung; die App muss das Format mitgeben, danach soll
    das Argument Pflicht werden.

  Beides klar und begründet im PR.
- Übernommen:
  - Das Argument heisst `slot_format` statt `format` (`format` ist eine eingebaute Python-Funktion).
  - Format und Track als Text werden umgewandelt, unbekannte Werte ergeben eine Fehlermeldung.
  - Teilfeedback, das kein Dict ist, ergibt eine Fehlermeldung statt eines Absturzes.

  Mit 3 neuen Tests; Gegenprobe mit 4 eingebauten Fehlern, jeder gefunden.
- Ergebnis: 128 Tests im Modul, 100 %; ruff grün. Danach gepusht und PR angelegt, mit Punkten für die
  Gruppe (Kriterien absegnen, Vorschlag Track pro Session) und dem Hinweis an CS 2.

**Was ich geprüft oder korrigiert habe:** _(selbst ergänzen)_

**Fehler / Debugging:** –

**Gelernt:** _(selbst ergänzen)_

---

## 2026-12-01: Review von CS 2 zu PR #42 eingebaut (FR-13, Issue #36)

**Werkzeug:** Claude Code (Opus 5.5), uv, ruff, `/code-review` (Stufe high)
**Prompt (gekürzt):**
> vor du es umsetzt, braucht es dann überhaupt die Kriterien zum Track «Other»? … ok verstanden, ja gehe
> so vor, wie von dir vorgeschlagen, und ändere bei Other nichts

**Ausgangslage:** CS 2 findet die Kriterien pro Format und Track besser als seinen Platzhalter und
übernimmt sie in PR #39 als einzige Quelle; er bittet, #42 vor #39 zu mergen. Zwei kleine Punkte, danach
gibt er frei. Den Track pro Session will er nach den offenen PRs in der Gruppe besprechen.

**Was zurückkam:**
- **`slot_format` ist Pflicht** (Argument mit Namen, ohne Default). Auf `main` ruft noch niemand die
  Funktion auf, und CS 2 gibt das Format in #39 ohnehin mit. Die Übergangslösung ohne Format, mit der sich
  Kriterien aller Formate mischen liessen, ist weg.
- **Eigene Meldung bei unbekanntem Format oder Track** («The track or the format of this session is
  unknown.») statt der Meldung zum falschen Kriterium. **Ohne Punkte immer `[]`**, bevor Track und Format
  gelesen werden.
- Tests angepasst bzw. neu (Pflicht-Argument, eigene Meldung, ohne Punkte gültig). Gegenprobe mit 4
  eingebauten Fehlern, jeder gefunden. Ergebnis: 130 Tests im Modul, 100 %; ruff grün.
- **Code-Review vor dem Push**, 3 Kleinigkeiten übernommen (Tests zuerst, zuerst rot):
  - Nur `None` heisst «kein Teilfeedback»; ein leeres, aber falsches Format (`[]`, `""`) gibt eine
    Fehlermeldung, statt still durchzugehen.
  - Ein leerer Track `""` (Formular ohne Auswahl) zählt wie «kein Track» und blockiert keinen No-Show
    mehr.
  - Hinweis für den Einbau: `slot_format` vom gebuchten Slot, nie aus der Anfrage; die App prüft, ob der
    Track zur bewerteten Person gehört; das Teilfeedback ist privat (FR-16).

  Nicht übernommen: die Kriterientabelle schreibgeschützt machen (für dieses Projekt übertrieben). Danach
  135 Tests im Modul, 100 %.

**Was ich geprüft oder korrigiert habe:**
- Gefragt, ob es die Kriterien für «Other» überhaupt braucht. Entschieden: behalten. «Other» ist laut FR-3
  ein wählbarer Track (z. B. Corporate Finance, Tech, Marketing); ohne Kriterien bekämen Studierende mit
  nur diesem Track kein Teilfeedback, weil die Bewertungsseite nur Tracks mit Kriterien anbietet. Die
  Kriterien sind dort bewusst allgemein gehalten.
- Bewertung: _(selbst ergänzen)_

**Fehler / Debugging:** –

**Gelernt:** _(selbst ergänzen)_

## 2026-12-01: Merge-Konflikt nach dem Merge von PR #40 gelöst (FR-13, FR-15, FR-26)

**Werkzeug:** Claude Code (Opus 5.5), git, uv, ruff
**Prompt (gekürzt):**
> wenn du den Konflikt löst, dann mergst du nicht was in den main, sondern main in den Branch, oder? –
> bleiben dann alle Teile des AI-Logs erhalten? Das ist äusserst wichtig, und auch andere Files dürfen nicht
> beschädigt werden … ja, so vorgehen, aber vor dem Push kurz zeigen

**Ausgangslage:** PR #40 (Issue #29) und PR #42 (Issue #36) liefen gleichzeitig und fügten beide etwas ans
Ende derselben drei Dateien an: `domain/ratings_blacklist.py`, die Testdatei und dieses KI-Log. Nach dem
Merge von #40 meldete GitHub für #42 «CONFLICTING».

**Was zurückkam:**
- Richtung: `main` in den Branch `bwl3/sub-feedback` gemergt, `main` selbst bleibt unberührt.
- Vorher eine Vorschau ohne Änderung (`git merge-tree`): Konflikte nur in den drei Dateien, die übrigen 23
  auf `main` geänderten Dateien ohne Konflikt. Dann Sicherung (Tag und Kopien der drei Dateien in allen
  drei Ständen).
- Git hatte die Einträge beider Seiten im KI-Log ineinander verschachtelt. Da beide Seiten nur angefügt
  hatten, wurde es zusammengesetzt als gemeinsamer Teil, dann Issue #29, dann Issue #36. Im Modul und in
  den Tests an jeder Konfliktstelle beide Seiten übernommen.
- Geprüft per Skript: keine Zeile aus beiden Ständen fehlt im KI-Log und in den Tests; im Modul fehlen nur
  die 8 Zeilen der alten Zählweise, die #40 durch `_has_scores` ersetzt hat. Alle anderen Dateien gleich
  wie auf `main` oder im Branch. 823 Tests grün, Modul 151 Tests, 100 %; ruff und Hook grün.

**Was ich geprüft oder korrigiert habe:**
- Nachgefragt, in welche Richtung gemergt wird und ob das KI-Log vollständig bleibt; vor dem Push das
  Ergebnis zeigen lassen.
- Bewertung: _(selbst ergänzen)_

**Fehler / Debugging:** –

**Gelernt:** Der Konflikt entstand, weil zwei meiner PRs gleichzeitig ans Ende derselben Dateien
anfügten; nach dem ersten Merge war er beim zweiten unvermeidlich. Ihn mit KI zu lösen, ging sehr gut: Sie
hat vorher ohne Risiko gezeigt, welche Dateien betroffen sind, eine Sicherung angelegt, beide Seiten
übernommen und danach per Skript nachgewiesen, dass keine Zeile verloren ging und keine andere Datei
verändert wurde. Von Hand wäre das bei über 1000 Zeilen KI-Log mühsam und fehleranfällig gewesen; gerade
bei Merge-Konflikten ist die KI darum sehr hilfreich.

## 2026-12-01: Feedbackbogen von CS 2 geprüft, `\r` erlaubt (FR-13, Issue #36)

**Werkzeug:** Claude Code (Opus 5.5), uv, ruff
**Prompt (gekürzt):**
> die Kriterien sind gut; bei Synthesis und Case leadership bei Law Case Studies bin ich mir unsicher, aber
> ich lasse es drin; … in einer/mehreren Tabellen kompakt zusammenfassen, welche Kriterien es aktuell gibt …
> formuliere die Antwort an Lukas und behebe \r

**Ausgangslage:** CS 2 hat zwei Commits direkt auf den Branch von PR #42 gepusht (`58e79cd`, `a2d8e4e`) und das
Teilfeedback wie einen Feedbackbogen eines Mock-Interviews aufgebaut: pro Kriterium Score 1–5 und/oder Kommentar
(max. 500 Zeichen) statt «strong / ok / work_on»; Case 6 Kriterien pro Track, Technical und Personal Fit je 4, am
Ende jeder Liste Presence und Communication; Namen und Anker für 1, 3 und 5 in `SUB_CRITERIA`, die Skala in
`SUB_SCALE`; Personal Fit ohne Wahl des Tracks. Er fragt, ob das für mich als Modulverantwortlichen passt.

**Was zurückkam:**
- Die Änderung lokal geprüft: Tests grün, Modul 100 %, ruff sauber, `SUB_LEVELS` wird nirgends mehr verwendet.
- Alle Kriterien mit ihren Ankern als Tabellen aufbereitet, mit Vergleich zu meinem Vorschlag (weggefallen:
  IB `presentation` und Law `clarity`, jetzt Communication; PE `decision`, jetzt Synthesis; Fit `presence`, jetzt
  allgemeiner Eindruck).
- Gefunden: Ein Kommentar mit Windows-Zeilenumbruch (`\r\n`) wurde als Steuerzeichen abgelehnt. Test zuerst (rot),
  dann `\r` erlaubt.
- `/code-review` vor dem Push fand zwei Folgefehler dieser Korrektur: Ein einzelnes `\r` ging jetzt auch durch (es
  springt in Logs und Text-Mails an den Zeilenanfang und kann Text überschreiben), und `\r\n` zählte bei der Länge
  als zwei Zeichen. Korrigiert, Tests zuerst (rot): `\r\n` wird vor der Prüfung zu `\n`, zählt also als ein
  Zeichen; ein einzelnes `\r` bleibt verboten. Gegenprobe mit 2 eingebauten Fehlern, jeder gefunden. Die zweite
  Runde fand nur noch Doku: Im Hinweis für den Einbau steht jetzt, dass die App `\r\n` vor dem Speichern genauso
  umwandelt, sonst würde längerer Text gespeichert als geprüft.
- Antwort an CS 2 mit den Kriterien als kompakte Tabellen, damit die Gruppe sie schnell absegnen kann; PR-Beschreibung
  auf den Feedbackbogen nachgeführt.

**Was ich geprüft oder korrigiert habe:**
- Die Kriterien und Anker durchgesehen und übernommen. Unsicher bin ich, ob *Synthesis* und *Case leadership* zu
  einem juristischen Case passen; vorerst drin gelassen und als Frage an die Gruppe gestellt.
- Bewertung: _(selbst ergänzen)_

**Fehler / Debugging:** –

**Gelernt:** Gerade bei fachlichen Inhalten wie den Kriterien lohnt es sich, dass Reviewer nochmals
drüberschauen. Mein Vorschlag mit drei Stufen pro Kriterium war ein guter Anfang. CS 2 hat daraus einen
Feedbackbogen mit Score, Ankern und Kommentar gemacht, der für die bewertete Person deutlich hilfreicher ist.
Umgekehrt habe ich in seiner Änderung beim Durchsehen einen Fehler gefunden (Windows-Zeilenumbrüche wurden
abgelehnt). So verbessert man eine Idee gemeinsam Schritt für Schritt, statt dass jede Person allein eine fertige
Lösung liefert. Die offene Frage zu Law gebe ich deshalb bewusst an die Gruppe weiter.

---
---

# Issue #58: Performance als Mittelwert des Feedback-Sheets (FR-13, FR-16)

Ab hier arbeite ich an Issue #58 (von CS 1, 02.12.2026, Domain-Teil von #53), Branch
`bwl3/performance-mean`.

## 2026-12-03: Start von Issue #58, das Problem und die Entscheide

**Werkzeug:** Claude Code (Opus 5.5)
**Prompt (gekürzt):**
> ja, gehe Issue #58 mit mir durch … erkläre mir kurz, wie das öffentliche Rating aufgebaut ist; wie
> kann es dazu kommen, dass Zahlen mit Nachkommastellen eingetragen werden? … ja passt, setze es so um

**Problem:** Im Weekly vom 2.12. wurde entschieden, dass die Performance nicht mehr separat eingegeben
wird, sondern der Mittelwert der Scores im Feedback-Sheet ist (FR-13, #36). Ohne No-Show muss dafür
mindestens ein Kriterium einen Score haben. Heute verlangt `validate_rating` die Performance als ganze
Zahl 1–5, und im Sheet ist jedes Kriterium frei. CS 2 baut die App in #53 und braucht meinen Teil
vorher.

**Wie die Bewertung aufgebaut ist (zum Verständnis):**
- **Öffentliche Scores** (Punctuality, Engagement, Preparation): ganze Zahlen 1–5, angeklickt;
  `scores()` zeigt den Durchschnitt über alle erhaltenen Bewertungen. Daran ändert #58 nichts.
- **Teilfeedback** (Kriterien des Sheets): pro Kriterium ein ganzer Score 1–5 und/oder ein Kommentar.
- **Performance**: neu von `performance_of()` aus den Scores des Sheets **einer** Bewertung berechnet,
  z. B. (4 + 3 + 4 + 3) / 4 = 3.5. Darum braucht das Feld eine Dezimalzahl; eingegeben wird sie nie.

**Entscheide (BWL 3, nach den Vorschlägen von CS 1 im Issue):**
- Alle vergebenen Scores zählen gleich, auch Presence und Communication.
- Kaufmännisch auf eine Stelle gerundet (3.25 → 3.3). Python rundet mit `round` anders (3.25 → 3.2),
  darum mit `Decimal` aus der Standardbibliothek.
- `Rating.performance` wird in `domain/types.py` (CS 1) zu `float | None`; die eine Zeile ändere ich im
  PR und hebe sie für CS 1 hervor.
- Meldung ohne Score: «Give at least one point of the feedback sheet a score.»
- `validate_rating` prüft die Performance als 1.0–5.0 mit höchstens einer Nachkommastelle. Ob sie wirklich
  der Mittelwert ist, kann das Modul nicht prüfen (`Rating` kennt das Sheet nicht); die App setzt sie
  immer mit `performance_of`, nie aus der Anfrage.

**Was ich geprüft oder korrigiert habe:** _(selbst ergänzen)_

**Fehler / Debugging:** –

**Gelernt:** _(selbst ergänzen)_

## 2026-12-03: `performance_of`, Pflicht-Score mit Schalter, Performance als Dezimalzahl (FR-13, FR-16, Issue #58)

**Werkzeug:** Claude Code (Opus 5.5), uv, ruff
**Prompt (gekürzt):**
> mache einen Schalter; markiere aber Lukas dann im Issue oder PR und sag ihm explizit, dass ein Schalter
> drin ist; er kann diesen dann gerne entfernen, aber es benötigt ihn für die CI

**Ausgangslage:** Vor dem Schreiben der Tests zeigte sich: Die App ruft `validate_sub_feedback` bei jeder
Bewertung auf, und das heutige Formular sowie die API-Tests von CS 2 schicken Bewertungen ohne Sheet (die
Performance ist dort noch ein eigenes Feld). Mit dem Pflicht-Score sofort wären sie alle abgelehnt worden,
die CI dieses PRs wäre rot, und er könnte nicht vor #53 gemergt werden.

**Was zurückkam** (Tests zuerst, alle rot):
- `performance_of(points)`: Mittelwert der vergebenen Scores, kaufmännisch auf eine Stelle; ohne Score `None`.
- `validate_sub_feedback(..., require_score=False)`: Mit `require_score=True` braucht ohne No-Show mindestens
  ein Kriterium einen Score (`SUB_SCORE_REQUIRED`); nur Kommentare reichen nicht. Standardmässig aus.
- `validate_rating`: Performance 1.0–5.0 mit höchstens einer Nachkommastelle (`PERFORMANCE_INVALID`), alte
  ganze Zahlen gültig; die drei öffentlichen Scores bleiben ganze Zahlen. Fehlt die Performance, bleibt die
  alte Meldung, weil die API-Tests der App diesen Wortlaut prüfen.
- `domain/types.py` (CS 1): `performance: float | None`.
- Hinweis für den Einbau im Modulkopf: Performance immer mit `performance_of` setzen, nie aus der Anfrage;
  den Schalter in #53 einschalten.
- Gegenprobe mit 11 eingebauten Fehlern; zwei blieben zuerst unentdeckt (siehe unten), danach alle gefunden.

**Fehler / Debugging:**
- Zuerst mit `Decimal` gerundet. Ein Test der Gruppe (`tests/domain/test_types.py`) erlaubt in `domain/` nur
  bestimmte Module, `decimal` gehört nicht dazu. Statt die Liste von CS 1 zu ändern, rechnet `performance_of`
  jetzt mit ganzen Zahlen in Zehnteln: 13 / 4 → 33 → 3.3. Das ist exakt, weil alle Scores ganze Zahlen sind.
- Die Annahme «1.1 × 10 ergibt als float 11.000000000000002» war falsch: Die Gegenprobe zeigte, dass der
  exakte Vergleich für alle 41 Werte von 1.0 bis 5.0 aufgeht. Die Toleranz ist wieder entfernt; ein Test
  prüft jetzt alle 41 Werte.
- Ein Test prüfte bei fehlender Performance nur «irgendein Fehler»; jetzt prüft er die genaue Meldung.
- `/code-review` vor dem Push: Die Datenbankspalte der App ist noch eine Ganzzahl und würde 3.5 still als 4
  speichern; das ist Teil von #53, steht jetzt aber deutlich im Hinweis für den Einbau (erst die Spalte, dann
  `performance_of`, zugleich den Schalter einschalten). Übernommen: `performance_of` zählt nur gültige Scores
  und stürzt bei Text nicht ab; zwei Tests prüfen die genaue Meldung; der Test zum Schalter prüft jetzt
  wirklich, dass er nur mit Namen geht. Nicht übernommen: eine Toleranz beim Vergleich (unnötig, siehe oben)
  und eine neue Meldung für die öffentlichen Scores (bleibt für den Übergang).
- Zweite Review-Runde: Kaputte Scores still zu überspringen hätte einen falschen Mittelwert aus dem Rest
  ergeben. Jetzt gibt `performance_of` dann `None` (keine Performance), Test zuerst angepasst. Im Hinweis
  für den Einbau stehen auch Modell und Ausgabe-Schema der App, die auf float umgestellt werden müssen.

**Was ich geprüft oder korrigiert habe:**
- Entschieden: einen Schalter für den Übergang statt sofortiger Pflicht; CS 2 wird im PR ausdrücklich darauf
  hingewiesen und kann ihn in #53 entfernen.
- Bewertung: _(selbst ergänzen)_

**Gelernt:** Eine neue Regel kann richtig sein und trotzdem andere Teile kaputt machen, wenn sie zu früh
gilt. Hier verlangt das Modul neu mindestens einen Score im Feedback-Sheet, aber das Formular der App kennt
das Sheet noch nicht als Pflicht. Ohne Schalter wären alle Tests der App rot geworden, und mein PR hätte nicht
gemergt werden können. Mit dem Schalter ist die Regel schon fertig, aber noch aus; CS 2 schaltet sie ein,
sobald die App so weit ist, und kann den Schalter danach entfernen. So bleibt `main` die ganze Zeit grün.

## 2026-12-03: Review von CS 1 zu PR #64 eingebaut (FR-13, FR-16, Issue #58)

**Werkzeug:** Claude Code (Opus 5.5), uv, ruff, `/code-review` (Stufe high)
**Prompt (gekürzt):**
> prüfe zuerst, ob es neue Kommentare gibt; falls nicht, gehe so vor, aber zeig es mir vor dem Push

**Ausgangslage:** CS 1 fand mit `/code-review` (Stufe xhigh) und eigenen Gegenproben einen echten Fehler und
fünf Kleinigkeiten; Rundung, Schalter, Privatsphäre und `types.py` hat er als in Ordnung bestätigt.

**Was zurückkam** (Tests zuerst, alle rot):
1. **Absturz bei einer riesigen Zahl:** `math.isfinite` wandelt eine ganze Zahl in einen float um und gibt bei
   `10**400` einen `OverflowError`; die App antwortete mit 500 statt 422 (über die API nachgestellt und
   bestätigt). Jetzt prüft `_is_performance` zuerst den Bereich 1–5, das lehnt auch NaN und unendlich ab;
   `math` ist weg.
2. **Meldung für ganze Zahlen:** Bis #53 nimmt die App nur ganze Zahlen an. Eine ganze Zahl ausserhalb 1–5
   bekommt darum weiter die alte Meldung; die neue («…with at most one decimal») gilt nur für Dezimalzahlen.
3. **API-Test** in `tests/api/test_ratings.py`: Performance 6, 0 und `10**400` geben 422 mit der alten Meldung.
4. **`performance_of`:** Ein Eintrag, der kein dict ist, oder ein Sheet, das kein dict ist, gibt `None` statt
   eines falschen Mittelwerts oder eines Absturzes.
5. Veralteten Kommentar in `validate_rating` korrigiert.
6. `docs/test-plan.md` nachgeführt (148 Testfunktionen, #58).

Gegenprobe mit 4 eingebauten Fehlern: 3 gefunden; der vierte (float-Umwandlung vor der Bereichsprüfung) blieb
zuerst unentdeckt, weil ganze Zahlen ausserhalb 1–5 schon vorher mit der alten Meldung abgelehnt werden.
`/code-review` empfahl darum einen direkten Test von `_is_performance(10**400)`, damit die Korrektur auch
ohne diese Übergangsregel abgesichert bleibt; ergänzt, jetzt wird auch der vierte gefunden. Ausserdem ist `1e400` in Python einfach unendlich
(doppelter Testfall), ersetzt durch `1e308`.

Fehlermeldung vorher (Test über die API):
```
E       OverflowError: int too large to convert to float
domain/ratings_blacklist.py:534: OverflowError
```

Kern des Diffs:
```diff
-    if not math.isfinite(value) or not 1 <= value <= 5:
+    # the range first: it also refuses NaN, +-inf and a huge int without converting it
+    if not 1 <= value <= 5:
         return False
     return value * 10 == round(value * 10)
 ...
-    elif rating.performance is None or not all(
-        _is_score(getattr(rating, f)) for f in PUBLIC_SCORES
-    ):
+    elif (
+        rating.performance is None
+        or (isinstance(rating.performance, int) and not _is_score(rating.performance))
+        or not all(_is_score(getattr(rating, f)) for f in PUBLIC_SCORES)
+    ):
         errors.append("All four scores must be whole numbers from 1 to 5.")
```

**Was ich geprüft oder korrigiert habe:**
- Vor dem Umsetzen nach neuen Kommentaren geschaut; vor dem Push das Ergebnis zeigen lassen.
- Bewertung: _(selbst ergänzen)_

**Fehler / Debugging:** Ein Anker im Ersetzungsskript stimmte nicht mit dem Text überein; das Skript brach ab,
ohne etwas zu schreiben, und lief danach mit dem richtigen Text.

**Gelernt:** _(selbst ergänzen)_
