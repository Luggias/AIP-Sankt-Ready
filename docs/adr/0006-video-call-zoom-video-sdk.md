# ADR-0006: Videocall in der App mit dem Zoom Video SDK

- **Status:** vorgeschlagen, zur Diskussion und Freigabe durch die Gruppe
- **Datum:** 2026-11-25
- **Verantwortlich:** CS 1 (Thierry)
- **Betrifft:** FR-11 (Meeting-Link), NFR-5 (Daten in der Schweiz oder EU), Demo am 15.12.2026

## Kontext

Heute vereinbaren die beiden Studierenden im Setup (FR-11) einen Ort oder einen Meeting-Link. Seit
`cs1/teams-link` füllt ein Link das Formular für ein neues Teams-Meeting vor; den fertigen Link kopiert
man ins Setup. Das funktioniert, ist aber ein Umweg über Teams.

Plattformen wie CaseCoach lassen den Videocall direkt auf ihrer eigenen Seite laufen, mit Zoom als
Anbieter dahinter. Das ist nicht ein Zoom-Meeting mit Link, sondern das **Zoom Video SDK**: Zoom liefert
nur die Video-Infrastruktur, die Oberfläche läuft in der eigenen App.

Was wir geprüft haben (25.11.2026):
- **Teams oder Outlook über Microsoft Graph** geht nicht ohne Freigabe der HSG-IT. Im Tenant der HSG dürfen
  Studierende nur `email`, `openid` und `offline_access` freigeben (Spike Kalender, `docs/plan-cs1.md`).
- **Zoom-Links pro Session über ein zentrales Zoom-Konto** gehen praktisch nicht: Im Gratiskonto enden
  Meetings nach 40 Minuten, und ein bezahltes Konto führt pro Host nur ein Meeting gleichzeitig.
- **Google Meet über ein zentrales Google-Konto** wäre möglich (Meet-API, Räume ohne Anklopfen), aber
  unsicher: Ob ein Raum ohne seinen Besitzer läuft, ist ungeklärt, und Google verlangt für die Anmeldung über
  die API eine Prüfung der App.

## Vorschlag

Pro Session ein Videocall in der App, auf einer eigenen Seite `/sessions/:id/call`.

**Ablauf**
1. Ab 10 Minuten vor Beginn zeigt die Session-Seite den Knopf «Join the call», wenn im Setup «Online» und
   «Video call in Sankt Ready» gewählt ist. Ein eingefügter Teams-, Zoom- oder Meet-Link bleibt als Alternative.
2. Das Frontend holt beim Backend ein Token: `POST /api/bookings/{id}/call-token`.
3. Das Backend prüft:
   - Nur die zwei Teilnehmenden einer aktiven Buchung bekommen ein Token.
   - Nur von 10 Minuten vor Beginn bis 30 Minuten nach dem geplanten Ende.
4. Das Backend signiert dann ein kurzlebiges JWT mit dem SDK-Schlüssel (HS256), mit dem Namen der Session
   und dem Namen der Person. Der Name der Session ist zufällig und pro Buchung fest (in der Datenbank), damit
   ihn niemand erraten kann.
5. Die Seite startet den Call mit dem **Video SDK UI Toolkit** von Zoom (fertige Oberfläche mit Video, Ton,
   Bildschirm teilen, Chat). Eigenes Design nur für den Rahmen.

**Was wir bewusst weglassen:** keine Aufzeichnung, keine Transkription, kein Speichern von Chat oder Inhalten
bei uns. Gespeichert wird nur der Name der Session.

**Konto und Schlüssel:** Ein Gruppenmitglied legt ein Zoom-Konto für das Video SDK an (Pay as you go, ohne
Grundgebühr). SDK-Key und SDK-Secret setzt CS 1 als Secret in Azure; sie kommen nie ins Repo.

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

1. **NFR-5, Datenstandort:** Der Ton und das Bild laufen über Server von Zoom.
   - Zoom erlaubt pro Session eine Region im JWT (`geo_regions`).
   - Nach Berichten im Entwicklerforum sind Gratis- und Pay-as-you-go-Konten aber auf die Region festgelegt,
     in der das Konto angelegt wurde, und einzelne Konten liefen trotz EU-Einstellung über die USA.
   - Vor einem Ja testen wir mit einem Konto aus Europa, über welche Rechenzentren ein Call läuft.
   - Geht das nicht, erfüllt der Call NFR-5 nicht, und wir lassen ihn weg oder kennzeichnen ihn als Ausnahme
     mit Zustimmung der Nutzenden.
2. **Browser:** Das Web-SDK braucht für manche Funktionen (HD-Video, mehrere Videos) eine Isolation der Seite
   über zusätzliche HTTP-Header. Zu prüfen, ob das mit unserem Frontend und den Cookies zusammenpasst; im
   einfachsten Modus geht es ohne.
3. **Wer legt das Konto an** und wer verwaltet das Budget.
4. **Report:** Der Call ist kein eigenes FR. Er wäre ein Zusatz zu FR-11, und Abschnitt 4 des Reports müsste
   ihn als Entscheid der Gruppe erwähnen.

## Betrachtete Alternativen

| Option | Vorteile | Nachteile |
|---|---|---|
| **Nur Teams-Link (heute)** | gratis, alle HSG-Studierenden haben Teams, keine neuen Daten bei Dritten | Umweg über Teams, Link von Hand ins Setup kopieren |
| **Zoom Video SDK (Vorschlag)** | Call direkt in der App wie bei CaseCoach, gratis bis 10 000 Minuten, fertige Oberfläche | neuer Anbieter, NFR-5 offen, ein Secret mehr, etwa zwei Tage Arbeit |
| **Daily (Video-API)** | ähnlich, ebenfalls 10 000 Gratisminuten, einfaches Einbetten | gleiche Fragen zu NFR-5, weniger bekannt als Zoom |
| **Zoom-Meetings über ein zentrales Konto** | echte Zoom-Links | 40 Minuten im Gratiskonto, ein Meeting gleichzeitig pro Host |
| **Google Meet über ein zentrales Konto** | echte Meet-Links | Besitzer muss eventuell im Raum sein, Prüfung der App durch Google |
| **Jitsi (meet.jit.si)** | kein Konto für Gäste | Moderator muss sich seit 2023 mit Google, GitHub oder Facebook anmelden |

## Folgen, falls beschlossen

- Neuer Auftragsverarbeiter (Zoom): im Runbook unter NFR-5 eintragen, Datenschutzhinweis ergänzen.
- Neue Secrets `ZOOM_SDK_KEY`, `ZOOM_SDK_SECRET` in Azure; lokal und in der CI bleibt der Call aus.
- Die Teams-Variante bleibt als Rückfall, wenn Zoom ausfällt oder das Budget aufgebraucht ist.

## Quellen

- [Zoom Video SDK Rates](https://explore.zoom.us/docs/en-us/video-sdk-rates.html)
- [Zoom Video SDK: Authorization (JWT)](https://developers.zoom.us/docs/video-sdk/auth/)
- [Zoom Developer Forum: Sessions laufen über US-Rechenzentren](https://devforum.zoom.us/t/all-our-users-are-in-slovakia-czechia-but-sessions-route-through-us-data-centers/145639)
- [Zoom und die DSGVO](https://www.zoom.com/en/trust/gdpr/)
- [Daily Pricing](https://www.daily.co/pricing/video-sdk/)
- [Jitsi: Authentication on meet.jit.si](https://jitsi.org/blog/authentication-on-meet-jit-si/)
