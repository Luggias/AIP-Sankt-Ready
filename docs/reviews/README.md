# Review-Protokolle

Ein Protokoll pro PR: wer wie geprüft hat, die Befunde pro Runde und was daraus wurde. CS 1 ist Thierry, CS 2 ist
Lukas. «Automatisch» heisst Claude Code mit `/code-review`; «unabhängig» heisst eine frische Instanz ohne den
Kontext der Autorin oder des Autors, mit `/code-review` und `/security-review`.

| PR | Titel | Autor | Reviewer | Ergebnis |
|---|---|---|---|---|
| [#1](2026-11-25-pr1-matching.md) | Matching (`find_partners`) | BWL 1 | CS 1 (automatisch und eigene Prüfung), weitere Runden auf GitHub | freigegeben 28.11., gemergt 29.11. |
| [#2](2026-11-22-pr2-skeleton.md) | Grundgerüst (Paket A) | CS 1 | CS 1 selbst, automatisch; CS 2 auf GitHub | gemergt 23.11. |
| [#3](2026-11-22-pr3-auth.md) | Login und Onboarding (Paket B) | CS 1 | automatisch, CS 1; CS 2 auf GitHub | gemergt 23.11. |
| [#4](2026-11-23-pr4-deploy.md) | Deployment auf Azure (Paket C) | CS 1 | automatisch, CS 1; CS 2 auf GitHub | gemergt 23.11. |
| [#5](2026-11-23-pr5-slots.md) | Slots, Buchung, Übersicht (Paket D) | CS 1 | CS 1, automatisch, CS 2 | gemergt 23.11. |
| [#7](2026-11-23-pr7-cv-upload.md) | CV-Upload mit Vorschlägen | CS 2 | CS 1 (automatisch, 2 Runden) | freigegeben und gemergt 25.11. |
| [#8](2026-11-23-pr8-search.md) | Partnersuche (Paket E) | CS 1 | automatisch, CS 1; CS 2 auf GitHub | gemergt 25.11. |
| [#11](2026-11-25-pr11-booking-rules.md) | Buchungsregeln (`booking_rules`) | BWL 2 | CS 1 (automatisch), CS 2; weitere Runden auf GitHub | freigegeben 28.11., gemergt 29.11. |
| [#12](2026-11-25-pr12-ratings.md) | Bewertungen und Sperre (`ratings_blacklist`) | BWL 3 | CS 1 (automatisch und eigene Prüfung), drei weitere Runden auf GitHub | gemergt 29.11. |
| [#14](2026-11-25-pr14-calendar.md) | Kalender (FR-31 bis FR-38) | CS 1 | CS 2, 9 Runden, ab Runde 4 unabhängig, mit Messungen | freigegeben und gemergt 30.11., Rest in Issue #32 |
| [#18](2026-11-25-pr18-profile.md) | Profilseite (Paket P) | CS 2 | CS 1, 2 Runden | freigegeben und gemergt 29.11. |
| [#19](2026-11-25-pr19-threat-model.md) | Threat Model und Angriffe (Paket S) | CS 2 | CS 1, 2 Runden | freigegeben und gemergt 29.11. |
| [#24](2026-11-29-pr24-calendar-extras.md) | Kalender-Extras | CS 1 | CS 2 | freigegeben 29.11., gemergt 30.11. |
| [#27](2026-11-29-pr27-threat-model-calendar.md) | Threat Model: Kalender | CS 2 | CS 2 automatisch, CS 1 | freigegeben und gemergt 29.11. |
| [#28](2026-11-29-pr28-ratings.md) | Bewertung und Blacklist (Paket G) | CS 2 | CS 2 unabhängig (4 Runden), CS 1 (3 Runden) | freigegeben und gemergt 30.11. |
| [#30](2026-11-30-pr30-cv-sequence.md) | Sequenzdiagramm CV-Upload | CS 2 | CS 2 unabhängig (2 Runden), CS 1 | freigegeben und gemergt 30.11. |
| [#31](2026-11-30-pr31-emails.md) | Erinnerung FR-9 (Paket H, Teil 1) | CS 2 | CS 2 unabhängig (3 Runden), CS 1 (3 Runden) | freigegeben und gemergt 30.11. |
| [#33](2026-11-30-pr33-mail-texts.md) | Bestätigung FR-8, Namen, Kalender-Mail (Paket H, Teil 2) | CS 2 | CS 2 unabhängig, CS 1 (2 Runden) | freigegeben und gemergt 30.11. |
| [#34](2026-11-30-pr34-call-ui.md) | Videocall: Vorschau, Join, Vollbild | CS 1 | CS 2 unabhängig (2 Runden) | freigegeben und gemergt 1.12. |
| #35 | Mail-Budget, FR-29 als Sammelmail, 15 Buchungen | CS 1 | CS 2 unabhängig (5 Runden, mit Messungen) | freigegeben und gemergt 1.12., noch ohne Protokoll |
| #37 | Aufräumen nach #18, #30 und CV-Text | CS 2 | CS 2 unabhängig, CS 1 | gemergt 1.12., noch ohne Protokoll |
| #38 | Diese Review-Protokolle | CS 2 | CS 2 unabhängig, CS 1 | gemergt 1.12., noch ohne Protokoll |
| #39 | FR-13 Teilfeedback pro Ziel-Track | CS 2 | CS 2 unabhängig, CS 1 | gemergt 1.12., noch ohne Protokoll |
| #41 | Postgres-Test für die Sperren im Kalender-Tick | CS 1 | CS 2 unabhängig | gemergt 1.12., noch ohne Protokoll |
| #43 | Call-Seite: frisches Token bei jedem Join | CS 1 | CS 2 unabhängig | gemergt 1.12., noch ohne Protokoll |
| #44 | Threat Model A12 nach #40 | CS 2 | CS 2 unabhängig, CS 1 (2 Runden) | gemergt 1.12., noch ohne Protokoll |
| #45 | Zeittests unter Last, diese drei Protokolle | CS 1 | CS 2 unabhängig | **offen** |

Stand: 2.12.2026. Die PRs ohne Link haben noch kein Protokoll. Nicht jeder PR hat ein Protokoll; von den PRs
der BWL-Mitglieder nur die ersten Runden von CS 1 zu #1, #11 und #12 (25.11.), spätere wie #40 und #42 nicht.

Dazu der Systemtest [NFR-7 und NFR-8](nfr7-nfr8-systemtest.md) (CS 1 mit BWL 2).

Daten und Zeiten in den Protokollen in UTC, wie auf GitHub (in Schweizer Zeit teils einen Tag später).
