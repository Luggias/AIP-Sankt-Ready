# ADR-0006: Erweiterung von FR-11: Videocall in der App mit dem Zoom Video SDK

- **Status:** umgesetzt als **Erweiterung** im Branch `cs1/zoom-plan` (28.11.2026). Sie ersetzt nichts: Ort, eigener Meeting-Link und der
  Teams-Knopf aus PR #16 bleiben, und der Teams-Link ist die Ausweichmöglichkeit, wenn Zoom ausfällt oder das
  Budget aufgebraucht ist.
- **Datum:** 2026-11-25, nachgeführt am 2026-11-28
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
  Teilnehmenden vorausfüllt wie bei Teams, bietet Zoom nicht. Gegenüber dem Teams-Knopf bringt das nichts;
  wir bauen dafür nichts.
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

## Test mit unseren Sicherheits-Headern (28.11.2026, CS 1)

Dieselbe Testseite, diesmal mit genau den Headern, die `app/main.py` setzt (`X-Content-Type-Options: nosniff`,
`X-Frame-Options: DENY`, `Referrer-Policy: same-origin`), also **ohne** Isolation der Seite
(`Cross-Origin-Opener-Policy`, `Cross-Origin-Embedder-Policy`). Beitritt als Host mit `DE,NL`.

- **Beitritt geht ohne Isolation**, ohne Fehler in der Konsole. `crossOriginIsolated` ist `false`, es gibt kein
  `SharedArrayBuffer`. Ohne Isolation zeigt das SDK höchstens drei andere Videos und das eigene; für zwei
  Personen reicht das. Wir setzen COOP und COEP also nicht und ändern an unseren Headern nichts.
- **Nicht getestet:** Bild und Ton in diesem Modus, weil der Test-Browser keine Kamera freigibt. Das prüft
  CS 1 mit zwei Fenstern auf `http://localhost:5180/?mode=app`.
- **Wohin der Browser Verbindungen aufbaut:**

| Adresse | Wofür | Ort |
|---|---|---|
| `source.zoom.us/videosdk/2.6.0/lib/` | Programmdateien (Worker, WebAssembly) | CDN von Zoom |
| `zoom.us`, `us06das.zoom.us` | Anmeldung der Session mit dem Token | USA |
| `rwcfra.fra.zoom.us`, `rwcams.ams.zoom.us` | Zugang zum Medienserver | Frankfurt, Amsterdam |
| `us.telemetry.zoom.us`, `log-external-gateway.zoom.us` | Nutzungsdaten und Logs des SDK (rund 35 Anfragen in zwei Minuten) | USA |

- **Nutzungsdaten:** Das SDK schickt laufend Telemetrie an Zoom in den USA. In den Typen des SDK 2.6.0 gibt es
  keine Option, die das abschaltet. Das geht in Punkt 1 unten ein.
- **Content-Security-Policy:** Wir setzen heute keine. Kommt eine dazu, muss sie `source.zoom.us` (Skripte,
  Worker, WebAssembly) und `*.zoom.us` (Verbindungen, auch WebSocket) erlauben, aber nur auf der Call-Seite.
  Die Programmdateien liessen sich selbst ausliefern (`dependentAssets`), sie sind aber 68 MB pro Version. Wir
  bleiben beim CDN von Zoom.
- **Cookies und Herkunftsprüfung:** Das Token holt das Frontend mit einem gewöhnlichen POST an unsere eigene
  Adresse; Cookie (`SameSite=Lax`, nur unser Host) und Origin-Prüfung passen. Mit Zoom spricht der Browser nur
  mit dem Token, unser Cookie geht nicht an Zoom. `X-Frame-Options: DENY` stört nicht, das Toolkit braucht
  kein iframe.

## Die Erweiterung

Pro Session ein Videocall in der App, auf einer eigenen HTML-Seite `/call.html?session=<id>`. Eigene Seite,
weil das UI Toolkit sein eigenes React 18 und globale Styles mitbringt; so bleiben sie von allen anderen Seiten
fern, und die 6 MB Code lädt nur, wer dem Call beitritt.

**Ablauf**
1. Ab 15 Minuten vor Beginn (seit #76, vorher 10) zeigt die Session-Seite den Knopf «Join the call», wenn im Setup «Online» und
   «Video call in Sankt Ready» gewählt ist. Daneben bleibt alles wie heute: ein eingefügter Teams-, Zoom- oder
   Meet-Link, der Teams-Knopf aus PR #16 oder ein Ort.
   Vor dem ersten Beitritt zeigt die Seite einmal einen Hinweis, was an Zoom geht, mit dem Teams-Link als
   Alternative (siehe Punkt 1 unten).
2. Das Frontend holt beim Backend ein Token: `POST /api/bookings/{id}/call-token`.
3. Das Backend prüft:
   - Nur die zwei Teilnehmenden einer aktiven Buchung bekommen ein Token.
   - Keine der beiden Personen ist gesperrt (FR-28).
   - Nur von 15 Minuten vor Beginn bis 30 Minuten nach dem geplanten Ende.
   - Höchstens 60 Tokens pro Person und Stunde (zweite Review von #34 durch CS 2).
   - **Nicht** geprüft wird, ob beide dem Setup zugestimmt haben (FR-12), mit Absicht (Review PR #23 durch
     CS 2): Zustimmen geht nur bis zum Beginn. Würde der Call darauf warten, sperrte eine Änderung kurz vor
     Beginn ihn endgültig. Sessions, die mehr als 24 Stunden im Voraus gebucht sind, storniert FR-12 ohnehin,
     wenn nicht beide zugestimmt haben; die Session-Seite zeigt, wer noch zustimmen muss.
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
nur den beiden bekannt, und ein Token gibt es frühestens 15 Minuten vor Beginn.

**Was wir bewusst weglassen:** keine Aufzeichnung, keine Transkription, kein Speichern von Chat oder Inhalten
bei uns. Gespeichert wird bei uns nur der Name der Session und, wann jemand den Hinweis zu Zoom bestätigt hat.

**Was Zoom bekommt** (als Auftragsverarbeiter): Ton, Bild, geteilte Bildschirme und Chat während des Calls,
den angezeigten Vornamen, die IP-Adressen und Gerätedaten der beiden Personen sowie die Dauer. Dazu schickt das
SDK aus dem Browser Nutzungsdaten und Logs an Server in den USA (Test vom 28.11.2026). Das gehört in den
Datenschutzhinweis.

**Konto und Schlüssel:** CS 1 hat das Zoom-Konto für das Video SDK angelegt (Pay as you go, ohne Grundgebühr,
ohne Kreditkarte) und behält das Budget im Blick. Im Konto sind nur Deutschland und Niederlande aktiviert.
SDK-Key und SDK-Secret setzt CS 1 als Secret in Azure; sie kommen nie ins Repo.

**Kosten:**
- Laut Preisliste 10 000 Minuten pro Monat gratis, danach 0,0035 $ pro Minute. Das Konto zeigt 20 Credits
  Gratisnutzung.
- Zoom zählt pro teilnehmende Person (Nachtrag 9.12.2026, laut Doku des Build-Dashboards: «Session minutes» sind
  die Summe der Verbindungsminuten aller Teilnehmenden). Bei 60 Minuten zu zweit reicht das für etwa 80 Sessions
  im Monat; für Kurs und Demo genug.
- Nach den ersten Test-Minuten zeigte das Dashboard noch keine Nutzung; es aktualisiert sich nur einmal am Tag
  (12:00 GMT). Wie die Credits mit den Minuten zusammenhängen, sieht CS 1 dort nach einem längeren Test nach.
- Keine Kreditkarte hinterlegt, also kann Zoom nichts belasten. Was passiert, wenn das Gratiskontingent
  aufgebraucht ist, sieht CS 1 im Konto nach; für diesen Fall bleibt der Teams-Link.

**Umsetzung (28.11.2026):**
- Backend: `app/api/call.py` (Token-Route), `app/services/video_call.py` (Zeitfenster, Token), Feld `video_call`
  im Setup, Migration `c3e8a1f05b92`; Tests in `tests/api/test_call.py`.
- Frontend: Wahl «Video call in Sankt Ready» oder «Meeting link» unter «Online», «Join the call» auf der
  Session-Seite, `frontend/call.html` mit `src/pages/call.tsx`.
- Ohne `ZOOM_SDK_KEY` und `ZOOM_SDK_SECRET` bietet das Setup den Call nicht an (lokal und in der CI).
- Lokal getestet: Setup mit Call speichern, Hinweis, Vorschau, Beitritt, Verlassen zurück zur Session-Seite.
- Styles (Review PR #23 durch CS 2): Unsere globalen Styles liegen in Cascade-Layern, die des Toolkits nicht,
  also gewinnt das Toolkit, wo beide etwas setzen. Gemessen am 29.11.2026 (berechnete Styles aller
  Toolkit-Elemente mit und ohne unser CSS, in Vorschau, Call und Chat): Nur die Farbe des Fokus-Rings und die
  Hand als Mauszeiger auf Auswahlfeldern kamen durch. `src/call.css` setzt beide im Toolkit zurück; danach
  unterscheidet sich nur noch der Titel.
- Migrationen (Review PR #23 durch CS 2): Diese und die Kalender-Migration aus #14 hängen am selben Stand.
  Der PR, der später gemergt wird, hängt seine an die des anderen; `tests/db/test_migrations.py` schlägt
  sonst an, weil es zwei Heads gibt.
- Titel im Call: Das Toolkit zeigt den Namen der Zoom-Session. Der bleibt zufällig, weil lokale Datenbanken
  und die echte dasselbe Zoom-Konto nutzen und Buchungsnummern sich wiederholen; mit einer Nummer als Name
  landeten Buchung 1 lokal und Buchung 1 live im selben Call. Statt des Namens zeigt `src/call.css` «Mock
  interview with <Vorname>».

**Rückmeldung CS 1 nach eigenem Test (30.11.2026), umgesetzt:**
- **Vorauswahl:** «Online» heisst bei einem neuen Setup jetzt «Video call in Sankt Ready», nicht «Meeting link».
  Wer von «In person» zurück auf «Online» wechselt und noch keinen Link hat, landet wieder beim Call.
- **Join gut sichtbar:** Ab 15 Minuten vor Beginn (#76) steht zuoberst auf der Übersicht und auf der Session-Seite
  ein farbiger Block «Your call with <Vorname> is open» mit grossem «Join the call»
  (`src/components/join-call.tsx`), dazu ein Knopf im Eintrag der Übersicht. Die Übersicht bekommt dafür
  `video_call`, `call_opens_at` und `call_closes_at` pro Session (Test in `tests/api/test_call.py`).
- **Keine Zwischenseite:** Wer den Hinweis zu Zoom schon akzeptiert hat, kommt direkt zur Vorschau.
- **Eigene Vorschau** (`src/components/call-preview.tsx`): Die Vorschau des Toolkits passte nicht zur App.
  Zoom bietet keine andere an; das helle Theme des Toolkits machte in der Vorschau nur die Auswahlfelder
  unlesbar. Unsere nutzt die Bordmittel des Browsers (`getUserMedia` fürs Bild, ein `AudioContext` für den
  Pegel): Kamerabild, Pegel des Mikrofons, Wahl von Kamera und Mikrofon, beide ein- und ausschaltbar. Vor
  «Join» geht nichts an Zoom. Danach tritt das Toolkit ohne seine Vorschau bei, und `applyChoice` setzt die
  Wahl über Zooms Client (`window.zmClient`, siehe Review CS 2 unten): die Kamera gleich, das Mikrofon,
  sobald der Ton verbunden ist. Die Geräte-IDs sind die des Browsers, dieselben, die Zoom verwendet. Den Ton verbindet das Toolkit mit
  einer eigenen Frage («Join audio?»), weil Browser Ton erst nach einem Klick starten. Das CSS des Toolkits
  lädt erst beim Beitritt: Es liegt ausserhalb unserer Cascade-Layer und hätte die Vorschau umgestylt.
  Die erste Fassung mit den Vorschau-Spuren des Video SDK zeigte im Test von CS 1 kein Bild: Die Kamera
  startete zweimal kurz nacheinander (zuerst ohne Gerät, dann mit dem gefundenen), und ein Fehler des
  Mikrofons blendete auch das Bild aus. Jetzt hält jede Änderung die alte Aufnahme an, bevor die neue
  beginnt, und Kamera und Mikrofon haben je eine eigene Meldung mit dem Grund (z. B. von einer anderen App
  belegt).
- **Ganze Fläche und Vollbild:** Der Call füllt das Fenster; «Full screen» schaltet die Seite in den
  Vollbildmodus des Browsers, ohne ihren Kopf, «Exit full screen» oder Esc zurück (nicht auf dem iPhone, Safari hat dort keine Fullscreen
  API). Das Toolkit braucht einen Container mit fester Höhe; mit Flexbox allein blieb sein Inhalt 300 px hoch.
  Im Vollbild steht «Exit full screen» in einer eigenen Leiste über dem Call: Über dem Call lag der Knopf auf
  dem Ansicht-Symbol des Toolkits und war kaum zu sehen (Test CS 1). Die beiden Knöpfe erzwingen ihr Aussehen
  (`!` von Tailwind), weil das CSS des Toolkits nach dem Beitritt Knöpfe zurücksetzt.
- **Gewählte Geräte und Kamera an:** Im Test von CS 1 nahm der Call das Standardmikrofon und begann mit
  ausgeschalteter Kamera. Grund: Das Toolkit gibt Zooms Client (`getClient`) nur im Debug-Modus heraus; ohne
  ihn kam die Wahl der Vorschau nie an. Jetzt:
  - Die Vorschau legt Kamera und Mikrofon dort ab, wo das Toolkit seine eigene Wahl speichert
    (`localStorage`, `activeCameraDeviceId` und `activeMicrophoneDeviceId` mit Namen; im Code des Toolkits
    2.6.0-1 gefunden, nach einem Update prüfen). Das Toolkit tritt damit direkt mit diesen Geräten bei.
  - Zooms Client für `applyChoice`: zuerst mit `debug: true` und `getClient`, nach der Review von CS 2 ohne
    Debug über `window.zmClient` (unten). `applyChoice` schaltet damit die Kamera ein und wählt das Mikrofon,
    sobald der Ton verbunden ist (zweimal pro Sekunde nachgesehen). Zooms Funktionen melden Fehler als
    Rückgabewert; jeder wird geprüft und gemeldet («Video call: … failed»).
- **Getestet:** Kamera, Mikrofon und Vollbild von CS 1 in Chrome mit echten Geräten (30.11.2026); im
  eingebauten Browser ohne Geräte: Vorschau, Ein- und Ausschalten, Beitritt, Höhe des Calls, Join-Blöcke,
  Vorauswahl.

**Review CS 2 zu PR #34 (30.11.2026), umgesetzt:**
- **Kein Debug mehr:** Die Regel in `call.css`, die mit Debug die roten Hinweise ausblendete
  (`.text-red-500`), traf im Toolkit 34 Stellen: auch «Leave session» im Menü des roten Knopfs (wer nicht
  Host ist, kam nicht mehr aus dem Call), die Symbole für stummes Mikrofon, Kamera aus und schlechtes Netz,
  Fehler in Meldungen. Debug zeigte ausserdem «(WebRTC)», einen Info-Block und Knöpfe für die Auflösung.
  Jetzt ohne `debug` und ohne die Regel; den Client setzt das Toolkit bei «Connected» als `window.zmClient`
  (im Bundle 2.6.0-1 gefunden, nicht dokumentiert, nach einem Update prüfen). `applyChoice` wartet darauf,
  bis die Session verbunden oder geschlossen ist (zweite Review, unten).
- **Mikrofon nie kurz offen:** `audio.muteEntry` (im Toolkit vorhanden, nicht in seinen Typen) ist
  `true`, wenn das Mikrofon in der Vorschau aus war: Der Ton verbindet sich stumm. Vorher war es bis zu einer
  Sekunde offen, bis `applyChoice` stumm schaltete; dieser Rückfall ist nach der zweiten Review weg (unten).
- **Vollbild für die ganze Seite:** Das Toolkit öffnet Menüs und Dialoge («Leave», «End for all») am Ende
  der Seite, ausserhalb des Calls. Im Vollbild nur des Calls wären sie unsichtbar gewesen. Jetzt geht
  `document.documentElement` ins Vollbild, der Kopf der Seite verschwindet, die eigene Leiste bleibt.
- **Kein falscher Konflikt im Setup:** Die Vorauswahl «Video call» zählte als eigene Änderung, sobald noch
  nichts gespeichert war. Schlug die andere Person in der Zwischenzeit etwas vor, hiess es «changed the
  setup in the meantime», und «Agree» war gesperrt. Jetzt wird gegen den eigenen Ausgangspunkt des
  Formulars verglichen.
- **Join nur, wo das Token kommt:** `call_available` in Übersicht und Setup (Zoom-Keys und keine Sperre,
  dieselben Prüfungen wie beim Token, `can_join_calls`); sonst steht «not available right now» statt
  «Join» (Test in `tests/api/test_call.py`).
- **Token frisch beim Beitritt** (überholt durch die Sicherheitsreview zu #37 unten: «Join» holt jetzt immer
  ein neues Token): Das Token kam schon mit der Vorschau (so meldet der Server früh, wer nicht beitreten
  darf). War es beim Klick auf «Join» älter als 20 Minuten, holte die Seite ein neues; es lebt 30 Minuten.
  Weiter gültig: Das «Retry» des Toolkits nach einem Abbruch nimmt weiter das Token vom Beitritt; nach
  dessen Ablauf führt «Back to the session» und erneutes «Join» zu einem neuen.
- **Vorschau:**
  - Anfragen an Kamera und Mikrofon laufen je nacheinander (eine Anfrage lässt sich nicht abbrechen).
  - Die Gerätelisten werden nach jeder Aufnahme und bei `devicechange` neu gelesen; so füllen sie sich
    auch, wenn es nur ein Mikrofon oder nur eine Kamera gibt.
  - Ohne gewähltes Gerät gilt das Standardgerät des Browsers.
  - Der `AudioContext` wird fortgesetzt, falls der Browser ihn pausiert startet (sonst beim ersten Klick).
  - Im Hintergrund-Tab und während des Beitritts sind Kamera und Mikrofon frei, die Wahl ist dann
    gesperrt.
- **Barrierefreiheit:**
  - Die Knöpfe heissen fest «Microphone» und «Camera»; `aria-pressed` sagt, ob an.
  - Die Fehler haben `role="alert"`.
  - Der pulsierende Punkt läuft nur ohne «Bewegung reduzieren».
- **Abmelden** löscht die Gerätenamen im `localStorage` (`forgetCallDevices`).
- **Stil:** `join-call.tsx` und `lib/call.ts` ohne Semikolons wie der Rest.
- **Getestet:**
  - CS 1 in Chrome mit echten Geräten (30.11.2026): Mit Mikrofon aus in der Vorschau bleibt es beim
    Beitritt stumm, die Kamera ist im Call an, und das Menü des roten Knopfs ist im Vollbild sichtbar.
  - Im eingebauten Browser:
    - «Leave Session» steht im Menü, und es gibt keine Debug-Hinweise.
    - Der Client kommt ohne Debug.
    - Das Layout im Vollbild ist nur simuliert geprüft.
    - Ein Vorschlag der anderen Person erscheint ohne falschen Konflikt.

**Zweite Review CS 2 zu PR #34 (01.12.2026):** freigegeben; die kleinen Punkte sind im PR umgesetzt.
- **Standardkamera ausgesteckt:** Die Vorschau vergisst Geräte, die nicht mehr in den Listen stehen, ob
  gewählt oder Standard des Browsers. Endet eine Aufnahme (`ended`, z. B. ausgesteckt), startet sie neu, mit
  dem neuen Standardgerät. Vorher ging die alte ID in den Call, und die Kamera blieb dort aus.
- **Warten auf Zooms Client:** `applyChoice` sieht zehnmal pro Sekunde nach, bis die Session verbunden ist,
  wie lange das auch dauert, oder bis sie geschlossen wird. Vorher höchstens 30 Sekunden: Auf einer
  langsamen Verbindung blieb die Kamera aus, nur mit einer Warnung in der Konsole.
- **Die ersten Sekunden im Call:** Beim Mikrofon setzt `applyChoice` nur noch das Gerät, und nur, wenn ein
  anderes aktiv ist. Stumm oder nicht stellt `muteEntry` schon beim Beitritt richtig (im Bundle
  nachgesehen: Das Toolkit ruft `startAudio({ mute: muteEntry })`). Vorher schaltete `applyChoice` 500 ms
  nach dem Ton gemäss Vorschau um und überstimmte, wer in diesem Moment im Toolkit umschaltete. Die Kamera
  wird nur gewechselt, wenn eine andere aktiv ist.
- **Gerätenamen nach dem Ende der Sitzung:** `forgetCallDevices` läuft auch, wenn das Abmelden scheitert,
  bei einem 401 während der Sitzung (`forgetUserOnSessionEnd`), beim Laden ohne Sitzung (`useMe`) und auf
  der Call-Seite vor dem Weg zum Login. Es löscht auch den Speicher des SDK mit einer Geräte-ID von Zoom
  (`zoom-local-storage`, als Schlüssel base64-kodiert; in der Kopie des SDK im Toolkit 2.6.0-1 gefunden, nach
  einem Update prüfen; die Version korrigiert nach der Review von CS 2 zu #43, unten).
- **Limit für Tokens:** höchstens 60 pro Person und Stunde (`rate_limit.call_tokens_by_student`), jede
  Anfrage zählt, darüber 429. Ein Laden der Call-Seite holte eines, «Join» nach 20 Minuten ein zweites
  (überholt: seit der Sicherheitsreview zu #37 holt «Join» immer eines, unten).
- **Tests:** `call_available` ist ohne Videocall für beide `false` (noch kein Setup, Meeting-Link, vor Ort);
  das Limit gilt pro Person.
- **Getestet:** CS 1 in Chrome mit echten Geräten (01.12.2026), Anna und Ben lokal in zwei Fenstern, alles
  wie erwartet:
  - Standardkamera in der Vorschau ausgesteckt: Das Bild kommt von der eingebauten Kamera, im Call ist die
    Kamera an.
  - Gedrosselte Verbindung: Die Kamera geht an, sobald der Call verbunden ist.
  - Mikrofon in den ersten Sekunden: Im Toolkit gleich nach «Join audio» eingeschaltet, bleibt es an; ohne
    Zutun ist es an oder stumm wie in der Vorschau; das gewählte Mikrofon ist aktiv.
  - Kamera aus in der Vorschau bleibt im Call aus.
  - Gerätenamen und Speicher des SDK sind nach dem Abmelden weg, ebenso nach gelöschtem Session-Cookie.

**Sicherheitsreview CS 2 zu PR #37 (01.12.2026), umgesetzt:** zwei Punkte zur Call-Seite, in einem eigenen
PR statt als Issue.
- **Token bei jedem «Join» neu:** «Join» nahm bisher das Token der Vorschau, solange es jünger als 20 Minuten
  war. Wer sich in einem anderen Tab abmeldete oder in der Zeit gesperrt wurde, konnte im offenen Call-Tab
  noch bis zu 20 Minuten beitreten, ohne dass der Server nochmals prüfte. Jetzt holt «Join» immer ein neues
  Token. Das Token der Vorschau bleibt als frühe Prüfung, wer beitreten darf (Zeiten, Hinweis, Sperre), und
  dient nicht mehr zum Beitreten (seit dem Re-Review von #62 ein Check ohne Token, unten). Ein 401 führt wie
  beim Laden der Seite zum Login (vorher «Please log in.» mit dem Knopf zurück zur Session). Pro Versuch
  zählen zwei Tokens: Das Limit von 60 pro Stunde lässt 30 Versuche. Das Token der Vorschau kommt weiterhin in
  den Browser und gilt 30 Minuten, ebenso das von «Join»: Wer eines absichtlich aus den Entwicklertools
  kopiert, kommt damit auch nach dem Abmelden noch in die eigene Session. Das ist dieselbe Lücke wie bei
  «Storno während eines Calls» (oben; Zoom kann ein Token nicht zurückziehen). Geschlossen ist der Fall, der
  ohne Absicht passiert: der offene Tab nach dem Abmelden (Review von CS 2 zu #43).
- **Daten des SDK im `sessionStorage`:** Nach dem Beitritt legt das SDK einen Eintrag `zoom-storage-<mid>`
  an (`mid`: Zooms Meeting-ID aus der Antwort auf den Beitritt), darin u. a. ein Meeting-Token von Zoom und
  der Name. Der Schlüssel ist base64-kodiert wie `zoom-local-storage`, URL-sicher und ohne `=` (im Bundle
  dieselbe Funktion für beide). Zoom löscht den Eintrag beim Verlassen selbst (`leaveMeeting`,
  `endMeeting`). Er bleibt, wenn die Seite während des Calls verlassen wird (Neuladen, «Back to the
  session»). `forgetCallDevices` löscht jetzt auch jeden Schlüssel im `sessionStorage`, dessen dekodierter
  Name mit `zoom-storage-` beginnt. Der `sessionStorage` gilt nur im eigenen Tab: Ein Abmelden in einem
  anderen Tab erreicht ihn erst beim nächsten 401 in diesem Tab oder wenn der Tab geschlossen wird. In der
  Kopie des SDK im Toolkit 2.6.0-1 gefunden, nach einem Update prüfen (Version korrigiert, unten).
- **Geprüft:** Die Dekodierung mit Schlüsseln, wie das SDK sie bildet (in Node nachgebaut), auch mit `-` und
  `_` im Schlüssel; andere Schlüssel wie `zoom-local-storage` oder `_sp_tab_id` bleiben. Danach von CS 1 in
  Chrome mit echtem Call getestet (01.12.2026): funktioniert.

**Review CS 2 zu PR #43 (01.12.2026):** freigegeben; die Kleinigkeiten sind im PR umgesetzt.
- **Version:** Was läuft, ist die Kopie des SDK im Toolkit 2.6.0-1 (SDK 2.6.0, in
  `videosdk-ui-toolkit.min.esm.js`). Das Paket `@zoom/videosdk` 2.6.10 liegt nur als Abhängigkeit des
  Toolkits daneben; das Bundle des Toolkits importiert es nicht. Kommentare und ADR zeigen jetzt aufs
  Toolkit; die alte Regel mit 20 Minuten ist oben als überholt markiert.
- **Daten im `localStorage`:** Alle Schlüssel nachgesehen, die die Kopie im Toolkit schreibt.
  `forgetCallDevices` löscht jetzt auch:
  - `laplace-device-id` und `laplace-uuid`: zufällige IDs der Nutzungsdaten an Zoom, dieselbe Art Daten wie
    `zoom-local-storage`; der Schlüssel ist ebenfalls base64-kodiert, hier aber Standard-base64 mit `=`,
    oder im Klartext, wenn das scheitert;
  - `probing_rid`: Zooms Tracking-ID des letzten Verbindungstests;
  - `epr_suggested`: die zuletzt im Chat benutzten Emojis.

  Es bleiben `theme`, was der Browser kodieren kann (`webcodec…`) und ob WebRTC durchkommt; das gilt für
  alle an diesem Gerät gleich. Name und Avatar schreibt das Toolkit nur aus seiner eigenen Vorschau, die bei
  uns aus ist.
- **«Try again» beim Join:** Kommt das Token für «Join» nicht, weil die Verbindung fehlt (auch 502 und 504
  vom Gateway) oder es zu viele Versuche sind (429), bleibt die Vorschau mit der Meldung, und der Knopf
  heisst «Try again». Kamera und Mikrofon gehen in der Vorschau wieder an. Alles andere (Sperre, Ende des
  Fensters, 503 ohne Zoom-Keys) führt wie bisher zur Fehlerseite, ein 401 zum Login.
- **Token im Browser:** dazu ein Satz oben, beim neuen Token für jedes «Join».
- **Getestet** im eingebauten Browser mit einem nachgebauten Backend (ohne Zoom; Kamera und Mikrofon dort
  blockiert):
  - ohne Verbindung, bei 429 und bei 502 bleibt die Vorschau, mit der Meldung und «Try again»;
  - bei 409 («The call has ended.») kommt die Fehlerseite;
  - bei 401 geht es zum Login, und `forgetCallDevices` hat alle Schlüssel oben gelöscht, auch
    `zoom-storage-<mid>` im `sessionStorage`; `theme`, `_sp_tab_id` und fremde Schlüssel bleiben.

  Danach von CS 1 in Chrome mit echtem Call und echten Geräten getestet (05.12.2026, `main` nach #47), alles
  wie erwartet:
  - Beim Beitritt zwei Anfragen an `call-token` (Laden der Seite und «Join»), beide 200.
  - Nach Neuladen im Call steht im `sessionStorage` ein Schlüssel, der dekodiert `zoom-storage-…` heisst.
    Nach dem Abmelden in diesem Tab ist er weg, ebenso im `localStorage` die Gerätenamen,
    `zoom-local-storage`, `laplace-device-id`, `laplace-uuid`, `probing_rid` und `epr_suggested`.
  - Abmelden in einem zweiten Tab, dann «Join» in der Vorschau: 401 auf `call-token`, weiter zum Login.
  - Netzwerk in den DevTools auf «Offline», dann «Join»: Die Vorschau bleibt, mit der Meldung und «Try
    again».

**Re-Review CS 2 zu #62 (07.12.2026), umgesetzt:** Die Vorschau holt kein Token mehr. Seit A12 zählt das erste
Token als Beitritt (`call_joins`): Wer es vor 15 Minuten nach Beginn holt, kann nicht als No-Show gemeldet
werden. Mit dem Token der Vorschau galt schon als beigetreten, wer die Call-Seite nur öffnete und wieder
schloss. Jetzt fragt die Vorschau `POST /api/bookings/{id}/call-check`: dieselben Prüfungen wie das Token
(Zeiten, Hinweis, Sperre, Zoom-Keys) und der Hinweis wird gespeichert, aber ohne Token, ohne Zoom-Thema und
ohne Beitritt; die Antwort bringt nur den Vornamen für die Vorschau. Das Token kommt erst mit «Join», wie seit
der Review zu #37 frisch geprüft. Der Check zählt wie ein Token auf das Limit von 60 pro Stunde; pro Versuch
also weiter zwei Anfragen, aber nur noch ein Token im Browser. Das Token sperrt zuerst die Person, dann die
Buchung, wie das Annehmen einer Verschiebung (sonst Deadlock auf Postgres, Threat Model A12). Getestet in
`tests/api/test_call.py` und im eingebauten Browser mit Platzhalter-Schlüsseln (bis zur Vorschau nur
`call-check`, kein Beitritt in der Datenbank; «Join the call» holt das Token und speichert ihn).

## Stand der offenen Punkte (28.11.2026)

1. **NFR-5:** von CS 1 freigegeben und umgesetzt (Hinweis vor dem ersten Call). Nachtrag 9.12.2026: Zooms DPA
   (Version November 2024) gelesen, Zoom unter dem Swiss-U.S. DPF aktiv; das DPA gilt laut Zoom für alle Kunden
   über die Nutzungsbedingungen, ausdrücklich auch für Entwickler (Runbook, Abschnitt «Videocall»).
2. **Zählung der Minuten:** pro Person (Nachtrag 9.12.2026, siehe Kosten); offen nur noch die Credits.
3. **Konto:** erledigt. Keine Kreditkarte nötig, CS 1 verwaltet Konto und Budget.
4. **Browser und Sicherheits-Header:** erledigt, siehe Test vom 28.11.2026. Es geht ohne Isolation und ohne
   Änderung an unseren Headern. Bild und Ton ohne Isolation hat CS 1 mit zwei Fenstern geprüft.
5. **Report:** von CS 1 freigegeben; der Text unten kommt in den Report.
6. **Von Hand geprüft (CS 1, 28.11.2026):** zwei Personen im selben Call, Wiederverbinden nach Verlassen und
   nach einem Netzunterbruch. Die Zoom-Keys sind in Azure gesetzt. **Call über 30 Minuten auf `sanktready.ch`
   geprüft (CS 1, 11.12.2026):** zwei Personen in Session 24, die Seite ohne Neuladen von 08:26 bis 09:02; das
   Token lief um 08:56 ab, beide blieben verbunden, ohne neue Meldung in der Konsole. Zoom prüft das Token also
   wie dokumentiert nur beim Beitritt. Eine Seite war das Browser-Pane von Claude Code ohne Kamera und Mikrofon:
   geprüft ist die Verbindung, nicht Bild und Ton über die ganze Zeit.

### Punkt 1: NFR-5

NFR-5 verlangt, dass die Daten in der Schweiz oder der EU liegen. Alles, was Sankt Ready speichert, erfüllt das
weiterhin (Runbook, Abschnitt NFR-5). Der Videocall war beim Entscheid die einzige Stelle, an der Daten die EU
verlassen können; seit #48 (2.12.2026) kommen Antworten auf Kalender-Einladungen und auf Mails der App dazu, die
über Forward Email in den USA laufen (seit #66 an die App, die davon nur eine Ablehnung als Markierung behält).
Den Call behandeln wir als **freiwillige Erweiterung mit Hinweis**, nicht als Teil des Kerns:

- **Ton, Bild, Bildschirm und Chat** laufen über Zoom-Server in Frankfurt und Amsterdam (getestet). Bei uns wird
  nichts davon gespeichert, und es gibt keine Aufzeichnung.
- **Was in die USA geht:** Konto und Abrechnung des Zoom-Kontos (Daten von CS 1, nicht von Studierenden) sowie
  die Nutzungsdaten und Logs des SDK aus dem Browser: IP-Adresse, Gerät, Browser, Verbindungsqualität, Name der
  Session und der angezeigte Vorname. Abschalten lässt sich das im SDK nicht.
- **Grundlage:** Zoom ist Auftragsverarbeiter. Wie beim Brevo-DPA legt CS 1 Zooms Auftragsverarbeitungsvertrag
  (DPA) ab und prüft, ob Zoom unter dem EU-US Data Privacy Framework zertifiziert ist. Beides kommt ins Runbook
  (erledigt am 9.12.2026: Grundlage für die USA sind die Standardvertragsklauseln und das Swiss-U.S. DPF).
- **Freiwillig:** Niemand muss den Call nutzen. Vor dem ersten Beitritt zeigt die App einmal pro Person diesen
  Hinweis; erst mit «Accept and join» geht es weiter:

  > The video call runs on Zoom. Audio and video go through Zoom servers in Germany and the Netherlands and are
  > not recorded. Zoom, a US company, also receives connection and device data (such as your IP address) and
  > processes it in the US. If you prefer not to use Zoom, agree on a Teams link with your partner in the setup
  > instead.

- **Wortlaut für den Report** (ergänzt mit #48 um die Antworten auf Einladungen und auf Mails der App, dazu
  Fehler-Logs und Grundlage von Forward Email, Reviews CS 2; mit #66 um den Webhook an die App):

  > NFR-5 applies to all data that Sankt Ready stores and processes: the database, the logs and the mail
  > delivery stay in the EU. Two exceptions involve the US. The optional in-app video call (an extension of
  > FR-11) uses the Zoom Video SDK. Audio and video are routed through Zoom's data centres in Germany and the
  > Netherlands; connection and usage data go to Zoom in the US. Students are told this before they join and can
  > use a Teams link instead. Replies to the no-reply address, whether a calendar app answers an invitation or a
  > student answers one of the app's e-mails, pass through Forward Email, a US mail service, which hands them
  > to Sankt Ready. Sankt Ready only reads whether an invitation was declined, keeps nothing but that mark on
  > the booking and discards everything else. Forward Email handles the mail in memory only, but keeps logs
  > of rejected mail (sender, recipient and subject, no content) for seven days. Forward Email is not certified
  > under the Data Privacy Framework, and without an account its data processing agreement does not apply, so
  > this transfer to the US has no legal basis; the group accepts it as a residual risk.

### Punkt 5: Report

Der Call ist kein neues FR, sondern eine **Erweiterung von FR-11**. Im Report kommt er zu FR-11 und in den
Abschnitt mit den Entscheiden und Erweiterungen der Gruppe, nicht als Änderung einer bestehenden Anforderung.

> **FR-11, extension (in-app video call):** For online sessions, students can also choose "Video call in
> Sankt Ready". From 15 minutes before the start, both participants can join the call directly on the session
> page, without creating a meeting elsewhere. The call uses the Zoom Video SDK; nothing is recorded or stored by
> Sankt Ready. The existing options remain: a location, any meeting link, or the button that pre-fills a new
> Teams meeting. The Teams link is also the fallback if the video call is unavailable.

## Betrachtete Alternativen

| Option | Vorteile | Nachteile |
|---|---|---|
| **Nur Teams-Link (PR #16), bleibt als Ausweichmöglichkeit** | gratis, alle HSG-Studierenden haben Teams, Vertrag der HSG mit Microsoft, Formular vorausgefüllt | Umweg über Teams, Link von Hand ins Setup kopieren |
| **Zoom-Meeting mit der HSG-Lizenz** | gratis, keine Zeitgrenze, Vertrag der HSG mit Zoom (Datenstandort ist Sache der HSG), geht schon heute | Zeit und Partner von Hand eintragen, Link von Hand kopieren; gegenüber dem Teams-Knopf kein Gewinn, daher nicht weiter verfolgt (ein eingefügter Zoom-Link geht trotzdem) |
| **Zoom Video SDK (diese Erweiterung)** | Call direkt in der App wie bei CaseCoach, gratis bis 10 000 Minuten, fertige Oberfläche, Medien über Frankfurt (getestet) | neuer Anbieter mit eigenem Konto, Kontodaten bei einer US-Firma, ein Secret mehr, etwa zwei Tage Arbeit |
| **Whereby Embedded** | Firma in Norwegen, laut Anbieter Daten in der EU, einfaches Einbetten | nicht getestet; Kosten und Gratiskontingent zu prüfen |
| **Daily (Video-API)** | ähnlich wie Zoom, 10 000 Gratisminuten, einfaches Einbetten | nicht geprüft, ob eine EU-Region im Gratisplan wählbar ist; US-Firma |
| **Eigener Server (Jitsi oder LiveKit) in Azure, Poland Central** | alles in unserer EU-Region, kein neuer Anbieter | braucht eine VM mit UDP-Ports (Container Apps reichen nicht), Betrieb und Updates bei uns, deutlich mehr als zwei Tage |
| **Zoom-Meetings über ein zentrales Konto** | echte Zoom-Links | 40 Minuten im Gratiskonto, ein Meeting gleichzeitig pro Host |
| **Google Meet über ein zentrales Konto** | echte Meet-Links | Besitzer muss eventuell im Raum sein, Prüfung der App durch Google |
| **Jitsi (meet.jit.si)** | kein Konto für Gäste | Moderator muss sich seit 2023 mit Google, GitHub oder Facebook anmelden |

## Folgen der Erweiterung

- Neuer Auftragsverarbeiter (Zoom): im Runbook unter NFR-5 eintragen mit DPA und den Nutzungsdaten in den USA,
  Datenschutzhinweis ergänzen, Hinweis vor dem ersten Beitritt (Punkt 1).
- Neue Secrets `ZOOM_SDK_KEY`, `ZOOM_SDK_SECRET` in Azure; lokal und in der CI bleibt der Call aus.
- Im Zoom-Konto bleiben nur Deutschland und Niederlande aktiviert; das gehört ins Runbook, weil ohne diese
  Einstellung die Calls über die USA laufen.
- Keine Änderung an unseren Sicherheits-Headern. Eine spätere Content-Security-Policy muss die Zoom-Adressen auf
  der Call-Seite erlauben.
- Der Teams-Link (PR #16) bleibt die Ausweichmöglichkeit, wenn Zoom ausfällt oder das Budget aufgebraucht ist.

## Quellen

- [Zoom Video SDK Rates](https://explore.zoom.us/docs/en-us/video-sdk-rates.html)
- [Zoom Video SDK: Authorization (JWT)](https://developers.zoom.us/docs/video-sdk/auth/): Felder, `geo_regions`
  (AU, BR, CA, CN, DE, HK, IN, JP, MX, NL, SG, US; nur wirksam, wenn im Konto aktiviert), `exp` 30 Minuten
  bis 48 Stunden
- [Zoom Developer Forum: Sessions laufen über US-Rechenzentren](https://devforum.zoom.us/t/all-our-users-are-in-slovakia-czechia-but-sessions-route-through-us-data-centers/145639)
- [Zoom und die DSGVO](https://www.zoom.com/en/trust/gdpr/)
- [Daily Pricing](https://www.daily.co/pricing/video-sdk/)
- [Jitsi: Authentication on meet.jit.si](https://jitsi.org/blog/authentication-on-meet-jit-si/)
