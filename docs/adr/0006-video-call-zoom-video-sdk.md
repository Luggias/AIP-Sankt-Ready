# ADR-0006: Videocall in der App mit dem Zoom Video SDK

- **Status:** vorgeschlagen, zur Diskussion und Freigabe durch die Gruppe. Nach dem Entscheid heissen die
  Abschnitte wieder «Entscheid» und «Folgen» wie in `0000-template.md`.
- **Datum:** 2026-11-25
- **Verantwortlich:** CS 1 (Thierry)
- **Betrifft:** FR-11 (Meeting-Link), FR-28 (Sperre), NFR-5 (Daten in der Schweiz oder EU), Demo am 15.12.2026

## Kontext

Heute vereinbaren die beiden Studierenden im Setup (FR-11) einen Ort oder einen Meeting-Link. Mit PR #16
füllt ein Link das Formular für ein neues Teams-Meeting vor; den fertigen Link kopiert man ins Setup. Das
funktioniert, ist aber ein Umweg über Teams.

Plattformen wie CaseCoach lassen den Videocall direkt auf ihrer eigenen Seite laufen, mit Zoom als
Anbieter dahinter. Das ist nicht ein Zoom-Meeting mit Link, sondern das **Zoom Video SDK**: Zoom liefert
nur die Video-Infrastruktur, die Oberfläche läuft in der eigenen App.

Was wir geprüft haben (25.11.2026):
- **Teams oder Outlook über Microsoft Graph** geht nicht ohne Freigabe der HSG-IT. Im Tenant der HSG dürfen
  Studierende nur `email`, `openid` und `offline_access` freigeben (Spike Kalender, `docs/plan-cs1.md`).
- **Zoom-Links pro Session über ein zentrales Zoom-Konto** gehen praktisch nicht: Im Gratiskonto enden
  Meetings nach 40 Minuten, und ein bezahltes Konto führt pro Host nur ein Meeting gleichzeitig.
- **Zoom-Lizenz der HSG:** Alle Studierenden haben über die HSG ein lizenziertes Zoom-Konto (Meetings bis
  30 Stunden, 300 Teilnehmende; geprüft von CS 1 im eigenen Konto). Jede Person kann also schon heute ein
  Zoom-Meeting anlegen und den Link ins Setup kopieren. Einen Link, der das Formular mit Zeit und
  Teilnehmenden vorausfüllt wie bei Teams, bietet Zoom nicht.
- **Google Meet über ein zentrales Google-Konto** wäre möglich (Meet-API, Räume ohne Anklopfen), aber
  unsicher: Ob ein Raum ohne seinen Besitzer läuft, ist ungeklärt, und Google verlangt für die Anmeldung über
  die API eine Prüfung der App.

## Test des Video SDK (25.11.2026, CS 1)

Lokale Testseite mit dem Video SDK UI Toolkit 2.6.0-1, Token vom eigenen Server, zwei Browserfenster in
derselben Session. Die Gegenstelle des Medienverkehrs aus `chrome://webrtc-internals`, verortet mit ipinfo.io
und geprüft über die Zeit für einen Verbindungsaufbau:

| Konto | `geo_regions` im Token | Zoom-Server | Ort | Verbindungsaufbau |
|---|---|---|---|---|
| neu angelegt, keine Region gewählt | `DE,NL` | 206.247.99.129 | Ashburn, USA | ~116 ms |
| Deutschland und Niederlande im Konto aktiviert | `DE,NL` | 159.124.35.242 | Frankfurt am Main, DE | ~22 ms |

**Ergebnis:** Die Region im Token wirkt nur, wenn sie im Konto freigeschaltet ist; sonst lief der Call über
die USA, obwohl Zoom laut Doku das nächste Rechenzentrum nimmt. Mit beidem bleiben Ton und Bild in der EU.

## Vorschlag

Pro Session ein Videocall in der App, auf einer eigenen Seite `/sessions/:id/call`.

**Ablauf**
1. Ab 10 Minuten vor Beginn zeigt die Session-Seite den Knopf «Join the call», wenn im Setup «Online» und
   «Video call in Sankt Ready» gewählt ist. Ein eingefügter Teams-, Zoom- oder Meet-Link bleibt als Alternative.
2. Das Frontend holt beim Backend ein Token: `POST /api/bookings/{id}/call-token`.
3. Das Backend prüft:
   - Nur die zwei Teilnehmenden einer aktiven Buchung bekommen ein Token.
   - Keine der beiden Personen ist gesperrt (FR-28).
   - Nur von 10 Minuten vor Beginn bis 30 Minuten nach dem geplanten Ende.
4. Das Backend signiert dann ein JWT mit dem SDK-Secret (HS256):
   - `tpc`: der Name der Session, zufällig und pro Buchung fest (in der Datenbank), damit ihn niemand erraten
     kann.
   - `role_type`: die Besitzerin des Slots ist Host (1), die buchende Person Teilnehmerin (0). Laut Zoom können
     Teilnehmende vor dem Host beitreten.
   - `geo_regions`: immer `DE,NL` (NFR-5), und im Konto sind nur diese Regionen aktiviert.
   - `exp`: 30 Minuten nach Ausstellung. Kürzer erlaubt Zoom nicht (mindestens 1800 Sekunden, höchstens 48
     Stunden).
   - `user_key`: eine zufällige ID statt der Studierenden-ID.
5. Die Seite startet den Call mit dem **Video SDK UI Toolkit** von Zoom (fertige Oberfläche mit Video, Ton,
   Bildschirm teilen, Chat). Eigenes Design nur für den Rahmen. Als Name im Call wird nur der Vorname gezeigt.

**Storno während eines Calls:** Ein ausgestelltes Token lässt sich nicht zurückziehen. Wer kurz vor dem
Storno ein Token geholt hat, kann damit höchstens 30 Minuten lang der Session beitreten; einen laufenden Call
beendet das Storno nicht. Danach stellt das Backend keine Tokens mehr aus. Das nehmen wir in Kauf: Der Raum ist
nur den beiden bekannt, und ein Token gibt es frühestens 10 Minuten vor Beginn.

**Was wir bewusst weglassen:** keine Aufzeichnung, keine Transkription, kein Speichern von Chat oder Inhalten
bei uns. Gespeichert wird bei uns nur der Name der Session.

**Was Zoom bekommt** (als Auftragsverarbeiter): Ton, Bild, geteilte Bildschirme und Chat während des Calls,
den angezeigten Vornamen, die IP-Adressen und Gerätedaten der beiden Personen sowie die Dauer. Das gehört in
den Datenschutzhinweis.

**Konto und Schlüssel:** Ein Gruppenmitglied legt ein Zoom-Konto für das Video SDK an (Pay as you go, ohne
Grundgebühr) und aktiviert darin nur die Regionen Deutschland und Niederlande. SDK-Key und SDK-Secret setzt
CS 1 als Secret in Azure; sie kommen nie ins Repo.

**Kosten:**
- 10 000 Minuten pro Monat gratis, danach 0,0035 $ pro Minute.
- Zählt Zoom pro teilnehmende Person, reicht das bei 60 Minuten für etwa 80 Sessions im Monat; für Kurs
  und Demo genug.
- Ein Budget-Alarm im Zoom-Konto, wie bei Bedrock.

**Aufwand:** etwa zwei Tage für CS 1:
- Backend: Token-Route mit Tests;
- Frontend: Seite mit dem UI Toolkit;
- Setup: dritte Option neben Link und Ort;
- Test mit zwei Geräten.

## Offen vor dem Entscheid

1. **NFR-5, Kontodaten:** Ton und Bild laufen nach dem Test über Frankfurt. Konto, Abrechnung und Logs liegen
   bei Zoom, einer US-Firma, vermutlich nicht in der EU. Für den Report mit Zooms DSGVO-Unterlagen
   begründen oder den Call als Ausnahme mit Zustimmung der Nutzenden kennzeichnen.
2. **Zählung der Minuten:** im Dashboard des Testkontos nachsehen, ob Zoom pro Person zählt.
3. **Konto:** Will Zoom für Pay as you go eine Kreditkarte, und wer legt das Konto an und verwaltet das Budget?
4. **Browser und Sicherheits-Header:** Das Web-SDK braucht für HD-Video und mehrere Videos eine Isolation der
   Seite (`Cross-Origin-Opener-Policy` und `Cross-Origin-Embedder-Policy`). Ausserdem lädt es Programmdateien
   (WebAssembly) vom CDN von Zoom, solange wir sie nicht selbst ausliefern. Zu prüfen, ob das mit unserem
   Frontend, den Cookies und unseren Sicherheits-Headern zusammenpasst; im einfachsten Modus geht es ohne
   Isolation.
5. **Report:** Der Call ist kein eigenes FR. Er wäre ein Zusatz zu FR-11, und Abschnitt 4 des Reports müsste
   ihn als Entscheid der Gruppe erwähnen.

## Betrachtete Alternativen

| Option | Vorteile | Nachteile |
|---|---|---|
| **Nur Teams-Link (PR #16)** | gratis, alle HSG-Studierenden haben Teams, Vertrag der HSG mit Microsoft, Formular vorausgefüllt | Umweg über Teams, Link von Hand ins Setup kopieren |
| **Zoom-Meeting mit der HSG-Lizenz** | gratis, keine Zeitgrenze, Vertrag der HSG mit Zoom (Datenstandort ist Sache der HSG), geht schon heute | Zeit und Partner von Hand eintragen, Link von Hand kopieren |
| **Zoom Video SDK (Vorschlag)** | Call direkt in der App wie bei CaseCoach, gratis bis 10 000 Minuten, fertige Oberfläche, Medien über Frankfurt (getestet) | neuer Anbieter mit eigenem Konto, Kontodaten bei einer US-Firma, ein Secret mehr, etwa zwei Tage Arbeit |
| **Whereby Embedded** | Firma in Norwegen, laut Anbieter Daten in der EU, einfaches Einbetten | nicht getestet; Kosten und Gratiskontingent zu prüfen |
| **Daily (Video-API)** | ähnlich wie Zoom, 10 000 Gratisminuten, einfaches Einbetten | nicht geprüft, ob eine EU-Region im Gratisplan wählbar ist; US-Firma |
| **Eigener Server (Jitsi oder LiveKit) in Azure, Poland Central** | alles in unserer EU-Region, kein neuer Anbieter | braucht eine VM mit UDP-Ports (Container Apps reichen nicht), Betrieb und Updates bei uns, deutlich mehr als zwei Tage |
| **Zoom-Meetings über ein zentrales Konto** | echte Zoom-Links | 40 Minuten im Gratiskonto, ein Meeting gleichzeitig pro Host |
| **Google Meet über ein zentrales Konto** | echte Meet-Links | Besitzer muss eventuell im Raum sein, Prüfung der App durch Google |
| **Jitsi (meet.jit.si)** | kein Konto für Gäste | Moderator muss sich seit 2023 mit Google, GitHub oder Facebook anmelden |

## Folgen, falls beschlossen

- Neuer Auftragsverarbeiter (Zoom): im Runbook unter NFR-5 eintragen, Datenschutzhinweis ergänzen.
- Neue Secrets `ZOOM_SDK_KEY`, `ZOOM_SDK_SECRET` in Azure; lokal und in der CI bleibt der Call aus.
- Im Zoom-Konto bleiben nur Deutschland und Niederlande aktiviert; das gehört ins Runbook, weil ohne diese
  Einstellung die Calls über die USA laufen.
- Die Teams-Variante und HSG-Zoom-Links bleiben als Rückfall, wenn Zoom ausfällt oder das Budget aufgebraucht ist.

## Quellen

- [Zoom Video SDK Rates](https://explore.zoom.us/docs/en-us/video-sdk-rates.html)
- [Zoom Video SDK: Authorization (JWT)](https://developers.zoom.us/docs/video-sdk/auth/): Felder, `geo_regions`
  (AU, BR, CA, CN, DE, HK, IN, JP, MX, NL, SG, US; nur wirksam, wenn im Konto aktiviert), `exp` 30 Minuten
  bis 48 Stunden
- [Zoom Developer Forum: Sessions laufen über US-Rechenzentren](https://devforum.zoom.us/t/all-our-users-are-in-slovakia-czechia-but-sessions-route-through-us-data-centers/145639)
- [Zoom und die DSGVO](https://www.zoom.com/en/trust/gdpr/)
- [Daily Pricing](https://www.daily.co/pricing/video-sdk/)
- [Jitsi: Authentication on meet.jit.si](https://jitsi.org/blog/authentication-on-meet-jit-si/)
