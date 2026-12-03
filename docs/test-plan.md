# Testplan

Stand: 23.11.2026 · Verantwortlich: CS 2 (Lukas) · Grundlage für Abschnitt 5 der Reports (Tabelle 5)

Regel: **Der erwartete Wert kommt aus der FR/NFR, nicht aus dem, was der Code zurückgibt.**
Jeder Test nennt seine FR/NFR im Namen (`test_fr24_…`) oder im Docstring.

## So laufen die Tests

| Was | Befehl | Wann |
|---|---|---|
| Regression vor jedem Commit und Merge | `.githooks/pre-commit` (und `pre-merge-commit`): ruff und `pytest -x -q` auf dem **gestagten** Stand; bei Dateien unter `frontend/` auch oxlint und `tsc -b`; ohne `uv`, `node` oder `node_modules` bricht er ab, statt zu überspringen (Review PR #11); bei einem Merge zählen nur die eigenen Frontend-Dateien (Vergleich mit `MERGE_HEAD`, Review PR #20) | automatisch nach `git config core.hooksPath .githooks` |
| Alles mit Coverage | `uv run pytest --cov` | lokal vor dem PR; in der CI bei jedem PR |
| Auch gegen Postgres | `TEST_DATABASE_URL=postgresql+psycopg://sanktready:sanktready@localhost:5433/sanktready uv run pytest` | lokal mit `docker compose up -d`; in der CI immer |
| Nur ein Modul | `uv run pytest tests/domain/test_firms.py -v` | beim Bauen eines Moduls |

**Coverage:** Branch-Coverage für `app/` und `domain/`, Mindestwert in `pyproject.toml`
(`fail_under`, 23.11.2026: 85 %, gemessen 88 %). Die CI bricht darunter ab. Mehr Coverage ist kein
Beweis für Korrektheit; massgebend ist, dass jede FR einen Test hat (Tabelle unten).
**Massgebend ist die Zahl der CI.** Lokal fehlen ohne `TEST_DATABASE_URL` die Postgres-Tests, die
Coverage misst dort also etwas tiefer (Review PR #6, CS 1). Mit #5 und #8 lag sie laut CS 1 bei 93 %.

## Ebenen

| Ebene | Ordner | Datenbank | Beispiele |
|---|---|---|---|
| Unit (Fachlogik) | `tests/domain/` | keine | Module von BWL 1–3, `firms`, `programmes` |
| API / Integration | `tests/api/` | SQLite im Speicher | Registrierung, Login, NFR-1 |
| Schema | `tests/db/` | SQLite **und** Postgres | NFR-3 (Unique Index), NFR-4, CHECKs |
| System (live) | manuell, Protokoll in `docs/reviews/` | Azure | NFR-7 Lasttest, NFR-8 Mail-Zeitstempel |

## Abdeckung nach FR/NFR

✅ Test vorhanden · ⏳ Funktion noch nicht gebaut · ❗ Funktion gebaut, Test fehlt

| FR/NFR | Owner | Tests | Stand |
|---|---|---|---|
| FR-1 | CS 1 | `test_fr1_registration_needs_an_hsg_student_address`, `test_fr1_address_is_case_insensitive…` | ✅ |
| FR-2 | CS 1 | `test_fr2_no_account_before_the_link_is_clicked` | ✅ |
| FR-3, 3a | CS 2 | `test_fr3_name_must_be_a_full_name`, `test_fr3_programme_must_come_from_the_hsg_list`, `test_profile_is_validated`; Bearbeiten: `tests/api/test_profile.py` (14 Tests: alle Felder, Tiers vom Server, gleiche Regeln wie bei der Registrierung, nur das eigene Profil); Profilseite und CV-Vorschläge im Browser geprüft | ✅ |
| FR-3b | CS 2 | `test_fr3b_tiers_come_from_the_internship_firms`, `test_fr3b_tier_counts_cannot_be_typed_in`, `tests/domain/test_firms.py` | ✅ |
| FR-4 | CS 1 | `tests/api/test_slots_bookings.py`, `test_fr4_*` (10 Tests): veröffentlichen und eigene Liste, Dauer je Format, genau ein Format, laufende Slots, Regeln für Beginn und Dauer, Zeit ohne Zeitzone abgelehnt, keine Überschneidung, löschen nur frei und nur durch die Besitzerin | ✅ |
| FR-5, 6 | BWL 1 | `tests/domain/test_matching.py`, M-1 bis M-31: Suche, Filter und Sortierung (PR #1); #56 (PR #65): Track und Sprachen pro Slot, Rückfall pro Feld für alte Slots, der Slot entscheidet auch ohne Eintrag im Profil | ✅ |
| FR-7, 10, 12, Teil 29 | BWL 2 | B-1 bis B-4 und Grenzfälle, `tests/domain/test_booking_rules.py` (18 Tests, inkl. kurzfristige Buchung aus Session 2) | ✅ |
| FR-10 (Stornieren in der App) | CS 1 | `tests/api/test_cancel.py`: Punkt weniger als 24 h vorher, genau 24 h gratis, nach dem Beginn 409, Slot frei bzw. zurückgezogen, Mail und eigene Mail-Limits; `tests/db/test_nfr3_concurrency.py`: gleichzeitiges Stornieren durch beide auf Postgres | ✅ |
| FR-11 (Videocall, Erweiterung, ADR-0006) | CS 1 | `tests/api/test_call.py` (20 Tests): Call als vollständiges Setup, nur online und ohne Link, ohne Zoom-Keys nicht angeboten; «Join» (`call_available`) nur mit Videocall, Zoom-Keys und ohne Sperre; höchstens 60 Tokens pro Person und Stunde; Token nur für die zwei Teilnehmenden einer aktiven Buchung, im Zeitfenster (10 min vorher bis 30 min nach dem Ende, Grenzen getestet), nicht gesperrt (FR-28); Host ist die Besitzerin des Slots; Hinweis zu Zoom einmal; Token nach den Regeln von Zoom. Zwei Personen, Bild, Ton und Wiederverbinden von Hand (CS 1, 28.11.2026); Vorschau und Call mit echten Geräten nach der zweiten Review von #34: Kamera ausgesteckt, gedrosselte Verbindung, Mikrofon in den ersten Sekunden, Gerätenamen nach dem Abmelden (CS 1, 01.12.2026) | ✅ |
| FR-8, NFR-8 | CS 2 | `tests/api/test_mail_texts.py` (Bestätigung an beide direkt nach der Buchung ohne Tick, mit Dauer, Format, Link, Frist nur wenn FR-12 gilt, Storno-Regel; Name nur sichtbare Zeichen); Messung der Zeiten auf Azure: `tests/manual/nfr8_mail_latency.py` (CS 1) | ✅ (Messung auf Azure offen) |
| Kalender nicht lesbar (Paket H) | CS 2 | `tests/api/test_mail_texts.py` (nach 24 h einmal, nicht vor 24 h, neue Mail erst nach gutem Lesen, nicht nach Trennen, wartet auf das Budget, im Tick); `tests/db/test_nfr3_concurrency.py` (Postgres: zwei Ticks, eine Mail) | ✅ |
| FR-9 | CS 2 | `tests/api/test_session_reminder.py` (22 Tests: Zeitfenster 24 h, an beide und einmal, im echten Tick nach FR-12, Ort und Link nur bei vereinbartem Setup, Videocall, Text der anderen Person als Zitat und umbrochen, Name gefiltert, Mail-Budget (wartet auf den nächsten Tick, auch `session_mails_total` aus #14), jede Mail genau einmal gezählt, Platz für Einladungen und FR-12, Limit der buchenden Person, keine Erinnerung nach einer Sperre im selben Tick, höchstens 3 Sessions pro Paar (andere Paare unberührt) und 5 pro buchender Person, kein zweiter Versand nach Storno dazwischen, kein Versand bei Storno, nach Start oder Buchung unter 24 h, Grenze genau 24 h; fehlgeschlagene Mail nicht wiederholt), `tests/db/test_nfr3_concurrency.py::test_fr9_two_ticks_at_the_same_moment_remind_once` (Postgres: zwei Ticks gleichzeitig, eine Erinnerung) | ✅ Paket H |
| FR-31–34, 38 | CS 1 | `tests/api/test_calendar_source.py` (Zustimmung, Trennen löscht, Tick-Job, Vorschläge, Hinweis bei Konflikt ohne Mail, eigene Session nicht belegt, Limit beim Verbinden, Zeitbudget im Tick, Hinweis nach 24 h ohne Lesen, derselbe Link neu verbunden während der Tick liest, ein entfernter Link wird im selben Tick nicht mehr gelesen); `tests/test_busy.py` (Parser mit Serien und ganztägigen Terminen, Vorschläge über Sommerzeit, abgesicherter Abruf mit DNS-Rebinding, Grenzen für RRULEs und Zeit); `tests/api/test_search.py` (Hinweis beim Buchen, wenn der eigene Kalender belegt ist); `tests/db/test_nfr3_concurrency.py` (Postgres, offen aus der Review von #14: Trennen, neuer Link oder derselbe Link neu verbunden, während der Tick liest, gewinnt, ohne dass Belegt-Zeiten oder Fehler des alten Links zurückkommen; dasselbe, während der Tick speichert: die Änderung wartet auf die Sperre; zwei Ticks gleichzeitig speichern eine Liste und ein `source_synced_at`. Gegenprobe 01.12.2026: ohne Prüfung des Links bzw. `populate_existing` scheitern die vier Fälle beim Lesen, ohne `with_for_update` die drei anderen; vergleicht die Prüfung nur den Link, scheitern die zwei mit demselben Link, Review von #41) | ✅ |
| FR-36, 37 | CS 1 | `tests/api/test_calendar_invitations.py` (Einladung, Update mit höherer SEQUENCE, Absage, MIME für Outlook, Erinnerung 30 Minuten vorher, Setup-Mail an die andere Person mit Frist nach FR-12 und Entwurf); `tests/api/test_calendar_feed.py` (eigener Feed mit Erinnerung, Einladungen abstellen) | ✅ |
| FR-13, 14, 15, 16, 26 in der App | CS 2 | `tests/api/test_ratings.py`: Scores ab 3 Bewertungen in Suche und Übersicht (FR-15); Bewerten ab Beginn bis 7 Tage nach dem Ende, jede Meldung von `validate_rating` über die API (vor dem Beginn, No-Show erst nach 15 min, nach 7 Tagen, doppelt auch gleichzeitig 409, No-Show ohne Scores und Text, vier Scores 1–5, nur ganze Zahlen), dritte Person und stornierte Session 404, Body nennt keine Person, Bewertung und Punkt in einer Transaktion, Ablauf Buchung → No-Show → Punkt → Sperre; kein No-Show ohne beidseitig vereinbartes Setup, auch nicht nach einer Änderung kurz vor Beginn (A12), und die Route lehnt ihn auch ab, wenn `validate_rating` ihn durchliesse; Übersicht `rating` open/done, `no_show_from`, erhaltene Bewertung (FR-17), Punkte; Anzahl Bewertungen bei den Scores; empfangene Bewertungen erst nach eigener Bewertung oder 7 Tagen; `tests/api/test_repositories_ratings.py` | ✅ |
| FR-13 Teilfeedback (Issue #36) | CS 2 | `tests/api/test_sub_feedback.py` (Feedbackbogen: pro Kriterium Score und Kommentar gespeichert und nur der bewerteten Person gezeigt, Kommentare gekürzt und leere weggelassen, alles freiwillig, Track muss einer der anderen Person sein, die Meldungen von `validate_sub_feedback` kommen an, das Schema lehnt Texte als Score, fremde Felder, mehr als 500 Zeichen und mehr als 8 Kriterien ab, nicht bei No-Show, das Format der Session bestimmt die Kriterien, Personal Fit ohne Track, Windows-Zeilenumbruch als einer gespeichert und gezählt, einzelnes CR abgelehnt, alte oder fremde gespeicherte Einträge brechen die Seiten nicht, Person mit zwei Tracks, Track ohne Kriterien wird weder geprüft noch gespeichert, `GET /api/ratings/criteria` liefert genau die Listen des Moduls und nur mit Login, Bogen vor dem Aufdecken weder in `/ratings/received` noch in der Übersicht); im Browser: Bogen ausfüllen und senden, Fit ohne Trackwahl, Ansicht der erhaltenen Bewertung, Desktop und 390 px | ✅ |
| FR-14, 15, 26, 28, 30 | BWL 3 | `tests/domain/test_ratings_blacklist.py` (149 Testfunktionen, 245 Fälle mit `parametrize`: PR #12; #40 No-Show nur mit vereinbartem Setup und `ratings_with_scores`; #42 Feedbackbogen von FR-13; #64 Performance als Mittelwert des Sheets, Issue #58) | ✅ |
| FR-13 Teilfeedback (Issue #36) im Modul | BWL 3, CS 2 | `tests/domain/test_ratings_blacklist.py`, Abschnitt «Issue #36»: Kriterien pro Format und Track wie ein Feedbackbogen (Case 6, Technical und Fit 4, dazu bei allen Presence und Communication), jedes Kriterium mit Name und Ankern für 1, 3, 5; pro Kriterium Score 1–5 und/oder Kommentar (höchstens 500 Zeichen), leerer oder unlesbarer Eintrag gibt eine Meldung, Kriterium eines anderen Tracks oder Formats, kein Teilfeedback bei No-Show, `slot_format` Pflicht; Issue #58: `performance_of` (Mittelwert der Scores, kaufmännisch auf eine Stelle, ohne oder mit kaputtem Score `None`), Pflicht-Score mit dem Schalter `require_score` (bis #53 aus), Performance in `validate_rating` 1.0–5.0 mit einer Stelle, ganze Zahl ausserhalb 1–5 mit der alten Meldung, riesige Zahl ohne Absturz (auch über die API in `tests/api/test_ratings.py`) | ✅ |
| FR-28, 29, 30 in der App | CS 1 | `tests/api/test_suspension.py`: vierter Punkt sperrt, gesperrt kein Buchen und Veröffentlichen, Ende der Sperre nach 120 Tagen, gegenseitiger No-Show einmal frei, nur Personen mit Punkt in den letzten 120 Tagen werden gerechnet; FR-29: künftige Buchungen ohne Punkte storniert, Slot der gesperrten Person zurückgezogen, Mails an alle (gesperrte Person mit Enddatum in einer Sammelmail, #32; die andere ohne Grund, ab 48 h vor Beginn auch auf den Session-Mails), begonnene Sessions bleiben, Job im Tick, höchstens 15 kommende Buchungen, 15 gebuchte eigene Slots und 3 Sessions pro Paar (#32, zweite Review PR #35); dazu `test_fr29_*` in `test_search.py` und `test_slots_bookings.py` | ✅ |
| Mail-Budget (#32) | CS 1 | `test_32_*` in `tests/api/test_session_mail.py` (hart 200 auch für Absagen mit Punkt, Absage über dem Limit für Entfernungen erreicht die Partnerin mit Hinweis zum Löschen), `test_rate_limits.py` (Registrierung nur auf ihre 80, in einem Schritt, Fehler zählt nicht), `test_setup_deadline.py` (Erinnerung auf den 30 der buchenden Person, Storno des Ticks hält an den 200), `test_suspension_lifted.py` (Ende der Sperre zählt, wartet ohne Fehlversuch), `test_calendar_invitations.py` (Link von Sankt Ready zuerst, Text der Studis hinter «> »), `test_profile.py` (Namen), `test_calendar_source.py` (langsame Kalender aus der DB, ab 2,5 s; Verbinden mit 10 s und 24 s Warten) | ✅ |
| Mail-Budget, Review PR #35 | CS 1 | `test_35_*` in `tests/api/test_session_mail.py` (Mails mit Vorrang höchstens 25, 5 pro Person, 15 bleiben dem Tick), `test_setup_deadline.py` (Mails von FR-12 über dem Budget kommen mit einem späteren Tick, nach Beginn nicht mehr; Erinnerung auf eigenem Limit der buchenden Person), `test_suspension.py` (Mails von FR-29 kommen später; Entfernungen auf den 15 der gesperrten Person; Sammelmail markiert nur Einladungen; 15 kommende Sessions in beiden Rollen), `test_search.py` (Slots ohne Platz nicht gefunden), `test_auth.py` (Reset zählt gleich mit und ohne Konto), `test_profile.py` und `test_mail_texts.py` (Namen: keine Domain, Vollbreit, unsichtbare Zeichen, Satzzeichen-Buchstaben; `l·l`, persischer Nicht-Verbinder, U+2010 erlaubt; ältere Namen als «your partner»), `test_calendar_invitations.py` (Ort vor Ort ohne Link), `test_calendar_source.py` (neuer Link langsam, 0,8 pro Lesen, 20 s für langsame), `test_rate_limits.py` (Datenbank nicht erreichbar: keine Mail), `tests/db/test_rate_counts.py` (Budgets in Postgres: Neustart, 25 gleichzeitige Anfragen auf 10 Plätze, alles oder nichts, Fenster von 24 bis 25 h). Zweite Review: `test_setup_deadline.py` (Absagen von FR-12 mit der Erinnerung bezahlt, auch an einem vollen Tag, Entfernungen auf die buchende Person, innerhalb der 120; eine Mail, die sich nicht bauen lässt, wartet; ein Job mit Fehler hält den Tick nicht an), `test_suspension.py` (3 Sessions pro Paar, 15 Buchungen und 15 gebuchte eigene Slots getrennt), `test_search.py` (Slots, die man nicht buchen könnte, nicht gefunden), `test_auth.py` (Mail zum Reset nach der Antwort, argon2 auch bei bestehendem Konto, abgelehnte Anfragen zählen auf die IP), `test_calendar_invitations.py` (keine nackte Domain im Ort), `test_rate_limits.py` und `tests/db/test_rate_counts.py` (eigener Pool fürs Zählen: 4 Anfragen, die ihre Verbindung halten, zählen sofort statt zu warten) | ✅ |
| FR-18, 21, 22, 25 | CS 2 | Ablauf über `test_fr23_clicking_the_link…`; eigene Tests pro FR fehlen | ❗ |
| FR-19, 20 | CS 2 | `tests/api/test_cv.py` (23 Tests), `tests/test_cv_semester.py` (27 Tests: Semester aus dem Studienbeginn), `tests/test_cv_extractor.py` (19 Tests gegen ein nachgebautes Bedrock, ohne Netz); Überspringen während des Lesens im Browser geprüft | ✅ |
| FR-23 | CS 1 | `test_fr23_*` (4 Tests) | ✅ |
| FR-24 | CS 1 | `test_fr24_*` (6 Tests) | ✅ |
| FR-27 | CS 2 | `tests/api/test_blacklist.py`: Punkte mit Session, Grund und Partner, Sperrende, abgelaufene Punkte bleiben in der Liste, gegenseitiger No-Show markiert, nur der erste in 120 Tagen frei, Punkte während einer Sperre zählen 0 (mit Grund `suspension`), gegenseitiger No-Show während einer Sperre lässt den Freifall offen (`free_mutual` beim nächsten), vorläufig nur solange noch gemeldet werden kann, bis 7 Tage nach der letzten Session, nur eigene Punkte; `tests/api/test_suspension_lifted.py`: Mail «Sperre aufgehoben» genau einmal, auch nach gegenseitigem No-Show und bei zweiter Sperre, fehlgeschlagene Mail wird nach 6 h wieder versucht, höchstens 3 Versuche, neue Sperre bekommt neue Versuche, Job im Tick, Sperren nur einmal pro Tick berechnet; `tests/db/test_nfr3_concurrency.py` (Postgres): zwei Ticks gleichzeitig schicken sie einmal; `tests/api/test_ratings.py`: 409 auch bei anderem Wortlaut von BWL 3 | ✅ |
| NFR-1 | CS 1 | `test_nfr1_every_protected_route_answers_401_without_login`, `test_the_public_allowlist_is_exactly_what_we_expect` | ✅ |
| NFR-2 | BWL 3 / CS 2 | `test_nfr2_a_third_student_sees_no_performance_or_feedback_anywhere`: eine dritte Person ruft jede GET-Route ohne ID auf (auch künftige) | ✅ |
| NFR-3 | BWL 2 / CS 1 | `test_nfr3_only_one_active_booking_per_slot` (Schema); 20 gleichzeitige Buchungen gegen Postgres in `tests/db/test_nfr3_concurrency.py` (genau eine gewinnt) | ✅ |
| NFR-4 | BWL 3 / CS 2 | `test_rating_scores_must_be_1_to_5`, `test_user_with_history_cannot_be_hard_deleted`; API: `test_nfr4_no_route_changes_or_deletes_ratings_or_points` (über alle Router), `test_nfr4_a_rating_can_be_neither_changed_nor_deleted` (als Autorin) und `test_nfr4_the_rated_student_cannot_change_or_delete_it_either` | ✅ |
| NFR-5 | CS 1, CS 2 | gitleaks in der CI; `test_app_refuses_to_start_without_secret`; CV nur über EU-Profil und EU-Region: `test_nfr5_only_eu_profiles_in_eu_regions`, `test_nfr5_the_app_refuses_to_start_outside_the_eu`; Videocall nur mit `geo_regions` DE,NL: `test_token_follows_zoom_rules` | ✅ |
| Angriffe (Abschnitt 6) | CS 2 | `tests/api/test_attacks_cs2.py` (12 Tests, A1–A7: Upload, IP-Fälschung, Prompt Injection, XSS, CSRF, Mass Assignment); Protokoll in `docs/threat-model.md` | ✅ |
| NFR-7, 8 | CS 1 / BWL 2 | Skripte `tests/manual/nfr7_load.py` (Locust, 50 Personen, p95) und `tests/manual/nfr8_mail_latency.py` (Zeiten aus dem Log von Brevo); Protokoll `docs/reviews/nfr7-nfr8-systemtest.md`; Lauf auf Azure ausstehend | ⏳ |

## Testfälle (Auszug für den Report, Vorlage Tabelle 5)

| ID | Prüft | Ebene | Eingabe und Aktion | Erwartet |
|---|---|---|---|---|
| T-1 | FR-1 | API | Registrierung mit `anna@gmail.com` | 422, kein Konto, keine Mail |
| T-2 | NFR-1 | API | jede geschützte Route ohne Login aufrufen | 401 bei allen |
| T-3 | FR-3b | API | Profil mit `internships_tier1: 5` senden | 422; Tiers nur aus den Firmen |
| T-4 | FR-19 | API | CV-PDF mit genau 5 MB, dann 5 MB + 1 Byte hochladen | 200, dann 413; das LLM wird nur einmal gefragt |
| T-5 | FR-22 | API | Datei ist kein PDF (Word-Datei, leer) | 415, das LLM wird nicht gefragt |
| T-6 | FR-20 | API | LLM schlägt ein Programm vor, das nicht in der HSG-Liste steht | Feld `programme` bleibt leer |

T-4: `test_fr19_file_of_more_than_5_mb_is_refused` · T-5: `test_fr22_a_file_that_is_not_a_pdf_is_refused` · T-6: `test_fr22_values_outside_the_lists_stay_empty`.

## Regressionstests

Jeder gefundene Bug bekommt zuerst einen Test, der ihn zeigt, dann den Fix (Report Abschnitt 7: «a
bug fixed test-first»). Im Docstring steht, woher der Bug kommt, z. B. «review of PR #3».

| Bug | Gefunden | Test |
|---|---|---|
| Test verband sich mit der echten DB statt SQLite | Review PR #3 (CS 2) | `test_development_accepts_localhost_and_127_0_0_1` (Fixture `make_app`; `tests/conftest.py` setzt `DATABASE_URL=sqlite://`, CS 1) |
| CV-Rate-Limit: gleichzeitige Uploads kamen alle durch (Prüfen und Zählen getrennt) | automatischer Security-Review PR #7 | `test_simultaneous_uploads_cannot_pass_the_rate_limit` |
| CV: Kosten pro Upload unbegrenzt (5 MB = Hunderte Seiten) | Review PR #7 (CS 1) | `test_a_cv_with_too_many_tokens_is_refused_before_the_paid_call`, `test_fr19_a_cv_that_is_too_long_is_refused_with_a_message` |
| CV: abgelehnte Uploads (kein PDF, kein Key) zählten nicht | Review PR #7 (CS 1) | `test_rejected_uploads_count_against_a_limit_before_the_body_is_read` |
| CV: Ablehnung oder abgeschnittene Antwort gab 500 statt «unavailable» (das SDK prüft das Schema vor `stop_reason`) | eigenes `/code-review` PR #7 | `test_fr22_an_answer_the_sdk_cannot_parse_means_unavailable_not_500` (3 Fälle) |
| CV: Hörsaal hinter einer IP nach 10 Uploads gesperrt | eigenes `/code-review` PR #7 | `test_a_lecture_hall_behind_one_ip_can_all_read_their_cv` |
| CV: PDF mit Bytes vor `%PDF-` abgelehnt | eigenes `/code-review` PR #7 | `test_fr19_a_pdf_whose_header_follows_a_few_bytes_is_accepted` |
| CV: bis zu 4 Minuten Warten vor «unavailable» | eigenes `/code-review` PR #7 | `test_counting_tokens_has_a_short_timeout_and_no_retry` |
| CV: eine IP konnte mit 60/h das ganze Tagesbudget (200) aufbrauchen | automatischer Security-Review PR #7 | `test_one_ip_cannot_use_up_the_daily_budget_of_everyone` |
