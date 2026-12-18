# AGENTS.md: Hausregeln für Coding-Agents in Sankt Ready

Stand: 14.12.2026, nachgeführt am 17. und 18.12.2026. **Entwurf:** von Claude Code (Opus 5.5) aus den KI-Logs (`docs/ai-log/`) und den
Review-Protokollen (`docs/reviews/`) zusammengestellt. CS 1 und CS 2 prüfen ihn vor der Abgabe.

Hier steht jede Regel, die wir einem Agent mehr als einmal sagen mussten oder die in mehreren Reviews wieder
als Befund kam. In Klammern steht die Herkunft, damit sich jede Regel nachprüfen lässt. Die Namen der Logs
sind `thierry`, `lukas`, `raphael`, `nils` und `aurel` (`docs/ai-log/<name>.md`), die Daten sind die
Überschriften der Einträge. `prN` verweist auf das Review-Protokoll in `docs/reviews/`. Zwei Regeln mussten wir
nicht wiederholen: Regel 40 kommt aus unserem Aufbau (Präsentation), Regel 41 ist ein Entscheid vom 18.12.2026.

## Projekt in Kürze

Web-App für Mock-Interviews unter HSG-Studierenden. Rollen: CS 1 (Thierry), CS 2 (Lukas), BWL 1 (Raphael,
`domain/matching.py`), BWL 2 (Nils, `domain/booking_rules.py`), BWL 3 (Aurel, `domain/ratings_blacklist.py`).

| Teil | Ordner |
|---|---|
| Fachlogik, reines Python | `domain/` |
| Backend: FastAPI, SQLAlchemy 2, Alembic, Postgres | `app/`, `migrations/` |
| Frontend: Vite, React, TypeScript, Tailwind v4, shadcn/ui | `frontend/` |
| Tests (pytest) | `tests/` |
| Doku: Plan, ADRs, Runbook, Reviews, KI-Logs | `docs/` |

```bash
git config core.hooksPath .githooks             # einmal pro Klon: ruff und alle Tests vor jedem Commit
uv run pytest                                   # alle Tests (Postgres-Tests nur mit TEST_DATABASE_URL, README)
uv run ruff check . && uv run ruff format .     # Lint und Format
uv run alembic revision --autogenerate -m "…"   # Migration nach einer Änderung an app/models/
npm --prefix frontend run lint && npm --prefix frontend run build
```

## Git, Branches, PRs

1. Arbeite pro Thema auf einem eigenen Branch `<rolle>/<thema>` (z. B. `cs1/semester-term`), abgezweigt vom
   aktuellen `main`. Committe nie direkt auf `main` und force-pushe nie. (thierry 21./22.11.; aurel 22.11.,
   28.11., 1.12.)
2. Hol `main` per Merge in deinen Branch, nicht per Rebase, damit die Review-Kommentare bleiben. Bei
   Konflikten gilt `main`. Bau nicht auf dem offenen Branch eines anderen PRs auf. (pr1 M3, pr11 B2, pr12 R2;
   thierry 8.12., 9.12., 10.12.)
3. Commits und Doku auf Deutsch mit Schweizer Schreibweise (ss statt ß), mit FR- oder Issue-Nummer. Die
   Oberfläche ist englisch, in britischer Schreibweise («practise», «programme»). (README; thierry 22.11.,
   10.12.)
4. Stage Dateien einzeln, nie mit `git add -A`. Das Repo liegt nicht in iCloud oder OneDrive. (lukas 2.12.,
   Vim-Swap-Datei mit Benutzername; aurel 1.12., 155 iCloud-Kopien; nils 24.11.)
5. Umgeh den Pre-commit-Hook nicht. `--no-verify` gibt es nur für den absichtlich roten Test-Commit bei
   «Tests zuerst». Lösch keine fremden Änderungen mit `git checkout -- <datei>`; wer etwas beiseitelegen
   will, macht einen WIP-Commit. (thierry 30.11., 1.12.; raphael 3.12.)
6. Pushe, poste und kommentiere erst, wenn der Mensch den Entwurf gesehen und freigegeben hat. (lukas
   23.11.; aurel 28.11., 3.12.)
7. Lass keine Spuren der Agent-Arbeit im Repo: keine persönliche `CLAUDE.md` (die im Repo enthält nur
   `@AGENTS.md`; Persönliches gehört in `CLAUDE.local.md` in `.git/info/exclude`), keine Anweisungen an den
   Agent in Skripten des Teams, keine lokalen Hilfsskripte wie `seed_local.py`. Der Trailer
   `Co-Authored-By` ist keine solche Spur, sondern Pflicht (Regel 41). (pr12 R3; pr4 T4, «Tell Claude to
   continue…»; thierry 23.11.)
8. Der KI-Log jeder Person liegt eingecheckt in `docs/ai-log/<name>.md`, nie in `.gitignore`. Bei einem
   Konflikt im Log bleiben beide Einträge. (pr1 M4, pr12 R4; aurel 1.12.)

## Reviews

9. Lass vor jedem PR und vor jeder erneuten Review-Anfrage `/code-review` und `/security-review` laufen, jedes
   in einer frischen Instanz und mit einem anderen Modell als dem, das den Code geschrieben hat (Code mit
   Opus 5.5, Review mit Fable 5.2). Kein Fork, der übernimmt die Sicht der Autorin oder des Autors.
   (lukas 23./24.11., 30.11.; aurel 28.11.; `docs/reviews/README.md`; Präsentation 14.12., Folie 6)
10. Leg die Befunde nummeriert vor und setz erst nach dem Entscheid des Menschen um. Sag dazu, was er von Hand
    testen soll. (thierry 22.11., 25.11. zweimal)
11. Beheb alle Review-Punkte im selben PR, auch die kleinen und die, die der Reviewer «gern als Issue danach»
    anbietet. Ausnahme: ein Punkt braucht einen Entscheid ausserhalb des PRs, z. B. Kosten auf Azure; dann
    sag es in der Antwort. (thierry 30.11., danach über 12-mal; lukas 1.12., 2.12.; nils 8.12.)
12. Lies vor jedem Push alle Reviews auf dem PR, nicht nur die Kommentare. (lukas 30.11.; pr31; aurel 3.12.)
13. Prüf jeden Befund und jede Begründung, die ein Agent liefert, am Stand von `main`, bevor du sie
    übernimmst. (pr31 «Gelernt»; lukas 2.12.)

## Tests

14. Tests zuerst: Schreib sie, lass sie rot laufen, erst dann kommt das Modul. (raphael 21.11.; nils 24.11.;
    aurel 19.11.)
15. Jeder neue Test braucht eine Gegenprobe: Mit einer absichtlich kaputten Version muss er aus dem richtigen
    Grund rot werden. Grenzen testest du von beiden Seiten. (thierry, «Gegenprobe» 65-mal, z. B. 22.11.,
    25.11., 3.12.; aurel 28.11.; nils 8.12.)
16. Mutiere nur Stellen, die genau einmal vorkommen, und auf einer Kopie der Datei. Schau nach jedem Ersetzen
    per Skript, `sed` oder Edit-Werkzeug den Diff an. (lukas 30.11., 1.12.; aurel 1.12.; thierry 22.11., 7.12.)
17. Melde nicht «grün», bevor die CI auf GitHub grün ist. Tests hängen nicht an der lokalen `.env`, an
    Zoom-Schlüsseln oder an der Plattform. (thierry 22.11. zweimal, 7.12.)
18. Miss Laufzeit als Rechenzeit gegen einen Referenzfall, nicht mit der Wanduhr. Erzwing Reihenfolgen mit
    Events oder Barrieren, nicht mit `sleep`. (thierry 1.12. zweimal, 3.12.)
19. Prüf Sperren, Reihenfolgen, Längen und Nebenläufigkeit gegen Postgres. SQLite setzt weder Sperren noch
    `String(40)` durch, und Fremdschlüssel nur mit `PRAGMA foreign_keys`. (pr2; thierry 1.12.; lukas 7.12.;
    pr33 T3)
20. Test in einer eigenen Wegwerf-Datenbank, nicht in der Entwicklungsdatenbank, und lösch die Testdaten
    danach. (thierry 1.12., 3.12., 7.12.)
21. Schau dir jede Änderung an der Oberfläche selbst im Browser an, mit mehreren Testkonten und auch bei
    375 px Breite ohne seitliches Scrollen. (thierry 23.11. zweimal, 2.12.)
22. Nach `npm install` oder `shadcn add` erzeugst du `frontend/package-lock.json` in einem `node:24`-Container
    neu und prüfst dort `npm ci`. (thierry 22.11., 23.11., «zum zweiten Mal derselbe Fehler»)

## Datenbank und Migrationen

23. Es gibt genau einen Alembic-Head; wer später mergt, hängt seine Migration an die andere an. Jede
    Migration läuft gegen ein frisches Postgres hinauf, hinunter und wieder hinauf, danach `alembic check`.
    (thierry 29.11., 7.12., 10.12.; `tests/db/test_migrations.py`)
24. Sperr mit `FOR UPDATE` nur die Buchung und lies den Slot danach neu (`populate_existing`). Sperr nie
    über einen Join. (thierry 1.12., 7.12. zweimal)

## `domain/` (Module von BWL 1–3)

25. Ein Modul in `domain/` importiert nur andere Module aus `domain/` und eine feste Liste der
    Standardbibliothek; `tests/domain/test_types.py` prüft das. (aurel 19.11., `python-dateutil`; aurel 3.12., `decimal`)
26. Leg keine eigene Kopie von `domain/types.py` an. Neue Felder sind optional und haben einen Default. Hebe
    jede Änderung an `types.py` im PR für CS 1 hervor; beschliessen muss sie die Gruppe. (pr1 M3, pr12 R2;
    aurel 3.12.)
27. Entscheide Grenzfälle und Fachregeln nicht still. Markiere sie im Code als `[assumption]`, lass sie von
    der Gruppe bestätigen und stell Abweichungen vom Issue im PR zur Entscheidung. (raphael 21.11.; nils
    24.11.; aurel 1.12.; thierry 23.11., 2.12., 10.12.)
28. Fachregeln, Konstanten und Meldungstexte stehen an genau einer Stelle. `app/` ruft das Modul in
    `domain/` auf und kopiert es nicht. (pr11 B4; pr28 T3, T8, T11; thierry 8.12., #72)
29. Bau nichts, was einer anderen Rolle gehört, und ändere fremden Code nicht still. Markier die Stelle und
    stell sie als Frage in den Plan oder den PR. (thierry 24.11., 8.12.; raphael 3.12.; lukas 25.11.)

## Zeiten

30. Speichere und vergleiche Zeiten nur als aware UTC. Bau sie in Tests mit `domain.testing.utc()` oder
    `zurich()`. Tage zählst und Zeiten zeigst du in `Europe/Zurich`. (thierry 21./22.11., 25.11. zweimal;
    pr1 M3, pr12 R6)

## Sicherheit und Datenschutz (NFR-5)

31. Secrets kommen nie in den Chat, in eine Ausgabe oder ins Repo. Der Mensch setzt sie selbst, in `.env`
    oder mit `infra/set-secrets.sh`. (thierry 22.11., 22./23.11., 10.12.)
32. Frag die Produktion nur lesend ab, und nur nach Summen und Anzahlen, nie nach Adressen. Schliess eine
    geöffnete Firewall-Regel sofort wieder. DNS, Secrets, Konten und echte Testmails nur mit OK von CS 1.
    (thierry 24.11., 5.12., 10.12.; lukas 2.12.)
33. Jede neue Mail zählt auf ein Limit. Kein Limit darf sich von Fremden aufbrauchen oder zum Aussperren
    anderer nutzen lassen; denk an die gemeinsame IP im HSG-WLAN und hinter dem Proxy. (pr3 B2, pr14, pr31,
    pr33; thierry 22.11., 25.11., 5.12.)
34. Parser für fremde Eingaben (ICS, Mails, PDFs) brauchen Grenzen pro teurer Einheit und eine Messung des
    schlimmsten Falls, nicht nur ein Limit für die Grösse. (thierry 29.11., 7.12. zweimal)
35. Prüf Länge und Zeichen nach derselben Normalisierung, mit der gespeichert wird (NFC, `\r\n`), und halt
    die Normalisierung idempotent. (aurel 1.12.; lukas 1.12., 7.12.)
36. Personendaten gehen nur an Dienste in der EU; jede Ausnahme wird dokumentiert. Bei einer neuen Ausnahme
    suchst du in Runbook, ADRs, Threat Model und Datenschutzerklärung jeden Satz mit «alle», «nur», «beide»
    oder «no tracking» und prüfst ihn. (lukas 25.11., 5.12.; thierry 5.12. zweimal, 10.12.)

## Mails

37. Brich Mailtexte mit `textwrap` bei 72 Zeichen um (`break_long_words=False`, `break_on_hyphens=False`).
    Eine Mail mit Kalender-Update bekommt den Satz `NO_ANSWER` wie `setup_changed_mail`. Alle Mails laufen
    über `session_mail.send`, damit die Limits greifen. (pr31 T1, T3; pr33 T1; lukas 2.12.; thierry 5.12.
    zweimal, 7.12.)

## Doku und Aussagen

38. Prüf jede Aussage in Doku, Kommentaren und PR-Antworten gegen Code, Quelle oder Messung, bevor du sie
    schreibst. Wörter wie «einmal», «sicher», «gedeckelt» oder «sofort» brauchen einen Beleg. (thierry: 14
    belegte Fälle, z. B. 2.12., 3.12., 9.12.; lukas 30.11., 2.12.)
39. Führ Docstrings, Kommentare, Plan, Testplan, Runbook, Threat Model, Review-Protokoll und KI-Log mit dem
    Verhalten nach, vor dem Push und vor dem PR. (thierry 23.11., 29.11., 2.12.; raphael 29.11.; aurel 1.12.)

## Wenn es hakt

40. Nach drei gescheiterten Versuchen am selben Problem hörst du auf und fragst den Menschen. Probier nicht
    weiter herum, umgeh keine Regel und triff keine Annahme still, gerade bei einem roten Hook, einem roten Test
    oder einer Lücke in den Anforderungen (Regeln 5 und 27). (Präsentation 14.12., Folien 6 und 17; thierry
    18.12.)

## Einmal gesagt, aber wichtig

- Was der Server ableiten kann, nimmst du nie vom Client (thierry 22.11.: Die Tiers liessen sich im
  Onboarding von Hand setzen).
- Kein Link in einer Mail, den die Person nicht vorher gesehen und angenommen hat (thierry 7.12., #62).
- Mail-Abläufe testest du mit einem echten HSG-Postfach (thierry 23.11.: Der Link-Scanner von Microsoft
  bestätigte Konten vorab).
- Rechnen gehört in den Code, nicht in den Prompt des CV-Modells (lukas 25.11., Semester).
- Bei einem mehrdeutigen Wunsch fragst du nach, statt zu raten (lukas 2.12.).

## Entschieden am 18.12.2026

41. Jeder Commit, an dem ein Agent mitgeschrieben hat, trägt den Trailer
    `Co-Authored-By: Claude <Modell> <noreply@anthropic.com>` mit dem Modell, das ihn geschrieben hat (bei
    uns Opus 5.5). Das gilt für alle Rollen. Merge-Commits ohne eigene Änderung brauchen
    ihn nicht; löst ein Agent Konflikte, trägt der Merge ihn.
    (thierry, lukas 18.12.; vorher lukas 25.11.: kein Hinweis auf Claude in Commits und PR-Kommentaren)

**Wo die Agents diese Datei finden:** Claude Code liest `AGENTS.md` nicht von selbst, sondern `CLAUDE.md`.
Darum enthält `CLAUDE.md` im Repo nur die eine Zeile `@AGENTS.md` (thierry, lukas 18.12.). Andere Werkzeuge lesen
`AGENTS.md` direkt.
