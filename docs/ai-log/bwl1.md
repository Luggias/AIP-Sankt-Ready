# KI-Log BWL 1 – Modul matching

Ein Eintrag pro Arbeitsschritt mit KI. Kurz halten, aber nie auslassen:
daraus entstehen die Abschnitte 2–8 und die Declaration of aids im Report.

Vorlage für einen Eintrag:

## JJJJ-MM-TT · FR-x · Tool (Modell/Version) · Modus (Chat / Inline / Agent)
**Ziel:** Was sollte passieren?
**Prompt:** (Auszug oder ganz)
**Ergebnis:** Was kam zurück?
**Geprüft wie:** Plan gelesen? Diff gelesen? Tests gelaufen?
**Korrektur:** Was war falsch, was habe ich geändert, warum?
**Diff / Fehlermeldung:** (Ausschnitt)
**Gelernt:**

---

## 2026-11-21 · Setup · Claude (Chat auf claude.ai) · Chat
**Ziel:** Arbeitsumgebung für mein Modul einrichten.
**Ergebnis:** Branch bwl1-matching, virtuelle Umgebung mit pytest 9.2.0 und
pytest-cov 7.1.0. Claude hat das Gerüst angelegt: .gitignore, pytest.ini,
domain/types.py (Entwurf aus Arbeitsaufteilung 5.1), domain/matching.py
(nur Schnittstelle aus 5.2, ohne Logik), diese Log-Datei.
**Geprüft wie:** Opened the generated files in the Explorer. Compared
domain/types.py with Section 5.1 of the work plan (Track, Format, Profile and
Slot match). Checked in matching.py that find_partners is still empty
(NotImplementedError); I will build the logic myself. Used git status to make
sure .venv is not uploaded.
**Gelernt:** A new branch exists only locally and appears on GitHub only after
git push. The virtual environment (.venv) has to be activated in every new
terminal with "source .venv/bin/activate", and VS Code has to select it as the
interpreter, otherwise it shows "Invalid Python interpreter".
