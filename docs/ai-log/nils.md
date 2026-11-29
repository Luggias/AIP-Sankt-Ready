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
