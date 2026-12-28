# Kalender (FR-31 bis FR-38)

- **Stand:** 2026-12-07, Antworten auf einen Vorschlag von #54, der nicht mehr offen ist (wie A12),
  Review und Approval von CS 2 zu #61, Review und Re-Review von CS 2 zu #60,
  Review und Re-Review von CS 2 zu #62 (eingefrorenes Setup, A12); davor 2026-12-02, #54 (neue Zeit
  oder Absage vorschlagen, Branch `cs1/session-proposals`) und #50 (bis zu 3 Kalender pro Person) und
  PR #14 mit der Review von CS 2
- **Owner:** CS 1 (Thierry)
- **Entscheid:** CS 1, 25.11.2026, nach dem Spike unten

## Warum ohne Anmeldung bei Microsoft oder Google

Spike vom 25.11.2026 (auch in `docs/plan-cs1.md`, Paket E): Das Azure-Abo liegt im Tenant
«Universitaet St.Gallen». Dort lesend abgefragt (`policies/authorizationPolicy`):

- Studierende dürfen keine Apps registrieren (`allowedToCreateApps: false`). Unsere App läge in einem
  fremden Tenant, ohne verifizierten Herausgeber.
- Zustimmen dürfen Studierende nur Apps verifizierter Herausgeber und nur für Rechte, die die HSG als
  «low impact» eingestuft hat (`microsoft-user-default-low`): `email`, `openid`, `offline_access`.
- `Calendars.Read`, `Calendars.ReadWrite` und Teams-Meetings über Microsoft Graph brauchen darum die Freigabe
  eines Admins der HSG-IT. Microsoft verlangt das seit Ende 2025 ohnehin standardmässig für Exchange- und
  Teams-Daten (Message Center MC1163922).
- «Publish a calendar» mit «Can view when I'm busy» bietet das Outlook der HSG an (geprüft von CS 1).

## Wie es funktioniert: drei Teile

| Teil | FR | Wie | Code |
|---|---|---|---|
| Einladungen per Mail | FR-36, FR-37 | Buchung: Einladung (iMIP `REQUEST`) an beide. Setup geändert oder neue Zeit angenommen (#54): Update mit höherer `SEQUENCE`. Storno (durch eine Person, beide im Einvernehmen oder den Tick-Job): `CANCEL`. Eine UID pro Buchung, darum ersetzt der Kalender seinen Eintrag. | `app/services/calendar.py`, `app/services/session_mail.py` |
| Eigener Feed | FR-36 (Zusatz) | Geheimer Abo-Link pro Person, `GET /api/feed/{token}.ics`, ohne Login (Kalenderprogramme können sich nicht anmelden). Gespeichert ist nur der Hash des Tokens; ein neuer Link stoppt den alten. Solange der Feed aktiv ist, lassen sich die Einladungen abstellen, sonst steht jede Session doppelt im Kalender. Der Kalender folgt der Einstellung auch für schon gebuchte Sessions (Review PR #14, CS 2, dritte Runde): Beim Abstellen entfernt je eine Mail den Eintrag aus der Einladung (`CANCEL`, die Session steht ja im Feed), beim Einschalten oder Stoppen des Feeds kommt für jede kommende Session ohne Eintrag die Einladung. Pro Buchung ist gespeichert, wer einen Eintrag aus einer Einladung hat (`owner_invited`, `booker_invited`); eine Absage geht an diese Personen, egal wie sie jetzt eingestellt sind. Markiert wird vor dem Versand, solange die Buchung gesperrt ist, damit ein gleichzeitiges Storno die Absage schickt; geht die Mail nicht raus, wird die Markierung zurückgenommen (vierte Runde), aber nur, solange seither keine neuere Version rausging (`calendar_sequence`): Die könnte den Eintrag gebracht haben, und eine Absage zu viel schadet nicht, eine fehlende schon (fünfte Runde). Ging eine Entfernung nicht raus, kommt die Markierung immer zurück. Der Feed-Link steht nicht im Access-Log: uvicorn schreibt `/api/feed/***`, auch bei `/api/feed//…`. | `app/api/calendar.py` |
| Kalender lesen | FR-31–34, FR-38 | Die Person fügt den Link eines veröffentlichten Kalenders ein (Outlook «Can view when I'm busy», Google «Secret address in iCal format», iCloud öffentlicher Kalender) und stimmt ausdrücklich zu. Bis zu 3 Kalender pro Person, je mit einem Namen nach Wahl (#50); belegt ist, wer in einem davon belegt ist. Ein Link wird sofort gelesen und danach alle 10 Minuten vom Tick-Job. Gespeichert werden nur Beginn und Ende belegter Zeiten der nächsten vier Wochen, pro Kalender. | `app/services/busy.py`, `app/api/calendar.py` |

**Seiten:** `/calendar` zum Verbinden der Kalender, für den Feed und die Einladungen. Seit #50 steht die Seite
im Kontomenü zwischen «Profile» und «Blacklist», nicht mehr in der Hauptleiste. Die Vorschläge (FR-33) und
der Hinweis bei Konflikten (FR-34) stehen auf «Publish slots» (`/slots`, #49, Weekly vom 2.12.2026).

### Einzelheiten

- **Outlook und Einladungen:** Outlook erkennt eine Einladung nur als `text/calendar; method=REQUEST` in
  `multipart/alternative`, ohne `Content-Disposition`. Das geht nur über SMTP (Brevo-Relay). Über die
  Brevo-API geht die Einladung als Anhang `invite.ics`; Gmail und Apple Mail lesen das als Einladung, Outlook
  zeigt nur die Datei. Siehe «Offen» unten.
- **FR-38:** Eine belegte Zeit, die genau eine eigene Session ist (die angenommene Einladung), zählt nicht.
- **FR-33:** Wöchentliche Fenster in Zürcher Zeit, dazu Format und Länge. Vorschläge im Raster der Länge,
  auf die Viertelstunde, ohne Überschneidung mit belegten Zeiten, eigenen Slots und eigenen Sessions; nach
  einem Konflikt wird die nächste Viertelstunde versucht. Kein Vorschlag endet nach «jetzt + 28 Tage», denn
  nur bis dann sind die belegten Zeiten bekannt (Review PR #14, CS 2, vierte Runde). Veröffentlicht wird über
  `POST /api/slots`, also mit allen Regeln von FR-4. Seit #49 (Weekly vom 2.12.2026) stehen Fenster und
  Vorschläge auf «Publish slots», nicht mehr auf der Kalenderseite; ohne verbundenen Kalender steht dort ein
  Hinweis mit Link auf die Kalenderseite. Track und Sprachen wählt man einmal für alle gewählten Vorschläge,
  wie beim einzelnen Slot.
- **FR-34:** Ein freier Slot, der mit einer belegten Zeit kollidiert, bekommt auf «Publish slots» einen dezenten
  Hinweis («Note: your calendar shows you busy then»). Keine Mail (Entscheid CS 1, 25.11.2026).
- **Hinweis beim Buchen** (Idee von CS 2, Review PR #14): Auf «Book a slot» bekommt ein freier Slot denselben
  dezenten Hinweis («Note: your calendar shows you busy then»), wenn der verbundene Kalender der suchenden
  Person dann belegt ist. Bekannt nur für die nächsten vier Wochen (FR-32); Buchen bleibt möglich.
- **Kalender lange nicht lesbar** (Idee von CS 2, Review PR #14): Konnte ein verbundener Kalender 24 Stunden
  lang nicht gelesen werden, zeigt die Übersicht einen Hinweis mit Link zur Kalenderseite; sonst gälten
  veraltete belegte Zeiten unbemerkt. Erkannt ohne eigene Spalte: `synced_at` des Kalenders bleibt beim
  letzten Erfolg stehen, `error` hält den Grund. Die Mail dazu kam von CS 2 in Paket H. Seit #50 gilt beides
  pro Kalender: Der Hinweis nennt jeden Kalender, der nicht lesbar ist, mit seinem Namen («Your calendar
  “Uni” has not been read since …»). Die Mail kommt einmal pro Person (Review von #60) und nennt jeden
  Kalender, der gerade nicht lesbar ist, auch einen, der noch keinen Tag ausfällt, mit Namen oder Host und
  seit wann, nie mit dem Link; danach bekommt keiner davon eine eigene Mail (Re-Review von #60).
- **Erinnerung im Eintrag** (Idee von CS 2, Review PR #14): Einladung und Feed enthalten einen Alarm 30 Minuten
  vor Beginn (`VALARM`), ohne zusätzliche Mail. Nicht jeder Kalender übernimmt den Alarm aus einer Einladung,
  manche nehmen ihre eigene Standard-Erinnerung; mit echten Postfächern zu prüfen (Offen, Punkt 2).
- **Antworten auf Einladungen** (#66, nach #46 und #48): Outlook, Gmail und Apple schicken «Angenommen» oder
  «Abgelehnt» an den Organisator `noreply@`, auch mit `RSVP=FALSE`. Forward Email gibt diese Mails per Webhook an
  `POST /api/calendar/replies` weiter (Runbook, DNS). Ausgewertet wird nur **«Abgelehnt»** (`PARTSTAT=DECLINED`):
  Outlook entfernt dann Eintrag und Erinnerung, und die Person hält die Session vielleicht für abgesagt. Sie
  bekommt eine Mail «Your mock interview with … still takes place» (absagen nur auf Sankt Ready, mit dem Preis
  nach FR-10), und die Session-Seite zeigt den Hinweis mit dem Knopf **«Add it to my calendar again»**
  (`POST /api/bookings/{id}/calendar-entry`: der Eintrag mit höherer `SEQUENCE`, auf den Limits der eigenen
  Mails wie das Einschalten der Einladungen; danach «Sent. Check your inbox.»). «Angenommen», «Vielleicht»
  und alles andere wird verworfen wie bisher. Eine Antwort storniert nie: Ein Klick im Kalender ist keine
  Absage nach FR-10.
  - **Markierung:** `owner_declined`, `booker_declined` pro Buchung. `owner_invited`/`booker_invited` bleiben
    wahr, anders als im Issue vorgeschlagen: Gmail und Apple behalten einen abgelehnten Eintrag, und ein Storno
    muss ihn weiter entfernen (in Outlook findet die Absage nichts, das schadet nicht). Eine gefälschte Antwort
    könnte so auch keinen Eintrag für immer im Kalender lassen. Die nächste Änderung des Setups schickt den
    Eintrag ohnehin an alle mit Eintrag; sie nimmt die Markierung zurück, ebenso eine angenommene neue
    Zeit (#54, beim Merge von `main` ergänzt), eine angenommene Änderung am eingefrorenen Setup (A12,
    `setup._apply_change`, beim Merge nach #62 ergänzt), der Knopf und das Ab- oder Einschalten der Einladungen
    (`calendar.set_entry`). Geht die Mail nicht raus, bleibt die
    Markierung, solange keine neuere Version rausging (`calendar.restore_decline`, wie `release_entry`).
  - **Echtheit:** Die URL steht öffentlich im TXT-Eintrag, und Forward Email signiert Webhooks nur im bezahlten
    Plan. Die App prüft darum die Mail selbst (`app/services/replies.py`), in dieser Reihenfolge:
    1. ein eigener `text/calendar`-Teil der Mail (nicht in einem Anhang und nicht in einer weitergeleiteten
       Mail, `message/*`) mit `METHOD:REPLY`, einem Termin und genau einem `ATTENDEE`, die UID in der Form
       einer Buchung dieser App;
    2. `ATTENDEE` eine Adresse auf `@student.unisg.ch`, «Abgelehnt», `From` dieselbe Adresse; Antworten von anderen
       Universitäten (Konten seit #120) verwirft die App, bis sie auch deren Signaturen prüft;
    3. eine gültige **DKIM-Signatur** von `student.unisg.ch` oder `unisg.ch` (Microsoft 365 der HSG signiert
       mit der Domain der Adresse, Schlüssel `selector1`/`selector2`, 1024 Bit) über `From`, `Content-Type`,
       `MIME-Version` und den ganzen Text (kein `l=`). Microsoft 365 der HSG signiert
       `From:Date:Subject:Message-ID:Content-Type:MIME-Version:X-MS-Exchange-SenderADCheck` mit
       `d=student.unisg.ch`, `s=selector1` (an einer Mail aus einem HSG-Postfach nachgesehen, 7.12.2026,
       Gmail: `dkim=pass`); ein fehlender Header gilt bei DKIM als
       leer signiert, also lässt sich auch keiner hinzufügen. Höchstens 3 Signaturen, je eine DNS-Abfrage;
    4. erst dann die Datenbank, unter der Sperre der Buchung: aktiv und nicht begonnen, `ATTENDEE` eine der
       beiden Personen mit Eintrag, `SEQUENCE` nicht höher als die letzte gesendete, noch nicht markiert.

    Die Signatur kommt vor der Datenbank (Review von #67): Ob die App den DNS fragt, verrät so nicht, wer mit
    wem eine Session hat, und gefragt wird immer nur die Domain der HSG. Eine Antwort auf eine ältere Version
    zählt: Die Zeit einer Session ändert sich nie, nur ihr Setup.
  - **Dieselbe Mail für Prüfungen und Signatur** (Review von #67 durch Luggias): Pythons `email` beendet eine
    Zeile auch an einem einzelnen CR, dkimpy nur an LF. Eine Zeile vor einer beliebigen von `unisg.ch`
    signierten Mail (etwa einem Newsletter) versteckte so ein `From` und eine gefälschte Antwort vor der
    Signatur. Jetzt hat die Mail nur CRLF als Zeilenende, und die Prüfungen lesen genau die Header und den Text,
    die dkimpy prüft (`replies.read`). `From`, `Content-Type`, `Content-Transfer-Encoding` und `MIME-Version`
    dürfen nur einmal vorkommen: Python liest den ersten, dkimpy prüft den letzten. `From` gilt nur, wie
    Pythons Parser die Adresse liest und ohne Fehler (ein kodiertes Wort, das eine Adresse buchstabiert, ist
    keine).
  - **Begrenztes Parsen** (zweite Review von #67): Pythons Parser braucht für einen `Content-Type` mit vielen
    `;` quadratische Zeit (20 000 brauchten 5 s, auch in kurze Zeilen gefaltet), und er lief vor allen
    Prüfungen. Jetzt liest er höchstens 30 der Header, die er parst (`From`, `Content-Type`,
    `Content-Transfer-Encoding`, `MIME-Version`, `Content-Disposition`), in allen MIME-Teilen zusammen, je
    höchstens 300 Zeichen (vierte Review: mit 1000 brauchten 29 davon bis 0,65 s; der längste einer echten
    Antwort, der `Content-Type` von Exchange, hat 95); sonst bricht das Lesen ab, bevor er parst. Andere
    Header, wie die langen `X-MS-…` von Microsoft, parst er nicht. Seit der dritten Review baut er höchstens
    100 MIME-Teile, und der `Content-Type` jedes Teils wird nur einmal geparst (Python parst einen Header
    bei jedem Lesen neu). Seit der vierten zählt die App, wie oft ein Header aus `ONCE` vorkommt, ohne ihn
    zu parsen, und parst nur das eine `From` (29 `From` voller `a,` brauchten sonst 0,26 s). Der schlimmste
    Fall darin, 29 `Content-Type` voller verschachtelter Kommentare, dauert 0,2 s am Laptop.
  - **Begrenzt für dkimpy** (dritte Review von #67): Auch dkimpy braucht quadratische Zeit, und alles davon
    lässt sich fälschen, bevor eine Signatur geprüft ist: für ein langes `h=` (vor dem Schlüssel, 110 000
    Leerzeichen 12 s), für viele Namen in `h=` gegen viele Header (15 000 gegen 15 000: 16 s), für einen
    `b`-Tag über viele gefaltete Zeilen (38 000: 72 s) und, beim Beheben gefunden, für eine lange Folge von
    Leerzeichen oder Tabs im Text, auch mit falschem `bh=` (100 000: 9 s). In der vierten Review kam ein
    Header über viele gefaltete Zeilen dazu: dkimpy hängt jede Zeile einzeln an, bevor eine der Grenzen
    greift (84 000 Faltungen: 0,35 s). Darum prüft die App nur Signaturen bis 1500 Bytes mit höchstens 30
    Namen in `h=` (die von Microsoft 365 hat etwa 600 Bytes und 7 Namen), und sie liest keine Mail mit mehr
    als 2000 Zeilen Header, gezählt bevor dkimpy sie zerlegt, oder mit mehr als 200 Headern (die echte
    Ablehnung hat 51 Header auf 10 KB, gefaltet etwa 150 Zeilen) oder mit mehr als 200 Leerzeichen oder Tabs
    am Stück im Text (Microsoft 365 schickt Base64 oder Quoted-Printable, Zeilen von höchstens 76 Zeichen).
    Der schlimmste Fall innerhalb aller Grenzen, mit drei Signaturen, 2000 Zeilen Header, 22 Teilen voller
    Kommentare und Leerzeichen im Text: 0,23 s am Laptop (Median, höchstens 0,4 s; vor der vierten Review
    mass Luggias 0,85 s), in Produktion (0,25 vCPU) etwa 1 bis 2 s. Scheitert eine Signatur anders als mit einem Fehler von
    dkimpy (etwa ein Selektor über 63 Zeichen), zählt sie nicht, und die nächste wird geprüft.
  - **Weitergeleitete Mail:** Wer die HSG-Mail an Gmail weiterleitet und dort ablehnt, antwortet von der
    privaten Adresse. Die App kennt sie nicht und verwirft die Antwort still («not an HSG address»).
  - **Antwort immer 200**, auch bei Fehlern und Verworfenem: Sonst stellt Forward Email die Mail zurück, und
    nach Tagen käme sie als unzustellbar zurück (#46). Die Antwort verrät nichts über das Ergebnis.
  - **Limits:** gelesen werden höchstens 100 Aufrufe pro Stunde und IP (`calendar_replies_by_ip`) und 300 für alle
    (`calendar_replies`), höchstens 256 KB pro Aufruf (das JSON von Forward Email enthält die Mail mehrmals; eine
    Antwort von Microsoft 365 hat etwa 20 KB, meist Header, die darin etwa dreimal vorkommen; 256 statt 128 KB
    seit der dritten Review, damit eine Ablehnung mit Kommentar und Logo Platz hat). Zuerst pro IP (Review von #67): Eine Maschine kann
    die Aufrufe aller nicht aufbrauchen; Forward Email schickt von wenigen Servern. Die Mail nach einer Ablehnung
    kommt einmal pro erhaltenem Eintrag und zählt auf `mails_total`, `session_mails_total`,
    `student_session_mails_total`, `session_mails_by_sender`, höchstens 2 pro Person und Tag
    (`decline_mails_by_student`, Review von #67: Ablehnen, Knopf, wieder ablehnen) und 10 für alle
    (`decline_mails_total`). Über dem Limit bleibt die Markierung ohne Mail; die Seite zeigt sie trotzdem.
  - **NFR-5:** Gespeichert wird nur die Markierung, geloggt nur das Ergebnis, nie eine Adresse oder etwas aus der
    Antwort. Als Warnung: «declined» und alles, was eine echte Ablehnung verworfen haben könnte (ein Limit der
    Aufrufe, auch das pro IP, denn Forward Email schickt von wenigen Servern; zu gross; zu lange oder zu viele
    Header); alles andere als Info. Scheitert das Lesen, steht nur der Typ des Fehlers im Log, kein Traceback (er
    könnte Header zitieren).
  - **Nicht geparst mit icalendar:** Gelesen werden vier Eigenschaften einer Komponente mit einem kleinen Parser
    für Content Lines (RFC 5545, 3.1), linear in der Länge, ohne Wiederholungen aufzulösen.
- **FR-31, Entfernen:** Löscht den Link eines Kalenders und seine belegten Zeiten; die der anderen Kalender
  bleiben (#50). Die Fenster bleiben: Sie sind eigene Angaben, keine Kalenderdaten.
- **Bis zu 3 Kalender** (#50, Weekly vom 2.12.2026): z. B. Uni, Arbeit und Verein.
  - Tabelle `calendar_sources`, eine Zeile pro Kalender: Link, Name (höchstens 40 Zeichen, nachdem jede Art
    von Leerzeichen, auch ein Tab, zu einem geworden ist; eine Zeile ohne Steuer- und Formatzeichen ausser
    den Verbindern in Emoji, ohne Hangul-Füller und Braille-Leerzeichen und mit mindestens einem Zeichen,
    das man sieht; leer zeigt die Seite den Host des Links), Zeitpunkt des Verbindens, letztes gutes Lesen,
    Fehler, Mail zum Ausfall und Dauer im Tick. Jede belegte Zeit gehört zu einem Kalender
    (`busy_times.source_id`, `ON DELETE CASCADE`). Die Einstellungen (`calendar_settings`) halten nur noch
    Feed, Einladungen und Fenster.
  - API: `POST /api/calendar/sources` (201) verbindet, `DELETE /api/calendar/sources/{id}` (204) entfernt
    einen, `PATCH /api/calendar/sources/{id}` benennt ihn um, ohne den Link neu zu lesen (Review von #60;
    der Name muss mitkommen, `null` oder leer heisst «Host zeigen», Re-Review von #60). Umbenennen sperrt
    die Zeile wie Entfernen: Entfernt ein anderer Tab den Kalender zugleich, gibt es 404 statt 500. Ein fremder Kalender gibt 404, wie einer, den es nicht gibt. `GET /api/calendar` listet die
    Kalender mit Name, Host, letztem Lesen und Fehler, nie mit dem Link. Die alten Routen
    `PUT/DELETE /api/calendar/source` gibt es nicht mehr.
  - Ein vierter Kalender gibt 409 («You can connect up to 3 calendars. Remove one first.»), derselbe Link ein
    zweites Mal auch («This calendar is already connected.», auch als `webcal://`). Gespeichert und
    verglichen wird der Link in einer Form: Schema und Host klein, ohne `:443`, ohne Punkt am Ende des
    Hosts, der Host als Punycode, ohne `#Fragment`; Pfad und Query bleiben, wie sie sind (Review und
    Re-Review von #60). Zwei Kalender heissen nie gleich, Name oder Host, ohne Rücksicht auf Gross- und
    Kleinschreibung und auf Zeichen, die nichts zeigen (Verbinder, Varianten-Selektoren). Geprüft vor dem Abruf,
    damit kein Versuch verloren geht, und nach dem Lesen nochmals, mit gesperrten Einstellungen der Person:
    So zählt auch ein Kalender, den ein anderer Versuch inzwischen verbunden hat.
  - Ein Fehler bleibt beim Kalender. Der Tick ersetzt die belegten Zeiten pro Kalender, ein kaputter Link
    lässt die belegten Zeiten der anderen stehen.
  - Ein neu verbundener Link ist immer eine neue Zeile. «Derselbe Kalender» heisst gleiche Zeile und gleicher
    Zeitpunkt des Verbindens: SQLite vergibt die ID eines gelöschten Kalenders neu, und der Tick las sonst
    einen eben ersetzten Link noch einmal oder schrieb dessen belegte Zeiten zum neuen (gefunden mit den
    Tests).
  - Migration `3e5fadf1234b`: Der Link von vorher wird der erste Kalender, mit seinen belegten Zeiten, dem
    Fehler und der Dauer im Tick, ohne Namen. Belegte Zeiten ohne Link sollte es nicht geben (Trennen
    löschte sie); gibt es doch welche, fallen sie weg. Zurück behält jede Person ihren ersten Kalender, die
    belegten Zeiten der anderen werden gelöscht (Test gegen Postgres).
- **Neue Zeit, Absage im Einvernehmen, früheres Ende** (#54, Weekly vom 2.12.2026,
  `app/api/session_changes.py`):
  - Auf der Seite einer Session schlägt eine der beiden Personen einen neuen Beginn vor (gleiche Länge und
    gleiches Format) oder eine Absage. Pro Session gilt ein offener Vorschlag (Tabelle `session_proposals`);
    ein neuer ersetzt den alten. Die andere Person bekommt eine Mail ohne Kalenderteil und nimmt auf der
    Seite an oder lehnt ab; wer vorgeschlagen hat, kann zurückziehen. Ablehnen und Zurückziehen schicken
    keine Mail, die Session bleibt einfach. Ein Vorschlag verfällt beim Beginn der Session, eine neue Zeit
    auch bei ihrem eigenen Beginn (der frühere der beiden). Ist der Vorschlag beim Antworten nicht mehr offen
    (angenommen, abgelehnt, zurückgezogen oder verfallen), geben Annehmen, Ablehnen und Zurückziehen 409
    (`GONE`), und die Seite sagt das an Stelle der Karte, bis wieder ein Vorschlag kommt. Vorher gaben
    Ablehnen und Zurückziehen 200, und die Karte verschwand ohne ein Wort, beim Annehmen samt Fehlermeldung
    (wie bei A12 in der Review von #62 durch CS 2; für #54 danach von CS 1). Ausnahme: Nach einer
    angenommenen Absage ist die Session weg, und jede Antwort gibt 404, wie die Seite selbst («Session not
    found.» mit dem Weg zur Übersicht; die Mail zur Absage kam schon). Die Meldung zeigt die Seite nur nach
    einer 409: Nach einem anderen Fehler, etwa einer verlorenen Antwort auf ein Annehmen, das durchging,
    zeigt das Neuladen, was geschah, und eine Fehlermeldung führte in die Irre (beides Review von #69 durch
    CS 2).
  - Eine neue Zeit prüft der Server beim Vorschlag und beim Annehmen nochmals: in der Zukunft, höchstens 90
    Tage voraus, auf die Viertelstunde, keine Überschneidung mit anderen Slots (auch freien) oder Sessions
    der beiden, niemand gesperrt (BWL 2s `can_move` über `rules.can_move`, seit #63). Wer gesperrt ist, kann
    nichts vorschlagen. Angenommen bekommt der Slot den neuen Beginn, und beide bekommen das Update des
    Eintrags (`REQUEST`, gleiche UID, höhere `SEQUENCE`), wer noch keinen Eintrag hat und Einladungen will,
    einen neuen. Der Feed zeigt die neue Zeit von selbst. Das Setup und die Zustimmungen bleiben, die Zeit
    gehört nicht dazu. Hat der Slot frühere, stornierte Buchungen (FR-10 gibt ihn wieder frei), zieht die
    Session auf eine eigene Slot-Zeile, und die alte wird zurückgezogen: Sonst zeigte ein Punkt einer
    früheren Buchung auf der Blacklist-Seite die neue Zeit (NFR-4, Review von #61 durch CS 2). Ein
    Teams-Meeting bleibt zur alten Zeit; die Mail zur neuen Zeit sagt es, wie die Absagen.
  - Die Erinnerungen folgen der neuen Zeit: Die Erinnerung von FR-9 und die von FR-12 kommen neu, die Frist
    von FR-12 zählt ab dem neuen Beginn. Die für die alte Frist vorausbezahlten zwei Absagen gibt die App
    zurück (`session_mail.give_back_deadline_at`); die neue Erinnerung zahlt sie wieder. Liegt der neue
    Beginn weniger als 36 Stunden voraus, kommt keine Erinnerung mehr und es gilt keine Frist, wie heute bei
    einer Buchung in dieser Zeit (siehe Mail-Limits unten). Das beantwortet die Frage von BWL 2 in #57 für
    die App. Seit #63 rechnet auch BWL 2s `setup_status` die Frist ab der letzten Verschiebung
    (`bookings.moved_at`, #72): Weniger als 24 Stunden vor dem neuen Beginn verschoben, gilt nach ihrer Regel
    keine Frist, wie bei einer Buchung in dieser Zeit. Die zwei Ticks prüfen den Beginn nach dem
    Sperren nochmals, mit dem Slot neu gelesen (`jobs._slot_of`): Eine Abfrage, die auf die Sperre der
    Verschiebung gewartet hat, liefert in Postgres die anderen Zeilen des Joins noch im alten Stand.
    FR-9 erinnert eine eben verschobene Session nicht mit «less than 24 hours», FR-12 gibt die für den
    alten Beginn bezahlten Mails zurück (Review von #61 durch CS 2). Ebenso die Routen der Session, die
    die Buchung sperren (`setup.active_session(lock=True)`: Absage, Setup, Zustimmung, Vorschlag, Ende,
    Call), und die Absage wegen Sperre (FR-29): Eine Absage, die auf eine Verschiebung wartet, zählt ab
    dem neuen Beginn, ein Setup schickt keine Einladung mit der alten Zeit, und eine Session, die eben auf
    eine eigene Slot-Zeile gezogen ist, wird gleich abgesagt statt erst im nächsten Tick (Approval von #61
    durch CS 2).
  - Eine Absage, der beide zustimmen, storniert wie FR-10, aber ohne Punkt, auch weniger als 24 Stunden
    vorher (`cancel_reason = 'agreed'`, `rules.cancellation_points(..., agreed_by_both=True)`, seit #63
    BWL 2s Regel; Vorschlag, Mails und Seite nennen die Punkte so, wie die Regel sie gerade gibt,
    Review von #61 durch CS 2). Die Punkte gelten für den Moment des Vorschlags, auch wenn die andere
    Person später annimmt (`setup.agreed_cancel_points`, `ProposalOut.points`): Rechnet BWL 2 sie nach
    Zeit (#57), kann die annehmende Person nicht warten, bis die Absage der anderen einen Punkt kostet,
    den die Mail nicht genannt hat (Approval von #61 durch CS 2). Als storniert durch gilt, wer vorgeschlagen hat: die buchende Person, dann
    ist der Slot wieder frei; die Person mit dem Slot, dann wird er zurückgezogen. Beide bekommen die Absage
    (`CANCEL`) wie bei jedem Storno; wer zuletzt zugestimmt hat, nur wenn sie einen Eintrag hat.
  - Früher beenden: Eine der beiden beendet die Session für beide, zwischen Beginn und geplantem Ende
    (`bookings.ended_at` und `ended_by`, `POST /api/bookings/{id}/end`). Danach gibt der Call kein Token
    mehr, auch die Übersicht bietet ihn nicht mehr an, und die Session-Seite sagt, wer beendet hat (Review
    von #61 durch CS 2). Die Seiten zählen die Session als vergangen und führen zur Bewertung. Einträge im
    Kalender und der Slot bleiben wie geplant: Der Eintrag zeigt weiter die geplante Zeit, und eine Mail
    dafür lohnt nicht. Endet die Session, bevor ein No-Show (FR-26) gemeldet werden kann (15 Minuten
    nach Beginn), kann keine der beiden einen melden. Einzige Ausnahme: ein Videocall in der App, bei
    dem nur die andere Person ein Token geholt hat; sie kann die Person melden, die beendet hat (A12 im
    Threat Model, `ratings.ENDED_EARLY`, Entscheid CS 2 im Re-Review von #62). Der Dialog sagt das vorher.
- **Eingefrorenes Setup** (A12, nach #54): Haben beide zugestimmt und beginnt die Session in weniger als
  24 Stunden (die Frist von FR-12), wird eine Änderung zum Vorschlag (`PUT /api/bookings/{id}/setup` wie
  bisher, Tabelle `setup_proposals`). Das vereinbarte Setup und die Einträge bleiben; die andere Person
  bekommt eine Mail ohne Kalenderteil («proposes a change to the setup»); sie sagt, was sich ändert,
  aber nichts, was die andere Person geschrieben hat (kein neuer Link oder Ort, Fokus und Vorbereitung
  nur «changed»; alles steht auf der Session-Seite), dass die Änderung bis zum Beginn offen ist und ob
  sie eine eigene offene Änderung ersetzt (Reviews von #62 durch CS 2). Annehmen
  (`POST …/setup/proposal/accept`) macht die Änderung zum Setup beider: neue Version, `calendar_sequence`
  + 1, die vorschlagende Person bekommt den aktualisierten Eintrag mit «accepted your change», wer annimmt,
  nur wenn sie einen Eintrag hat. Ablehnen oder Zurückziehen (`DELETE …/setup/proposal`) schickt keine
  Mail; ohne Antwort verfällt der Vorschlag beim Beginn. Ist die Änderung beim Antworten nicht mehr offen
  (angenommen, abgelehnt, zurückgezogen oder verfallen), geben Annehmen, Ablehnen und Zurückziehen 409
  (`CHANGE_GONE`), und die Seite sagt das, nachdem die Karte verschwunden ist (Approval von #62 durch
  CS 2). Schlägt die andere Person genau dieselbe
  Änderung vor, nimmt sie damit an; das Formular zeigt dann «Accept this change». Eine Verschiebung
  (#54) verwirft die offene Änderung, die Mail zur neuen Zeit sagt es; eine Verschiebung und eine
  Änderung ohne den Videocall löschen auch die Beitritte zum Call (A12).
- **Mail-Limits** (`app/services/session_mail.py`, Review von FR-10 und PR #14, CS 2, dritte bis sechste
  Runde):
  - Pro Paar aus Absender und Postfach: 10 Buchungs- und Setup-Mails, 5 Absagen pro Tag. Vorschläge und
    angenommene neue Zeiten (#54) sowie Änderungen am eingefrorenen Setup (A12) zählen wie Setup-Mails,
    Absagen im Einvernehmen wie Absagen. So kann eine
    Partnerin, die das Setup immer wieder speichert, nicht die Einladungen aufbrauchen, die die andere Person
    von allen anderen bekommt.
  - Pro Postfach: 50 und 15. Pro auslösende Person: 30 Mails zu Sessions, auch die an sie selbst, davon
    höchstens 10 Absagen an andere. Eine Mail, die einen Kalendereintrag bringt, zählt dabei doppelt (fünfte
    Runde), weil ihre spätere Entfernung auf kein Limit der Person mehr zählt.
  - Das Budget des Tages (#32, aus der neunten Runde): Registrierung, Bestätigung und neues Passwort haben
    eigene 80, alle anderen Mails zusammen höchstens 200 (`mails_total`), also 280 von Brevos 300 in jeden
    24 Stunden. Von den 200 gehen höchstens 120 an Mails zu Sessions, 40 an Entfernungen von Einträgen und
    25 an Mails, die Studis auslösen und die rausmüssen (Absagen unter 48 Stunden oder mit Punkt; Review
    PR #35, CS 2). Die übrigen 15 kann keine Person füllen: Sie bleiben den Mails des Ticks. Vorher zählten
    Absagen und Tick nur auf 280 für alle Mails und gingen immer, Registrierung und Reset nur auf ihre 80:
    gemessen 360 Mails an einem Tag.
  - Von den 120 nehmen Mails, die Studis auslösen, höchstens 90 (vierte Review PR #35, CS 2): Vorher
    füllten 4 Konten mit je 30 die 120, und FR-12 konnte Erinnerung und Frist anderer Buchungen nicht mehr
    bezahlen. So bleiben FR-12 immer 30; 3 Konten füllen die 90.
  - Diese Budgets zählt die App in Postgres (Tabelle `rate_counts`, pro Stunde; Review PR #35, CS 2): Mit
    minReplicas 0 stoppt der Container nach einer ruhigen Phase, und im Speicher begann jeder Zähler wieder
    bei null, sodass 80 Registrierungen, eine Pause und 80 weitere nach ein paar Runden Brevos 300
    aufbrauchten. Ein Budget ist die Summe der laufenden und der 24 Stunden davor, also ein Fenster von 24
    bis 25 Stunden, und der Stunden danach, in denen vorausbezahlte Mails gehen (siehe FR-12 unten). Ist die
    Datenbank nicht erreichbar, geht die Mail nicht raus (lieber keine Mail als
    über dem Budget). Die Limits pro IP, Adresse, Person und Paar bleiben im Speicher und beginnen nach
    einem Neustart bei null; die Budgets begrenzen, was das erlaubt.
  - Gezählt wird auf einem eigenen kleinen Pool von Verbindungen (3, höchstens 5 Sekunden Warten), nicht
    auf dem der Anfragen (zweite Review PR #35, CS 2): Eine Anfrage zählt, während sie ihre eigene
    Verbindung hält, und aus demselben Pool (5 + 10) warteten 16 gleichzeitige Anfragen auf eine 16., die
    nie frei wurde, 30 Sekunden lang; die ganze App stand still. Gemessen gegen Postgres: 30 gleichzeitige
    Resets dauerten so 30,2 Sekunden, 25 gaben 503; mit dem eigenen Pool 0,2 Sekunden, alle 202.
  - Und keine Anfrage hält ihre Verbindung, während sie zählt oder sendet (dritte Review PR #35, CS 2): Wer
    etwas gelesen hatte, blieb «idle in transaction», während er auf den Pool der Budgets wartete, und 100
    Resets von einer IP belegten alle 15 Verbindungen der Anfragen (etwa 40-mal 500, `/api/health/db` 26,8
    Sekunden). Jetzt geben Registrierung, Reset, Buchung, Setup, Absage und die Einladungen ihre
    Verbindung vorher frei (`app/db.release`). Die Locks der Limits im Speicher sind beim Zählen in der
    Datenbank schon wieder frei; lehnt die Datenbank ab, nimmt die App die Treffer im Speicher zurück.
  - Vierte Review PR #35 (CS 2, gemessen mit uvicorn): Mit irgendeinem Cookie, auch einem erfundenen, hielt
    `require_login` die Verbindung, bevor die Route begann; 100 Resets mit dem Cookie «x» standen wieder
    still. Jetzt gibt `auth._session_user` sie nach dem Lesen zurück. Und eine Route hielt ihre Verbindung,
    bis FastAPI ihre Antwort in einem weiteren der 40 Threads geprüft hatte; 100 GETs auf einmal legten die
    App so 30 bis 60 Sekunden still, auch vor PR #35. Jetzt beendet jede Route ihre Transaktion, wenn sie
    zurückkehrt (`db.ReleasingRoute`), auch eine Route direkt auf der App (fünfte Review). Scheitert dieses
    Rollback selbst, wird es geloggt, ohne den Fehler der Route zu verdecken. Getestet mit 100 Anfragen in
    einer Event-Loop gegen Postgres.
  - Eine Mail, die einen Eintrag aus dem Kalender entfernt, hält kein Limit einer Person oder eines Paars auf:
    Sonst blieb eine Session, die jemand immer wieder buchte und stornierte, für immer im Kalender, weil die
    Einladung durchkam und die Absage nicht (vierte Runde). Es gelten die 40 pro Tag und höchstens 15 pro
    Person, die sie auslöst (siebte Runde): Sonst brauchten 2 oder 3 Konten, die über ein paar Tage
    Sessions sammeln und dann die Einladungen ausschalten, die 40 für alle auf.
  - Die 30 reichen für etwa 3 bis 4 Sessions pro Tag: Buchen kostet 4 (je ein Eintrag für beide), jedes
    Speichern des Setups 2 (Update an beide), ein Vorschlag 1 und eine angenommene neue Zeit 2 (#54). Darüber fällt eine Mail still weg, auch die Bestätigung an die
    Partnerin (FR-8) oder die Bitte um Zustimmung (FR-12); die Seiten zeigen den Stand trotzdem. Bei
    50 Personen ist das vertretbar; mehr Spielraum gäbe nur ein grösseres Kontingent bei Brevo.
  - Wer die Einladungen einschaltet, bekommt höchstens 15 Einträge pro Tag erneut (je 2 auf die 30); bei mehr
    kommenden Sessions folgen die anderen nicht von selbst, sie stehen im Feed.
  - Eine Absage weniger als 48 Stunden vorher geht am Limit des Postfachs und des Paars vorbei (Review PR #13,
    CS 1), auch wenn sie einen Eintrag entfernt, und an den 120 und 40, die andere füllen können (siebte
    Runde). Sie zählt auf die 25 für Mails mit Vorrang und auf 5 pro Person, die storniert (Review PR #35,
    CS 2: vorher auf die 30 der Person; 7 Konten, die 24 bis 48 Stunden vorher gratis stornierten, füllten
    die 200, und danach ging auch keine Mail des Ticks mehr). Pro Person, weil sie zwischen 24 und 48
    Stunden keinen Punkt kostet und sich wiederholen liesse (sechste Runde). Kostet sie einen Punkt (unter 24
    Stunden), zählt sie nur auf die 25. Die ohne Punkt nehmen davon höchstens 15 (dritte Review PR #35,
    CS 2): Vorher füllten 5 Konten mit je 5 Gratis-Absagen die 25, und eine Absage mit Punkt kurz vor Beginn
    erreichte die Partnerin nicht mehr. Jetzt bleiben ihr immer 10; 3 Konten füllen die 15.
  - Die Erinnerung von FR-12 zahlt die zwei Absagen, die folgen können, gleich mit: 4 auf die 200, die 120
    und pro buchender Person auf ein eigenes Limit von 20 (#32, wie FR-9: sonst füllte ein Paar mit 30
    Buchungen ohne Setup die 120 mit Erinnerungen). Also eine Frist für 5 Buchungen pro Person und Tag.
    Ein eigenes Limit, nicht die 30 der Person (Review PR #35, CS 2): Waren die nach 8 Buchungen mit
    Einladungen verbraucht, fiel die Erinnerung aus ihrem Fenster und die Frist mit ihr. Vorausbezahlt
    (zweite Review): Zählten die Absagen erst beim Senden und nur auf die 200, brauchten 4 Konten, die
    buchen und kein Setup vereinbaren, die 25 für Mails mit Vorrang und die 15 des Ticks auf. Jetzt bleiben
    sie in den 120, gehen auch an einem vollen Tag raus, und ihre Entfernungen zählen auf die 15 der
    buchenden Person. Sie wird erst markiert, wenn
    beide Mails Platz haben, sonst versucht es der nächste Tick (siebte Runde; vorher ohne jedes Limit).
    Später als 12 Stunden vor der Frist geht sie nicht mehr raus, und ohne Erinnerung gilt keine Frist: Die
    Session bleibt, und die Seiten zeigen keine Frist mehr (achte Runde; sonst kam die Erinnerung 10 Minuten
    vor dem Storno). Das schadet nicht, denn ohne vereinbartes Setup gibt es auch keinen No-Show.
  - Hält das Limit der buchenden Person die Erinnerung zurück, gilt die Frist trotzdem (dritte Review PR #35,
    CS 2): Erlaubt sind 15 Buchungen, erinnert werden 5 pro Tag, und die übrigen wurden nie erinnert, also
    nie storniert; so liessen sich Slots ohne Setup bis zum Beginn belegen. Jetzt wird die Buchung ohne die
    zwei Erinnerungen markiert, ihre zwei Absagen sind vorausbezahlt (nicht auf das Limit der Person), und
    die Seiten zeigen beiden die Frist. Die Person mit dem Slot bekommt die Erinnerung trotzdem (vierte
    Review: sonst fiel die Session ohne Vorwarnung weg), auf die 200 und die 120, mit den zwei Absagen also
    3, an höchstens 5 Buchungen am Tag pro buchender Person (fünfte Review: ohne eigenes Limit brauchten ein
    oder zwei Konten mit Buchungen ohne Setup die 30 für FR-12 auf). Eine Person löst so höchstens
    5 × 4 + 5 × 3 = 35 Mails von FR-12 am Tag aus. Weitere Buchungen derselben Person innerhalb eines Tages
    werden weder erinnert noch storniert, wie bei vollem Budget; ihr Slot bleibt bis zum Beginn belegt.
  - Der Tick zählt die Erinnerung, ohne die Buchung zu sperren (vierte Review: Zählen kann bis 5 Sekunden
    auf den Pool der Budgets warten, und so lange wartete das Speichern des Setups mit). Danach sperrt er die
    Buchung und entscheidet neu; braucht sie keine Erinnerung mehr, gibt er die Zahlung zurück.
  - Die vorausbezahlten Absagen zählen für die Stunde der Frist, wenn sie gehen (dritte Review): vorher in
    der Stunde der Erinnerung, und einen Tag später kamen sie auf das Budget jenes Tages obendrauf. Eine
    Buchung, die eine Person oder eine Sperre storniert, gibt sie zurück; eine vereinbarte nicht, denn ein
    neues Setup vor dem Beginn hebt die Zustimmung auf, und dann storniert die Frist doch. Das kostet
    (vierte Review): Sie bleiben von der Erinnerung bis zum Beginn belegt, bei N solchen Buchungen 2 × N
    der 200 und der 120, also 20 von jedem bei 10. Für Buchungen, die vor dieser Version erinnert wurden,
    zahlt die Migration die Absagen voraus (Test gegen Postgres).
  - Damit bekommt eine Buchung 24 bis 36 Stunden vor Beginn nie eine Frist (FR-12): Die Erinnerung käme
    später als 12 Stunden vor der Frist. Session 2 hat nur Buchungen unter 24 Stunden ausgenommen. Seit #28
    ist das unschädlich (kein No-Show ohne vereinbartes Setup), bewusst so (#32, Punkt 7); BWL 2 kann es
    ändern.
  - Die Mails des Ticks (Storno von FR-12, FR-29, Ende einer Sperre von FR-27) gibt es höchstens einmal pro
    Buchung oder Sperre. Sie werden in einem Schritt geprüft und gezählt und halten an den 200 (#32: vorher
    gingen sie immer). Storno von FR-12 ist mit der Erinnerung bezahlt (siehe oben). Die Mail an die
    gesperrte Person und das Ende einer Sperre zählen nur auf die 200 und haben so die 15, die keine
    Person füllen kann; die Mail an die Partnerin bei FR-29 ebenso, wenn die Session in weniger als 48
    Stunden beginnt, sonst auch auf die 120.
  - Passt eine Mail des Ticks nicht ins Budget, geht sie später raus (Review PR #35, CS 2: vorher war die
    Buchung storniert und die Mail verloren, die Partnerin erfuhr nichts und behielt den Eintrag). Jede
    Mail einer Absage durch den Tick ist eine Zeile in `pending_notices`, im selben Commit wie das Storno
    geschrieben und gelöscht, wenn die Mail gezählt ist; ein späterer Tick sendet, was noch steht, die
    früheste Session zuerst. Hat die Session begonnen, fällt die Zeile weg; die Übersicht zeigt das
    Storno. Lehnt Brevo eine Mail ab, wird das geloggt und nicht wiederholt, wie bei den anderen Mails des
    Ticks. Scheitert schon das Bauen einer Mail, wird das geloggt und die Zeile bleibt; jeder Job des Ticks
    läuft für sich, ein Fehler hält die folgenden nicht auf (zweite Review PR #35: vorher hielt eine solche
    Mail den ganzen Tick an, alle 10 Minuten).
  - Bei einer Sperre (FR-29) bekommt die gesperrte Person eine Mail mit allen Sessions des Ticks statt einer
    pro Session (#32: 150 Buchungen gaben 300 Mails in einem Tick). Bei einer Session entfernt die Mail den
    Eintrag wie bisher; bei mehreren kann eine Mail nur einen entfernen, also markiert sie die Sessions aus
    Einladungen mit «*» und bittet, diese selbst zu löschen (Review PR #35: vorher stand die Bitte für alle,
    auch die aus dem Feed, die von selbst verschwinden). Die Entfernungen bei FR-29 zählen auch auf die 15
    der gesperrten Person; darüber geht die Mail an die Partnerin ohne den Teil, der den Eintrag entfernt
    (Review PR #35: sonst brauchte eine Sperre die 40 Entfernungen aller auf).
  - Pro Person höchstens 15 kommende Buchungen und 15 gebuchte eigene Slots, und höchstens 3 kommende
    Sessions mit derselben Person, egal wer wessen Slot gebucht hat (#32, von CS 1 so entschieden, mit
    BWL 2 noch zu bestätigen). Eine Sperre storniert also höchstens 30 Sessions, mit 31 Mails. Review PR
    #35, CS 2: Zuerst zählten nur die Buchungen; mit 15 Buchungen und 30 eigenen Slots, die andere
    buchten, gab eine Sperre 46 Mails. Zweite Review: Eine Grenze von 15 für beide Rollen liess ein Konto,
    das 15 Slots einer Person buchte, diese aussperren, gratis und jede Woche: Sie konnte niemanden mehr
    buchen, und ihre übrigen Slots niemand. Jetzt getrennt, und pro Paar 3: Ein Konto nimmt höchstens 3
    Slots einer Person, für 15 braucht es 5 Konten, und ihre eigenen Buchungen hängen nie an ihren Slots.
    Geprüft beim Buchen, beide Personen gesperrt in der Reihenfolge ihrer IDs (kein Deadlock, wenn zwei
    gegenseitig buchen). Slots, die man wegen einer Grenze nicht buchen könnte, zeigt die Suche nicht.
  - Ist das Limit für Entfernungen voll, geht eine Absage an die Partnerin trotzdem raus, nur ohne den Teil,
    der den Eintrag entfernt: Verloren geht dann nur die Entfernung, nicht die Nachricht (achte Runde). Das
    gilt für Absagen von Personen und des Ticks. Die Mail sagt dann, den Eintrag selbst zu löschen. Eine
    Absage einer Person zählt dann wie jede andere Mail zu einer Session (vierte Review PR #35, CS 2): #32
    liess sie wie eine Absage unter 48 Stunden zählen, und so nahmen Konten, die die Entfernungen füllten,
    mit Absagen weit im Voraus die 15 Absagen ohne Punkt. Sind auch die Limits der Mails zu Sessions voll,
    fällt sie weg; die Absage liegt dann mehr als 48 Stunden vor dem Beginn, und die Seiten zeigen sie.
    Eine Entfernung allein (die eigene, oder nach dem Ausschalten der
    Einladungen) hat sonst nichts zu sagen und fällt weg.
  - Registrierung, Bestätigung und neues Passwort haben ein eigenes Limit von 80 pro Tag und hängen nicht
    an den 200 (achte Runde, #32): Sie brauchen kein Konto, und ohne eigenes Limit konnten sie den Tag
    füllen, sodass nicht einmal eine Absage kurz vor einer Session rausging. Geprüft und gezählt in einem
    Schritt vor dem Senden (#32); lehnt Brevo ab, wird die Mail zurückgegeben. 200 + 80 = 280. Ein Reset
    zählt auf die 80 und die Limits der Adresse, auch wenn es kein Konto gibt (Review PR #35, CS 2: sonst
    verrieten die Antworten bei 79 von 80, oder nach 3 Versuchen pro Stunde, welche Adressen ein Konto
    haben). Die Mail zum Reset geht erst nach der Antwort raus (zweite Review): Der Aufruf von Brevo kam
    nur bei einem Konto und verriet es über die Zeit, ebenso ein 503, wenn Brevo ablehnte. Bei der
    Registrierung läuft argon2 auch für eine Adresse mit Konto. Jede Anfrage, die nicht schon 429 bekommt,
    zählt auf das Limit ihrer IP, auch eine mit 503 (vorher nur gesendete Mails).
  - Von den 80 kann jede Anfrage 65 nutzen, die letzten 15 bekommen nur Resets für Adressen mit Konto
    (vierte Review PR #35, CS 2): Eine IP leerte die 80 in etwa 1 Sekunde mit Resets an erfundene Adressen,
    danach antworteten Registrierung und Reset 24 Stunden lang 503. Ein Reset zählt für jede Adresse auf die
    65 und antwortet 202, auch wenn sie aufgebraucht sind; erst nach der Antwort nimmt ein Reset für ein
    Konto eine der 15. So verrät weiter nichts, welche Adressen ein Konto haben. Dazu höchstens 60 solche
    Anfragen pro IP und Tag: genug für einen Hörsaal mit 50 Registrierungen, und eine IP allein leert die
    65 nicht mehr, bis zum nächsten Neustart (das Limit liegt im Speicher wie alle pro IP; fünfte Review).
    Dafür sperrt ein Gerät mit 60 Anfragen sein ganzes Netz (z. B. das HSG-WLAN) für 24 h von Registrierung
    und Reset aus; vorher reichten 80 Anfragen für alle. Registrierungen mit erfundenen Adressen von zwei IPs
    können die 65 noch füllen, danach Resets an zwei erratbare Adressen mit Konto die 15; eine Prüfung, dass
    ein Mensch fragt (Turnstile), gibt es nicht: Das Risiko ist im Weekly vom 2.12.2026 akzeptiert
    (`docs/threat-model.md`, Abschnitt 6).
- **Verbinden:** höchstens 10 Versuche pro Person und Stunde, für alle Kalender zusammen, auch
  fehlgeschlagene (Review). Geprüft und gezählt in einem Schritt (`try_hit`), damit gleichzeitige Versuche nicht alle durchkommen (Review PR #14,
  CS 2). Jeder Fehler beim Abruf wird eine Meldung, nie ein 500; im Tick-Job hält ein kaputter Kalender die
  anderen nicht auf. Ist gerade kein Abruf frei oder der Prozess zum Lesen besetzt, kommt 429, bevor
  etwas geladen wird, und der Versuch zählt nicht (sechste Runde). Nach einem Abruf wartet der Versuch bis
  zu 24 Sekunden auf den Prozess, nicht 1 (achte Runde; #32: so lange, wie die zwei anderen Abrufe der
  Seiten ihn nacheinander brauchen können, vorher 12, und der dritte von drei verlor seinen Versuch). Wird
  der Prozess erst nach dem Abruf
  besetzt, zählt der Versuch (siebte Runde): Sonst liesse ein Konto den Server beliebig oft Links laden.
- **Abruf fremder Links (Server-Side Request Forgery):** nur `https` (oder `webcal`) auf Port 443; jede Adresse,
  auf die der Host zeigt, muss öffentlich sein, auch nach einer Weiterleitung; höchstens 3 Weiterleitungen,
  10 Sekunden für alles zusammen, 5 MB. Die 10 Sekunden gelten für alles: Verbinden, TLS, Header, Body
  (Review PR #14, CS 2, dritte und sechste Runde). Der Abruf läuft über httpcore mit einem eigenen
  Netzwerk-Backend: Jedes Lesen und Schreiben wartet höchstens, was von den 10 Sekunden übrig ist, und ein
  Watchdog schliesst den Socket zur Frist, auch mitten im TLS-Handshake. Vorher begrenzte die App nur jedes
  einzelne Lesen; ein Server, der seine Header Byte für Byte schickte, hielt den Abruf über 45 Sekunden offen
  und den Tick damit für immer auf. Nur die DNS-Abfrage hat das Timeout des Resolvers. Bis #32 hatte das
  Verbinden 20 Sekunden und der Tick 10 (achte Runde): Ein Kalender, der 10 bis 20 Sekunden lädt, liess sich
  verbinden, scheiterte aber in jedem Tick; jetzt gelten für beide 10. Kalender, die zuletzt länger als
  2,5 Sekunden brauchten, kommen im Tick nach den schnellen: Echte Feeds antworten in unter 2 Sekunden,
  und jede Sekunde fehlt den anderen Kalendern. Die Dauer steht in der Datenbank (`seconds` des Kalenders), als
  schlechtester Wert, der mit jedem Lesen auf 80 % sinkt: Ein langsames Lesen von 21 Sekunden zählt für
  die 9 schnellen danach (#32: im Speicher und nur das letzte Lesen, ab 5 Sekunden, hielten Kalender mit
  4,9 Sekunden, mit schnell und langsam im Wechsel oder mit einem Neustart alle 3 Ticks ehrliche Kalender
  bis 30 Minuten auf, simuliert von CS 2; Review PR #35: halbiert war jedes 5. Mal vorne, wer 4-mal schnell
  und dann langsam antwortete). Ein Link, den der Tick noch nie gelesen hat, gilt als langsam; beim
  Verbinden und Trennen beginnt die Dauer neu (Review PR #35: sonst bekam jedes neue Konto einmal 21
  Sekunden vorne; das Lesen beim Verbinden zählt nicht, wer verbindet, weiss, wann es kommt). Ein Tick, der
  dabei las, schreibt seine Dauer nur zum Link, den er gelesen hat: gleicher Kalender und gleicher Zeitpunkt
  des Verbindens, wie in `busy.sync` (Review PR #41: auch derselbe Link neu verbunden beginnt neu). Die langsamen
  Kalender teilen sich höchstens 20 der 60 Sekunden eines Ticks; die übrigen liest ein späterer Tick
  (Review PR #35: simuliert ergaben 10 bis 15 Konten 50 bis 60 Minuten Verzug, FR-32 verlangt 15). Höchstens 3 Abrufe
  für die Seiten und einer für den Tick laufen gleichzeitig, weil jeder bis 5 MB im Webserver hält; Versuche
  der Seiten halten so den Tick nie auf (siebte Runde). Ein leeres Lesen nach der Frist gilt als Timeout,
  nicht als Ende der Antwort, damit kein abgeschnittener Kalender gespeichert wird. Als öffentlich gilt auch
  keine IPv6-Adresse, die eine interne IPv4-Adresse trägt (NAT64, 6to4, `::ffff:…`, `::7f00:1`), und nicht
  die Plattform-Adresse von Azure (168.63.129.16); auch nicht die Form `::ffff:0:a.b.c.d` (SIIT, achte
  Runde).
- **Gepackte Antworten** (fünfte Runde): httpx bat um gzip und entpackte jedes Stück ganz, bevor die 5 MB
  geprüft wurden; 64 KiB einer gzip-Bombe wurden 67 MB, im Webserver selbst. Jetzt bittet die App um eine
  ungepackte Antwort (`Accept-Encoding: identity`). Packt ein Server trotzdem (gzip, deflate), entpackt sie
  selbst und nie mehr, als von den 5 MB noch übrig ist (`zlib` mit `max_length`). Andere Formen (z. B.
  Brotli), rohes deflate und abgeschnittene Daten lehnt sie ab. Sechste Runde: Auch die gesendeten Bytes
  zählen auf die 5 MB, und nach dem Ende der gepackten Daten darf nichts mehr kommen; `zlib` hängte alles
  Weitere ohne Grenze an (32 Bytes Kalender und 50 MB danach: 2 GB, 10 s).
- **Ein Versuch pro Person auf einmal** (fünfte Runde): Ein zweiter Versuch, während der erste noch liest,
  bekommt 429 und zählt nicht als Versuch. Sonst hielte ein Konto mit seinen 10 Versuchen gleichzeitig
  10 Threads der API bis zu 30 Sekunden.
- **DNS-Rebinding** (Review PR #14, CS 2): Die Verbindung geht an die geprüfte Adresse, der Name steht nur im
  Host-Header und für TLS (SNI, Prüfung des Zertifikats). Ein DNS-Server, der beim zweiten Mal eine interne
  Adresse nennt (z. B. den Metadaten-Dienst von Azure), wird gar nicht mehr gefragt. IPv4 zuerst, weil Azure
  Container Apps über IPv4 hinausgehen.
- **Lesen der Datei** (Review PR #14, CS 2, vier Runden, `app/services/ics_parse.py`): Termine, die sich jede Sekunde oder Minute wiederholen,
  lehnt die App vor dem Ausrechnen ab (ein Termin von 1 KB mit `FREQ=SECONDLY` wären 2,4 Millionen in vier
  Wochen). Ebenso einen Kalender, dessen Serien von ihrem Beginn bis zum Ende der vier Wochen zusammen mehr als
  100 000 Mal vorkämen, geschätzt aus der Regel (Periode aus `FREQ` und `INTERVAL`, mal die Werte der BY-Regeln,
  begrenzt durch `COUNT` und `UNTIL`, dazu die Einzeldaten in `RDATE`). Eine Regel mit `INTERVAL=0` kommt nie
  weiter; sie gilt als kaputt, wie `COUNT=abc` (Review #45). Der Grund: Die Bibliothek rechnet jede
  Wiederholung ab `DTSTART` aus, bevor der erste Termin der vier Wochen kommt; ein Termin `FREQ=HOURLY` ab Jahr 1
  brauchte 16 Sekunden, auch `FREQ=DAILY;BYHOUR=…;BYMINUTE=…` (jede Minute) kam an der ersten Prüfung vorbei.
  Echte Serien bleiben weit darunter (täglich seit 1990: rund 13 000, 0,2 s). Dieselben Grenzen gelten für die
  Regeln der Zeitzonen, die ein Kalender selbst definiert (`VTIMEZONE`): Die Bibliothek rechnet sie aus, sobald
  sie eine Zeit umrechnet, eine Zeitzone `FREQ=HOURLY` ab 1500 kam sonst an allen Prüfungen vorbei (dritte
  Runde). Gezählt werden sie bis 100 Jahre nach den vier Wochen, weil auch ein Termin weit in der Zukunft seine
  Zeit umrechnet; die Zeitzone von Outlook ab 1601 sind rund 2 × 525. Danach werden Wiederholungen
  einzeln und nach Zeit ausgerechnet; Schluss ist nach 2000 belegten Zeiten, 20 000 Terminen oder 8 Sekunden
  (bis zur sechsten Runde 5; auf den 0,25 vCPU von Azure brauchen 40 Wochenserien von Outlook 4,5 s).
- **Ein Prozess pro Kalender** (vierte Runde): Diese Prüfungen fangen nur, was sie kennen. Eine Regel, die nie
  zutrifft (30. Februar, `BYYEARDAY=366`, `BYWEEKNO=53` …), kam durch, und die Bibliothek suchte Tag für Tag bis
  ins Jahr 9999, ohne dazwischen ein Ergebnis zu liefern; die 5 Sekunden kamen so nie zum Zug (60 Termine:
  90 s). Darum liest ein eigener Prozess jeden Kalender und wird nach 11 Sekunden beendet, was er auch gerade
  tut. Die Prozesse kommen von einem Fork-Server (`multiprocessing`, `forkserver`), der das Modul und das
  Hauptmodul (uvicorn) einmal geladen hat; ein Prozess startet so in wenigen Millisekunden. Keine
  Geheimnisse: `app/main.py` startet den Fork-Server beim Start ohne `SECRET_KEY`, `DATABASE_URL` und die
  Mail-Schlüssel in seiner Umgebung (sechste Runde), und der Prozess leert seine Umgebung zusätzlich, bevor er
  liest. Stirbt der Fork-Server, startet die App ihn vor dem nächsten Prozess wieder ohne diese Variablen
  (siebte Runde; vorher startete `multiprocessing` ihn mit der vollen Umgebung, und `ps -wwwE` zeigte sie).
  Im Fork-Server selbst startet kein weiterer (eine Markierung in seiner Umgebung), sonst startete einer den
  nächsten.
- **Speicher und Container** (fünfte Runde): Die App läuft mit 0,5 GiB, uvicorn im selben Container. Ein
  Kalender von 5 MB konnte beim Lesen über 1 GB belegen (eine Zeile `CATEGORIES:` nur aus Kommas: 1,3 GB,
  gemessen von CS 2), und 4 Prozesse mit je 1 GB hätten den Container gesprengt; der Kernel hätte dann auch
  uvicorn beenden können. Jetzt:
  - Der Webserver zählt vor dem Start eines Prozesses Zeilen (höchstens 250 000) und Termine (höchstens
    12 000), ohne etwas zu lesen. Das ist nur ein erstes Sieb; der Prozess zählt nach dem Entfalten der
    Zeilen nochmals, auch `BEGIN;X=1:VEVENT` und gefaltete Zeilen (sechste Runde).
  - Der Prozess behält nur, was belegte Zeiten brauchen (Beginn, Ende, Dauer, Regeln, Ausnahmen, Status,
    Zeitzonen), und nur in Terminen und Zeitzonen; Erinnerungen (`VALARM`), Aufgaben und Ähnliches überspringt
    er ganz (sechste Runde). Titel, Beschreibungen, Teilnehmende und Kategorien liest die Bibliothek nie
    (passt zu FR-32). Werte zählen höchstens 100 000: jedes Komma ausserhalb von Anführungszeichen, auch in
    Parametern, und jede Zeile `RDATE` oder `EXDATE`. Ein BOM am Anfang (Exporte aus Windows) wird entfernt.
  - Ein Prozess für die Seiten und einer für den Tick, je höchstens 128 MiB Adressraum und 11 Sekunden
    Rechenzeit, mit niedrigerer Priorität als uvicorn (`nice` 10, 0,25 vCPU) und `oom_score_adj` 1000: Wird
    der Speicher knapp, beendet der Kernel zuerst einen solchen Prozess, nicht uvicorn. Lässt sich ein Limit
    unter Linux nicht setzen, liest der Prozess nicht. Gemessen unter Linux (`python:3.13-slim`, 0,25 vCPU,
    512 MiB, Spitze des Adressraums `VmPeak`, mit uvicorn und click vorgeladen wie im Container): Ein Prozess
    startet bei 50 MB, 12 000 kleine Termine brauchen 115 MB, 8000 Termine mit Beschreibung (6 MB) 103 MB, die
    Zeile aus Kommas 54 MB. Zwei Prozesse, uvicorn (130 MB) und der Fork-Server bleiben so unter 512 MiB.
  - Stirbt ein Prozess (Rechenzeit, oder der Kernel braucht Speicher), heisst die Meldung «could not be read.
    Try again later», nicht «too large»: Der Kernel beendet ihn zuerst, auch wenn ein anderer Prozess den
    Speicher braucht.
  - Ist der Prozess für die Seiten besetzt, wartet ein Versuch 1 Sekunde und bekommt dann 429 («try again in
    a minute»). Der Tick hat seinen eigenen Prozess; ist der besetzt (ein zweiter Tick), liest er den Rest
    beim nächsten Mal, ohne Fehler auf der Seite des Kalenders. Vorher wartete ein Kalender bis zu 16 Sekunden
    und bekam dann einen Fehler, auch im Tick. Zwei Ticks gleichzeitig lesen nicht beide: Der zweite überlässt
    die Kalender dem ersten (sechste Runde).
- **Eigene Zeitzonen** (dritte und vierte Runde): Die Bibliothek merkt sich die Zeitzonen eines Kalenders für
  den ganzen Prozess unter ihrem Namen und behält die erste. Ein Kalender mit falschem Offset verschob so die
  belegten Zeiten aller, die danach gelesen wurden. Jetzt hat jeder Kalender seinen eigenen Prozess und damit
  seinen eigenen Zwischenspeicher.
- **Zeitzonen von Outlook** (vierte Runde): Outlook schreibt seine Zeitzonen selbst, mit Windows-Namen
  (`W. Europe Standard Time`) und Regeln ab 1601, und die Bibliothek rechnete diese Regeln für jede
  Wiederholung einer Serie neu aus: 40 Wochenserien seit 2010 wurden nach 5 Sekunden abgelehnt (gemessen von
  CS 2; mit der Zeitzone von Google oder Apple 0,4 s). Die Windows-Namen werden vor dem Lesen als die Zeitzone
  nachgeschlagen, für die sie stehen (`WINDOWS_TO_OLSON` aus der Bibliothek, z. B. Europe/Berlin), und die
  eigene Definition des Kalenders wird dann nicht verwendet. Derselbe Kalender braucht jetzt unter 1 s, mit
  den richtigen Zeiten. Für die HSG mit Microsoft 365 ist das der Normalfall. Die eigene Definition kann auch
  veraltet sein: Ein Outlook von vor 2022 gibt Fiji noch Sommerzeit, die es seither nicht mehr hat (Review #45).
- **Andere Namen von Outlook** (fünfte Runde): Outlook und Exchange schreiben oft auch `Customized Time Zone`
  oder übersetzte Namen, mit denselben Regeln ab 1601. Hat eine Zeitzone die Regeln einer bekannten Zone
  (Mitteleuropa, Grossbritannien, Osteuropa, die vier Zonen der USA), liest die App sie als diese Zone, wie
  einen Windows-Namen: 40 Serien in 1 s statt Ablehnung. Verglichen werden Offsets, Monate, Sonntage und die
  Uhrzeit des Wechsels, damit eine Zone mit denselben Sonntagen, aber anderer Stunde (Chisinau, Havanna)
  nicht als bekannte gilt (sechste Runde). Andere Regeln ab 1601, die weiterlaufen, beginnen 1970: Die
  Zeiten seither sind dieselben, und es sind 56 statt 425 Jahre zum Ausrechnen.
- **Übrige Zeitzonen von Outlook** (Review #45, CS 2): Auch ab 1970 geht die Bibliothek für jeden Vergleich
  zweier Zeiten die Wechsel seit dem Start durch. 40 Wochenserien in den Regeln von Sydney unter einem eigenen
  Namen brauchten so 9,6 s Rechenzeit, mehr als die 8 s zum Lesen. Hat eine Zeitzone die Form, die Outlook
  schreibt (ein `STANDARD` und ein `DAYLIGHT`, jedes Jahr am n-ten oder letzten Wochentag eines Monats), baut
  die App aus ihren Regeln eine Zone von `zoneinfo` (eine POSIX-Regel, `_zone_of_rules`). Die kostet so viel wie
  eine benannte Zone: 0,9 s für die 40 Serien, mit denselben Zeiten wie in Australia/Sydney. Ihre Regeln gelten
  dann für jedes Jahr, auch vor ihrem Start; so alte belegte Zeiten gibt es nicht. In der Stunde, die es beim
  Wechsel zur Sommerzeit nicht gibt, gilt eine Zeit als vor dem Wechsel, wie bei einer benannten Zone; die
  Bibliothek nahm sie als danach. Andere Formen (ein Datum statt eines Wochentags, ein Ende, mehrere Regeln,
  beide Wechsel im selben Monat) liest weiter die Bibliothek, ab 1970, ebenso eine Regel, die zoneinfo ablehnen
  sollte, statt den ganzen Kalender abzulehnen (Review #45, zweite Runde).
- **Trennen während des Lesens** (Review PR #14, CS 2, dritte Runde): Der Tick liest den Link bis zu
  10 Sekunden. Weder der Tick noch das Verbinden halten dabei eine Transaktion oder Verbindung der Datenbank
  offen (vierte Runde). Danach lädt er den Kalender neu und gesperrt (`FOR UPDATE`) und speichert nur, wenn
  er noch verbunden ist; sonst schrieb er nach dem Trennen oder einem neuen Link die alten belegten Zeiten
  zurück. «Derselbe» heisst: gleicher Kalender und gleicher Zeitpunkt des Verbindens (`connected_at`); seit
  #50 ist ein neu verbundener Link eine neue Zeile. Wer trennt und denselben Link neu verbindet, während der
  Tick liest, bekam sonst dessen älteres Ergebnis, oder gleich nach dem Verbinden einen Fehler (Review PR #41,
  CS 2). Ebenso prüft der Tick vor dem Lesen, ob der Kalender noch derselbe ist: Er lädt die fälligen
  Kalender am Anfang, und ein eben entfernter oder ersetzter Link wurde sonst noch einmal gelesen. Das
  Entfernen sperrt die Zeile des Kalenders zuerst, wie der Tick, und wartet so auf ihn statt eines Deadlocks.
- **Tick-Job** (Review PR #14, CS 2): zuerst die Fristen von FR-12, dann die Kalender, höchstens 60 Sekunden pro
  Tick. Der Rest kommt im nächsten Tick dran, die ältesten zuerst; Kalender, die beim letzten Mal nicht
  lesbar waren, zuletzt.
- **Gemessen für #50** (CS 1, 02.12.2026), weil bis zu 3 Kalender pro Person den Tick bis 3-mal so lang
  machen. Im Container wie auf Azure (`python:3.13-slim`, 0,25 vCPU, 512 MiB), gegen Postgres, auf einem
  Laptop mit ARM; die x86-Kerne von Azure können langsamer sein.
  - 12 öffentliche Google-Kalender (je rund 320 Termine) in einem Tick: 6,8 bis 7,6 s, also rund 0,6 s pro
    Kalender mit Abruf.
  - Nur das Lesen, Outlook-Zeitzone: 10 Wochenserien und 300 Termine (112 KB) 0,4 s; 20 Serien und
    1000 Termine (371 KB) 1,2 s; 20 Serien und 2000 Termine (741 KB) 3,5 bis 4,5 s; 40 Wochenserien seit 2010
    rund 5 s (auf dem Laptop ohne Limit 0,9 s). 40 solche Serien und 2000 Termine brauchen über 8 s und werden
    abgelehnt («takes too long to read»), siehe «Offen».
  - Ein Tick schafft so bei 0,6 s pro Kalender rund 100 Kalender, bei 1,5 s rund 40. Kalender über 2,5 s
    teilen sich 20 s, bei 5 s also rund 5 pro Tick. Bei 50 Personen mit im Schnitt 1 bis 2 kleinen Kalendern
    (50 bis 100) reicht ein Tick. Haben alle 3 (150), bleibt rund ein Drittel für den nächsten Tick, und diese
    Kalender sind bis 20 Minuten alt statt 10 (FR-32 verlangt höchstens 15).
  - Der Tick selbst passt immer in seine 10 Minuten: Nach 60 s beginnt er keinen Kalender mehr und endet so
    spätestens nach rund 85 s (ein Kalender braucht höchstens 10 s zum Laden und 11 s zum Lesen). Das liegt
    unter den 90 s, die der Job wartet (`curl --max-time 90` in `infra/azure-setup.sh`), und unter den 240 s
    des Ingress.
  - Darum bleiben es vorerst 60 s. Reicht das nicht (Messung auf Azure, viele Personen mit 3 Kalendern),
    ginge `SYNC_BUDGET` auf 120 s, zusammen mit `--max-time 150` beim Job. Ein Tick dauerte dann höchstens
    rund 145 s, immer noch unter den 240 s des Ingress.
- **Der Kalender-Link ist vertraulich** (Review PR #14, CS 2): Wer ihn hat, sieht die belegten Zeiten der Person,
  bei Google auch die Titel. Er steht in der Datenbank (bei Azure verschlüsselt gespeichert, lesbar nur mit
  den Zugangsdaten der Datenbank), nie in den Logs, nie in einer Antwort der API, und wird beim Entfernen des
  Kalenders gelöscht. Die Kalenderseite zeigt nur den Namen und den Host des Links (#50).
  Zusätzlich in der App verschlüsselt ist er nicht (Entscheid CS 1: dafür bräuchte es eine neue Bibliothek und
  einen Schlüssel, der sich nicht mehr wechseln lässt, ohne alle Links zu verlieren). CS 2 führt ihn im
  Threat Model als sensible Daten.

## Abweichungen vom Wortlaut der FRs (für den Report)

Vorschlag CS 1; seit 18.12.2026 in `docs/requirements.md` übernommen, dort gilt der Wortlaut (der eigene Feed
steht jetzt als FR-44):

> **FR-31:** The system shall let a student connect up to three external calendars (Microsoft 365/Outlook,
> Apple/iCloud Calendar or Google Calendar) by the links of the published calendars after giving explicit
> consent, and remove each of them at any time, which deletes its stored link and the calendar information
> read from it. (Up to three since the weekly of 2.12.2026, #50.)

> **FR-36:** The system shall, when a slot is booked, send each student a calendar invitation by e-mail with
> date, time, partner's name, interview focus, meeting format and the meeting place or online link, which
> their calendar adds itself. Students may instead subscribe to their own Sankt Ready calendar feed.

> **FR-37:** The system shall update the calendar entries of FR-36 when the setup of FR-11 changes and remove
> them when the booking is cancelled (FR-10, FR-12, FR-29), in both cases within 5 minutes.

FR-35 gibt es nicht mehr (CS 1, 25.11.2026).

## Bekannt und bewusst so

- **Google-Feeds** enthalten die Titel der Termine. Der Parser liest sie, gespeichert oder geloggt wird nichts
  davon. Outlooks Link «Can view when I'm busy» enthält gar keine Titel.
- **Abonnierte Feeds** lädt Outlook nur alle paar Stunden, Google alle 8 bis 24 Stunden neu; Apple lässt 5
  Minuten zu. Für FR-37 zählen darum die Einladungen per Mail.
- Der Tick-Job liest die verbundenen Kalender nacheinander, höchstens 60 Sekunden pro Tick, gemessen rund
  100 kleine Kalender (siehe «Gemessen für #50»). Bei vielen Personen wäre das parallel zu machen; bis dahin
  kommen sie über mehrere Ticks dran.
- **Teams-Meetings** (Knopf «Create a Teams meeting», Branch `cs1/teams-link`): Wer eines erstellt, hat die
  Session zweimal im Kalender, einmal als Einladung von Sankt Ready und einmal als Teams-Meeting mit eigener UID.
  Nach einem Storno entfernt Sankt Ready nur seine Einladung; das Teams-Meeting kann es ohne Graph-Rechte nicht
  löschen. Ist im Setup ein Teams-Link gespeichert, sagen die Storno-Mail und die Meldung in der Übersicht darum,
  dass man es in Teams absagen oder aus dem Kalender entfernen soll (Entscheid CS 1).

## Offen

1. **Brevo-SMTP-Relay für Outlook:** Ein SMTP-Schlüssel in Brevo (Konto CS 1), als Secrets `SMTP_USER`,
   `SMTP_PASSWORD` in Azure, dazu `MAIL_BACKEND=smtp`, `SMTP_HOST=smtp-relay.brevo.com`, `SMTP_PORT=587`,
   `SMTP_STARTTLS=true`. Bis dahin kommen Einladungen in Outlook nur als Anhang an. **Getestet am 10.12.2026**
   (Branch `cs1/invite-smtp`, verworfen): Über das Relay kam die Einladung mit `text/calendar; method=REQUEST` als
   Teil der Mail an, wie Outlook sie für eine Besprechungsanfrage braucht (in Outlook nicht angesehen). Brevo
   ersetzt aber den Textteil durch HTML mit Pixel, und Exchange nimmt die Notiz des Eintrags aus diesem HTML-Teil.
   Gegen das Pixel in der Notiz hilft das Relay also nicht (Runbook unter NFR-5, «Pixel in der Notiz einer
   Einladung»); vorerst nicht weiterverfolgt.
2. **Test mit echten Postfächern:** In Outlook mit echten HSG-Konten erledigt: Einladung, Update und Absage
   sieht CS 1 immer wieder, seit sie live sind (Einladung und Absage seit #14, 30.11.2026; verschobene Termine
   seit #61, 7.12.2026); eigene Beobachtung, ohne Protokoll (18.12.2026). «Abgelehnt» nach dem Wechsel des
   TXT-Eintrags für #66 seit 7.12.2026 (Runbook). Offen sind Gmail und Apple Mail. Die Tests bilden die
   Antworten von Outlook, Gmail und Apple nach. Eine echte haben wir gesehen (7.12.2026): «Abgelehnt» am iPhone
   mit dem HSG-Konto, auf eine Einladung von Gmail. Exchange schreibt sie (`PRODID`), `text/calendar` als
   Alternative ohne Anhang, `ATTENDEE` mitten in der Adresse gefaltet. Lokal bestand sie alle Prüfungen bis auf
   die Buchung, mit der echten Signatur und dem echten DNS; `outlook_ics` ist ihr nachgebildet. Zählen kann nur eine
   Antwort, die über den Mailserver der HSG geht (Outlook, oder Apple Mail mit dem HSG-Konto): Alle Adressen
   sind `@student.unisg.ch`, und Gmail mit «Senden als» signiert als `gmail.com`.
3. **FR-8 (CS 2):** Die Mail nach der Buchung ist jetzt die Mail mit der Einladung (`booked_mail`). CS 2 kann
   sie zur Bestätigung von FR-8 umschreiben; die Stelle in `book()` war mit CS 2 abgesprochen (Review PR #5).
4. ~~**FR-29 (Sperre):**~~ erledigt (29.11.2026): Stornos wegen einer Sperre schicken die Absage für den Kalender mit, wie jedes andere Storno (`jobs.suspension_cancellations`, Test in `tests/api/test_suspension.py`).
5. **Grosse Outlook-Kalender auf Azure** (gemessen für #50): Auf 0,25 vCPU wird ein Kalender mit 40 Wochenserien
   seit 2010 und 2000 Terminen abgelehnt, weil das Lesen über 8 s dauert. Mit einem echten Kalender der HSG
   auf Azure prüfen, wie gross solche Kalender sind. Ist das ein Problem, wären die 8 s oder die CPU des
   Containers zu erhöhen.
