# KI-Log: Nils (BWL 2)

Vorlage: `_template.md`. Modul: `domain/booking_rules.py` (FR-7 Prüfung, FR-10, FR-12, Teil von FR-29),
PR #11, Branch `bwl2/booking-rules`.

---

## 2026-11-24: Modul `booking_rules`, tests first (FR-7, FR-10, FR-12)

**Werkzeug:** Claude Code in VS Code, Agent-Modus
**Prompt (gekürzt):**
> «mache mir die aufgabe bwl2. führe mich schritt für schritt durch muss das dann auch auf github
> hochladen. aber nichts pushen. zudem soll das alles auf einem separaten branch liegen.»

**Was zurückkam:**
- Der Agent hat sich zuerst das Repo angeschaut. Mein lokaler Klon stand auf dem Branch
  `feature/ratings-blacklist` (BWL 3). Der Agent hat deshalb nicht dort weitergebaut, sondern einen
  neuen Branch `bwl2/booking-rules` von `origin/main` erstellt.
- Er hat den automatisch gesetzten Upstream `origin/main` wieder entfernt, damit ein nacktes `git push`
  nicht auf `main` landen kann.
- **Tests zuerst:** `tests/domain/test_booking_rules.py` mit 15 Tests (B-1 bis B-4 aus der Aufteilung
  plus Grenzfälle). Erster Lauf: **15 failed** (`NotImplementedError`), so wie es sein soll.
- Danach die drei Funktionen in `domain/booking_rules.py`, mit den Fristen als Konstanten
  (`LATE_CANCELLATION`, `SETUP_REMIND`, `SETUP_CANCEL`). Zweiter Lauf: 15/15 grün.
- Commit `99f3ff8` «FR-7, FR-10, FR-12: booking rules (bookability, late cancellation points, setup
  deadlines)». Alle 142 Tests im Repo grün, `booking_rules.py` 100 % Coverage, gesamt 90,38 % (Minimum 85 %).

**Grenzfälle, die der Agent festgelegt hat und die ich der Gruppe zur Bestätigung gegeben habe:**
- Absage **genau** 24 h vor dem Start: 0 Punkte, weil FR-10 «less than 24 hours» sagt.
- Genau 48 h vorher gilt schon REMIND, genau 24 h vorher schon CANCEL («from … before»).
- Absage nach dem Start zählt als späte Absage (1 Punkt).
- Nur die Zustimmung von Slot-Besitzer und buchender Person zählt, nicht die einer dritten Person.

**Fehler / Debugging:**
- `uv` war nicht installiert (`command not found: uv`). Der Agent hat es über `pip install --user`
  installiert (Python 3.9 von macOS). Das ging, landete aber in einem Ordner, der nicht im PATH war.
- Ruff hat einen Docstring bemängelt, der mit vier Anführungszeichen anfing
  (`""""From 48 h / 24 h before" …`): Der Text begann selbst mit einem Anführungszeichen. Der Agent hat
  den Satz umgestellt.
- **Ordner verschwunden:** Beim Prompt «mach den pull request» existierte der Repo-Ordner in OneDrive
  nicht mehr (verschoben). Der Commit war nur lokal, also wäre die Arbeit fast weg gewesen. Ich habe dem
  Agent den neuen Pfad gegeben, dort lag der Commit noch.
- Die GitHub-CLI `gh` fehlte, darum konnte der Agent den PR nicht selbst anlegen. Er hat den Branch mit
  `git push` hochgeladen und mir einen Link gebaut, der Titel und Beschreibung des PRs schon ausfüllt.
  Daraus wurde PR #11.

**Gelernt:**
- Tests zuerst lohnt sich: Die roten Tests haben gezeigt, dass sie wirklich etwas prüfen.
- Bei Fristen steckt die Arbeit in den Grenzwerten («less than», «from … before»), nicht im Code. Der
  Agent hat sie entschieden; bestätigen musste sie die Gruppe.
- Ein Git-Repo gehört nicht in einen OneDrive-Ordner, und ein Commit, der nur lokal liegt, ist nicht
  gesichert.

---

## 2026-11-26: Einrichtung neu, ausserhalb von OneDrive

**Werkzeug:** Claude Code (Desktop-App), Modell Claude Opus 5.5
**Prompt (gekürzt):**
> «Ich möchte mein github verbinden und an einem repo arbeiten. führe mich step by step durch»

**Was zurückkam:**
- Anmeldung mit der GitHub-CLI (`gh auth login --web`), das habe ich selbst im Browser bestätigt.
- Repo neu geklont nach `~/Documents/GitHub/AIP-Sankt-Ready`, also nicht mehr in OneDrive.
- `uv` mit dem offiziellen Installer neu installiert, `uv sync`, Pre-Commit-Hook aktiviert
  (`git config core.hooksPath .githooks`). Testlauf: 264 passed, 7 skipped (Postgres).

**Fehler / Debugging:**
- Der Agent wollte `~/.local/bin` selbst in meine `~/.zshrc` eintragen. Das hat der Auto-Modus
  blockiert, weil es eine Datei ausserhalb des Projekts ist. Ich habe die Zeile selbst eingetragen.
- Warum das wichtig war: Der Pre-Commit-Hook **überspringt alle Prüfungen ohne Fehlermeldung**, wenn
  er `uv` nicht findet (`pre-commit: uv not found, skipping checks`). Ohne PATH wären meine Commits
  also ungeprüft durchgegangen.

**Gelernt:** Ein Prüfschritt, der still übersprungen wird, ist gefährlicher als einer, der fehlschlägt.

---

## 2026-11-26: Review von CS 1 eingearbeitet (PR #11, FR-12)

**Werkzeug:** Claude Code (Desktop-App), Modell Claude Opus 5.5
**Prompt (gekürzt):** Nachricht von CS 1 aus dem Gruppenchat eingefügt: Feedback auf dem PR einarbeiten,
pushen, Lukas und Thierry als Reviewer eintragen und die Review neu anfordern. Dazu: «Das will ich machen.»

**Ausgangslage (Review von CS 1 auf PR #11):** Approved, aber nicht mergebar.
1. Konflikt mit `main`: In Session 2 wurde der Docstring von `setup_status` geändert.
2. `domain/types.py` hatte neue Pflichtfelder (`Slot.format`, `Booking.booked_at`). Dadurch wären alle
   meine Tests mit `TypeError` abgebrochen.
3. Neue Regel aus Session 2: Wird weniger als 24 h vor dem Start gebucht, gilt die Frist von FR-12 nicht.

**Was zurückkam:**
- `origin/main` in den Branch gemergt (44 Commits). Zwei Konflikte gelöst:
  - `domain/booking_rules.py`: Docstring von `main` übernommen und mit meinem zusammengeführt, meine
    Implementierung behalten.
  - `docs/test-plan.md`: meine Zeile und die neue Zeile von CS 1 (Stornieren in der App) beide behalten.
- Testhelfer angepasst: `make_slot(format=Format.TECHNICAL)`, `make_booking(booked_at=…)`.
- Neue Regel in `setup_status`, nach der CONFIRMED-Prüfung und vor CANCEL und REMIND:
  ```python
  if booking.booked_at > booking.slot.start - SETUP_CANCEL:
      return SetupStatus.PENDING  # short-notice booking: no deadline (Session 2)
  ```
- 3 neue Tests: gebucht 5 h vorher → PENDING; gebucht **genau** 24 h vorher → Frist gilt (CANCEL);
  kurzfristig gebucht, beide stimmen zu → CONFIRMED.
- Commit `c304e61` «FR-12: merge main, adapt tests to new types, no deadline for short-notice bookings».
  18 Modultests, 282 Tests gesamt grün, Coverage 92,5 % (Modul 100 %). Gepusht, Review von Thierry und
  Lukas neu angefordert.

**Gelernt:**
- Mein Modul hängt an `types.py`, die CS 1 verwaltet. Als sich die Typen geändert haben, wäre mein PR
  kaputt gewesen, obwohl ich nichts geändert hatte. Früher `main` in den Branch mergen hätte das sofort
  gezeigt.
- Ein «Approved» heisst nicht «fertig»: Der PR muss auch zum aktuellen `main` passen.

---

## 2026-12-03: Absage mit Zustimmung beider und `can_move` (#57, PR #63)

**Werkzeug:** Claude Code (Desktop-App), Modell Claude Opus 5.5
**Prompt (gekürzt):**
> «Wurde mir was neu zugewiesen auf Github?» Danach, zum Issue #57 von CS 1: «Ja, loslegen»

**Was zurückkam:**
- Der Agent hat das Issue gelesen und einen neuen Branch `bwl2/cancel-move` von `main` vorgeschlagen
  statt des gemergten `bwl2/booking-rules` (ein Branch pro Feature).
- **Tests zuerst:** 13 neue Tests. Erster Lauf rot (`ImportError`, `can_move` gab es noch nicht),
  danach 31/31 grün.
- `cancellation_points(..., *, agreed_by_both=False)`: keyword-only mit Standard `False`, damit die
  bestehenden Aufrufe in der App gleich bleiben.
- `can_move(booking, new_start, suspended, now)`: nur vor dem Beginn, in die Zukunft, auf eine andere
  Zeit, ohne gesperrte Person.
- Commit `e088cf7`, PR #63 mit CS 1 und CS 2 als Reviewer. Zwei Grenzfälle offen zur Bestätigung
  genannt: genau beim Beginn kein Verschieben mehr; `now` selbst ist keine Zukunft.

**Fehler / Debugging:**
- Die ganze Test-Suite hing minutenlang, und eine Datei liess sich nicht lesen («Operation timed
  out»). Ursache: Der Ordner `Documents` wird mit iCloud synchronisiert, und iCloud hatte über 6800
  Dateien des Repos ausgelagert, auch in `.git` und `.venv`. In `.git` lag schon ein Duplikat
  «origin/main 2». Lösung: Repo frisch nach `~/Developer` geklont (ohne Cloud-Sync), die Änderungen
  als Patch übernommen statt Dateien zu kopieren, weil `main` inzwischen weiter war.

**Gelernt:** Ein Git-Repo gehört in einen Ordner ohne Cloud-Sync, auch nicht nach `Documents`. Nach
OneDrive war das schon das zweite Mal.

---

## 2026-12-08: Review von CS 1 und CS 2 eingearbeitet (PR #63, FR-10, FR-12, #57)

**Werkzeug:** Claude Code (Desktop-App), Modell Claude Opus 5.5
**Prompt (gekürzt):** «gibt es sachen die erledigt werden müssen?», danach: «mach einfach das was
Luggias und Thierry verlangen.»

**Ausgangslage:** CS 2 hatte «Request changes» gesetzt. Hauptpunkt beider Reviews: `can_move` erlaubt
ein Verschieben auf weniger als 24 h vor Beginn, aber `setup_status` rechnet die Frist von FR-12
weiter ab `booked_at`. Eine eben verschobene Session wäre sofort `CANCEL` gewesen. Dazu: Grenzen von
`can_move` nur von der `False`-Seite getestet (CS 1 zeigte zwei Mutationen, die alle Tests überlebten),
ein Docstring, der nach `agreed_by_both` nicht mehr stimmte, und ein fehlender KI-Log-Eintrag.

**Was zurückkam:**
- `main` gemergt (113 Commits, inkl. #61 von CS 1 mit dem Verschieben in der App).
- **Tests zuerst:** 10 neue Tests, erster Lauf 29 rot (`Booking` kannte `moved_at` nicht).
- `domain/types.py`: `Booking.moved_at: datetime | None = None`, optional, damit bestehender Code
  unverändert läuft. Die App setzt es beim Annehmen einer neuen Zeit (CS 1).
- `setup_status`: Die Frist entscheidet der spätere von `booked_at` und `moved_at`. Verschoben auf
  weniger als 24 h vor dem neuen Beginn: keine Frist. Genau 24 h: Frist gilt, wie bei der Buchung.
- Grenztests von der `True`-Seite: 1 Minute vor Beginn noch verschiebbar; neuer Beginn in 1 und in
  15 Minuten erlaubt (die 15 Minuten Mindestvorlauf prüft die App).
- Docstrings: «late as well, unless both agreed»; in `can_move`, dass die App den Mindestvorlauf, die
  90 Tage, Überschneidungen und eine aktive Buchung prüft. Dazu ein Test: Absage mit Zustimmung
  beider nach dem Beginn gibt 0.

**Fehler / Debugging:** Der Pre-Commit-Hook verlangt seit Kurzem `frontend/node_modules`. `npm ci`
scheiterte mit `EACCES` im npm-Cache unter `~/.npm` (Dateien mit falschem Besitzer, vermutlich von einer
früheren Installation mit `sudo`). Lösung ohne Eingriff ins System: `npm ci --cache <eigener Ordner>`.

**Gelernt:**
- Reviewer mit Mutationstests finden, was meine Tests nicht prüfen: Eine Grenze muss von beiden
  Seiten getestet sein, nicht nur dort, wo `False` herauskommt.
- Eine Frage, die ich im Issue nur «für einen späteren PR» beantwortet hatte, gehörte in diesen PR:
  `can_move` und `setup_status` hätten sonst gemeinsam einen Fehler ergeben.
