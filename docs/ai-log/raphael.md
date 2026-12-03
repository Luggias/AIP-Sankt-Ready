# KI-Log: Raphael (BWL 1)

Vorlage: `_template.md`. Modul `domain/matching.py` (FR-5, FR-6, Teil FR-29), PR #1.
Werkzeuge: Claude Code in VS Code (Opus 5.5) zum Bauen, im Agent-Modus mit Plan zuerst und
jeder Änderung einzeln freigegeben; Claude im Chat (Opus 5.5) für Tests, Review der Pläne und Diffs.

---

## 2026-11-21: Tests vor dem Code (FR-5, FR-6, FR-29)

**Werkzeug:** Claude (Chat)
**Prompt (gekürzt):**
> Schritt für Schritt die Tests für mein Modul schreiben, vor dem Code.

**Was zurückkam:** `tests/test_matching.py`, zuerst M-1 bis M-3 aus der Arbeitsaufteilung, dann
M-4 bis M-14 (Grenzfälle, Sortierung, gesperrte Studierende, optionale Filter). Alle rot
(`NotImplementedError`), wie beim Test-zuerst-Vorgehen erwartet.

**Was ich geprüft oder korrigiert habe:**
- Jeden erwarteten Wert mit dem FR verglichen, nicht mit dem Code.
- FR-5/FR-6 lassen vier Fragen offen; selbst entschieden: Slot zählt nur echt nach «jetzt»;
  Sortierung nach frühestem freiem Slot; Semester «dieses oder höher»; GPA «diese Kategorie
  oder besser». Die KI hatte zuerst «genau dieses Semester» und «genau diese Kategorie» angenommen.

**Gelernt:** Tests vor dem Code decken Lücken in den Anforderungen auf. Ohne Entscheid hätte der
Agent «genau» oder «mindestens» stillschweigend selbst gewählt.

---

## 2026-11-21: Vager Prompt als Experiment, dann Bau (FR-5, FR-6)

**Werkzeug:** Claude Code (Opus 5.5)
**Prompt (gekürzt):**
> «Implement the find_partners function. Do not edit any files yet, only describe your plan.»

**Was zurückkam:** Ein Plan, der alle Entscheide befolgte, weil sie schon im Docstring und in den
Tests standen. Der Plan zeigte zudem eine Lücke in unseren Tests: Bei gleichem frühestem Slot war
die Reihenfolge nur zufällig richtig (Eingabereihenfolge).

**Was ich geprüft oder korrigiert habe:**
- Gleichstand entschieden: zuerst Scores, dann `student_id`. Danach mit präzisem Prompt gebaut
  (Rolle, Aufgabe, Regeln, Plan zuerst, «19 passed» als Check).
- Im Plan stand der Sortierschlüssel als `-score or 0`, was ohne Score abstürzen würde; im Diff
  geprüft: der Code rechnet das Minus nur, wenn ein Score da ist.

**Gelernt:** Der vage Prompt funktionierte nur, weil die Präzision schon im Repo lag. Ein Plan in
Worten kann mehrdeutig sein, wo der Code es nicht ist: geprüft wird der Diff.

---

## 2026-11-21: Fehler der KI beim «Reliability Score» (FR-5, FR-15)

**Werkzeug:** Claude (Chat), dann Claude Code
**Prompt (gekürzt):**
> «Meinst du mit Reliability Score die Blacklist-Punkte oder einen separaten Score?»

**Was zurückkam:** Die KI hatte die Schnittstelle auf den veralteten Wortlaut von FR-5 gebaut (eine
Zahl pro Person). Seit FR-13/FR-15 gibt es drei Scores, und BWL 3 liefert sie als Dict. Alle Tests
waren grün, weil sie auf derselben falschen Annahme beruhten.

**Was ich geprüft oder korrigiert habe:**
- Entschieden: Die Suche zeigt alle drei Scores; Gleichstand nach ihrem Durchschnitt.
- Derselbe Prompt an Claude Code ergab drei verschiedene Pläne; einen (Durchschnitt über alle
  Werte des Dict statt über die drei Scores) habe ich abgelehnt, obwohl er alle Tests bestanden
  hätte. Neuer Test M-20 prüft, dass bei Gleichstand der Durchschnitt entscheidet und nicht ein
  einzelner Score (z. B. nur Pünktlichkeit); die abgelehnte Regel «alle Werte des Dict» fängt er
  nicht, weil er nur die drei Schlüssel nutzt. Genau diese Regel gilt seit dem 27.11. (siehe dort).
- Korrektur 29.11. nach Hinweis von CS 1 im Review: Hier stand zuerst fälschlich, M-20 fange den
  abgelehnten Plan.

**Fehler / Debugging:** Grüne Tests und falscher Code zugleich: Tests prüfen nur, was sie annehmen.

**Gelernt:** KI-Ausgaben sind nicht reproduzierbar; jeder Plan muss neu gelesen werden.

---

## 2026-11-21: Coverage und Mutationstest

**Werkzeug:** pytest-cov, Claude (Chat)

**Was zurückkam:** Branch-Coverage `matching.py` 100 %. Mutationstest: 20 von 20 absichtlich
eingebauten Fehlern wurden von mindestens einem Test erkannt. Einen Mutanten (`>` zu `>=`) habe ich
selbst eingebaut: M-4 schlug fehl, `git restore` stellte den Code wieder her.

**Was ich geprüft oder korrigiert habe:**
- Nach der Änderung der Scores hatte die KI vergessen, Coverage und Mutationstest zu wiederholen;
  ich habe es bemerkt und neu messen lassen.

**Gelernt:** 100 % Coverage heisst nur «jede Zeile lief», nicht «ein Fehler würde auffallen».
Messwerte gehören zu einer Codeversion und müssen nach jeder Änderung wiederholt werden.

---

## 2026-11-27: Review von CS 1 eingearbeitet, `main` gemergt (FR-5, FR-6, FR-15)

**Werkzeug:** Claude Code (Opus 5.5), Review der Pläne und Diffs mit Claude (Chat)
**Prompt (gekürzt):**
> origin/main in den Branch mergen, bei Konflikten gilt `main`; `find_partners` an `main` anpassen
> (Format am Slot, mehrere Sprachen und Studiengänge, Firma über `firm_key`, `_average` ohne
> `KeyError`); `pytest.ini` löschen; Tests nach `tests/domain/` verschieben und anpassen;
> Plan zuerst, nichts committen.

**Was zurückkam:** Merge mit Schnittstelle von `main`, Implementierung analog zur Ersatzlogik in
`app/services/rules.py`, Tests angepasst plus M-21 (anderes Format zählt nicht), M-22 (Firma,
Schreibvarianten), M-23 (unvollständige Scores). 23 Tests grün, Coverage 100 %, Ruff sauber.

**Was ich geprüft oder korrigiert habe:**
- Diff abgelehnt: `firm_key` wurde benutzt, aber nicht importiert. Ohne Firmenfilter wäre alles
  gelaufen, mit Firmenfilter wäre die Suche mit `NameError` abgestürzt.
- Ruff in die `.venv` installieren lassen, weil die CI Stil und Formatierung prüft; SIM103 wurde
  von Hand umgeschrieben (automatische Korrektur von Ruff als «unsafe» markiert).
- Geprüft, dass `types.py`, `app/`, `pyproject.toml` und alle anderen Tests identisch mit `main` sind.
- Agent hörte nach `matching.py` auf, obwohl die Tests noch nicht angepasst waren; nachgefragt.

**Fehler / Debugging:** `TypeError: Criteria.__init__() got an unexpected keyword argument` beim
Sammeln der Tests: die Testdatei war noch auf der alten Schnittstelle.

**Offene Frage an CS 1:** Laut Review findet «mck» McKinsey. Über `firm_key` allein stimmt das nicht
(`firm_key("mck")` = `mck`); läuft das über die Aliase in der App?

**Gelernt:** Ein richtiger Plan garantiert keinen richtigen Code: Der Plan nannte den Import, der
Diff hatte ihn nicht.

---

## 2026-11-27: CI rot, Scores wie die Ersatzlogik (FR-15)

**Werkzeug:** GitHub Actions (CI), Claude Code (Opus 5.5), Claude (Chat)
**Prompt (gekürzt):**
> Der Test `test_fr15_scores_order…` in `tests/api/test_search.py` übergibt Scores mit den Schlüsseln
> «a» und «b» und erwartet den Durchschnitt über alle Werte wie `rules.py`. `_average` gleich machen,
> keinen Test ändern.

**Was zurückkam:** `_average` rechnet jetzt `sum(s.values()) / len(s)`, `None` oder leeres Dict =
keine Scores; `_SCORE_KEYS` entfernt. Commit `6124fbd`.

**Was ich geprüft oder korrigiert habe:**
- CI-Log gelesen: `assert [2, 3, 4, 5] == [5, 3, 2, 4]`, 1 failed, 293 passed. Ursache: Mein Code
  zählte nur die drei FR-15-Schlüssel, der Test von CS 1 nutzt andere Namen und erwartet den
  Durchschnitt über alle Werte.
- Entschieden, der Vorgabe von CS 1 zu folgen (Verhalten wie `rules.py`). Im Betrieb liefert
  `ratings_blacklist.scores()` genau die drei Werte, das Ergebnis ist also gleich.
- Nachgerechnet, dass M-15 bis M-23 mit der neuen Regel unverändert grün bleiben.

**Fehler / Debugging:** Lokal 23 von 23 grün, in der CI rot: Erst seit mein Modul keinen
`NotImplementedError` mehr wirft, prüfen die API-Tests von CS 1 meinen Code statt der Ersatzlogik.

**Gelernt:** Eigene grüne Tests reichen nicht; erst die ganze Testsuite der Gruppe zeigt, ob zwei
Module dasselbe unter einer Regel verstehen. Eine Regel, die ich am 21.11. bewusst strenger gemacht
hatte, widersprach der Vorgabe der Gruppe.

---

## 2026-11-29: Zweite Review-Runde (CS 1 freigegeben, CS 2)

**Werkzeug:** Claude Code (Opus 5.5), Claude (Chat)
**Prompt (gekürzt):**
> Seit `6124fbd` mittelt `_average` über alle Werte des Dict. Drei Kommentare beschreiben noch die
> alte Regel; nur diese Texte ändern, keinen Code.

**Was zurückkam:** Docstring von `find_partners`, Abschnittstitel der Tests und Kommentar zu M-23
angepasst. Commit `0cb649e`, nur Text, keine Logik.

**Was ich geprüft oder korrigiert habe:**
- Im Plan zwei Formulierungen geändert: keine doppelten Klammern; «None oder leeres Dict = keine
  Scores» statt «none present», das zur neuen Regel nicht mehr passte.
- Geprüft, dass der Commit nur Kommentare und den Docstring ändert.
- Eintrag vom 21.11. in diesem Log korrigiert: Dort stand, M-20 fange den abgelehnten Plan. Das war
  falsch und kam aus dem Entwurf von Claude (Chat); CS 1 hat es im Review gefunden.
- PR-Beschreibung auf den aktuellen Stand gebracht (23 Tests, Regeln, Verlauf).

**Fehler / Debugging:** Keiner im Code. Die Frage zu «mck» ist geklärt: Die App normalisiert
Firmennamen mit `normalize_firm()`, bevor sie mein Modul aufruft.

**Gelernt:** Dokumentation veraltet, wenn sich der Code ändert: Nach dem Regelwechsel am 27.11.
beschrieben Docstring, Testkommentare und sogar mein KI-Log noch die alte Regel. Reviewer, die Code
und Log zusammen lesen, finden solche Widersprüche; grüne Tests finden sie nicht.

---

## 2026-12-03: Track und Sprachen pro Slot (#56, FR-5)

**Werkzeug:** Claude Code (Opus 5.5), Claude (Chat)
**Prompt (gekürzt):**
> Issue #56: `Slot` bekommt `track` und `languages` mit Standardwerten; `find_partners` prüft beide
> am Slot, pro Feld mit Rückfall auf das Profil für alte Slots; die Prüfung am Profil fällt weg.
> Plan zuerst, keinen Test ändern, nichts committen.

**Was zurückkam:** Neue Hilfsfunktion `_slot_fits`, `_meets_criteria` ohne Track und Sprachen,
zwei Felder in `domain/types.py`. 29 Tests grün, Coverage von `matching.py` 100 %, Ruff sauber,
ganze Testsuite 993 passed, 31 skipped (Datenbanktests ohne `TEST_DATABASE_URL`).

**Was ich geprüft oder korrigiert habe:**
- Vor dem Code im Issue nachgefragt, was gilt, wenn bei einem alten Slot nur eines der beiden
  Felder gesetzt ist; die Rückfallregel gilt pro Feld.
- Tests zuerst (M-24 bis M-29), rot committet (`f28b943`). Der Pre-Commit-Hook lässt rote Tests
  nicht durch, darum dieser eine Commit mit `--no-verify`. Er wurde nicht allein gepusht, ist aber
  Teil von PR #65 (korrigiert nach dem Review von CS 1; hier stand zuerst «nicht gepusht»).
- Ersten Diff von `types.py` abgelehnt: Kommentar 105 Zeichen statt höchstens 100 (Ruff E501).
- Mutationstest auf die neue Logik: 8 von 8 eingebauten Fehlern erkannt.

**Fehler / Debugging:** `python -m pytest` fand pytest nicht: `.venv` war im neuen Terminal nicht
aktiviert (`source .venv/bin/activate`).

**Hinweis an CS 1:** `app/repositories.py` (`to_domain_slot`) übergibt Track und Sprachen aus der
Datenbank noch nicht an `Slot`. Ohne diese Zuordnung gelten alle Slots aus der Datenbank als alt,
sobald der Übergangsfilter in `rules.py` wegfällt. Gefunden vom Agent, nicht von mir geändert.

**Gelernt:** Der Agent hat eine Lücke ausserhalb seiner Aufgabe gemeldet statt fremden Code zu
ändern; die Grenze im Prompt hat gewirkt.
