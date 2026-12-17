# Runbook: Sankt Ready auf Azure

Stand: 7.12.2026 · Verantwortlich: CS 1 (Thierry) · Entscheide: ADR-0001 (Stack), ADR-0002 (Hosting)

## Auf einen Blick

| | |
|---|---|
| Adresse | https://sanktready.ch (eigene Domain, seit 28.11.2026; `www` leitet weiter) |
| Abo | Azure for Students (Tenant Universität St. Gallen), 100 $ Guthaben |
| Region | **Poland Central** (`polandcentral`, EU) für alle Ressourcen; Begründung in ADR-0004 |
| Ressourcengruppe | `rg-sanktready` |
| Mail | Brevo (Daten in der EU), Absender `noreply@sanktready.ch`; Antworten an diese Adresse nimmt Forward Email an und gibt sie per Webhook an die App (#46, #66); die Kontaktadresse `hello@` aus Impressum und Datenschutzerklärung leitet es an CS 1 und CS 2 weiter (9.12.2026) |
| Image | GHCR: `ghcr.io/luggias/aip-sankt-ready:<commit>` (erster Deploy: `ghcr.io/thierrysuhner/sankt-ready`) |

**NFR-5, Datenstandort:**
- Alle personenbezogenen Daten liegen in der EU, in Polen: die Datenbank, die Container und die Logs in `polandcentral`.
  Ausnahmen, alle unten: Antworten auf Kalender-Einladungen und auf Mails der App laufen über Forward Email (USA)
  an die App, die davon nur eine Ablehnung als Markierung behält; Mail an die Kontaktadresse `hello@` geht über
  Forward Email in die Postfächer von CS 1 und CS 2; und der freiwillige Videocall gibt Zoom (USA)
  Verbindungs- und Nutzungsdaten.
- Die Schweiz war geplant, Azure hat dort aber keinen Postgres-Server für das Studenten-Abo angelegt (ADR-0004).
- Der Mailversand läuft über Brevo in der EU. Dabei gehen nur E-Mail-Adresse, Betreff und Mailtext an Brevo. Mail
  an `noreply@` geht nicht an Brevo, sondern an Forward Email (nächster Punkt): Antworten auf Einladungen und jede
  Antwort auf eine Mail der App, denn `MAIL_REPLY_TO` ist in Produktion bewusst leer (Abschnitt «Konfiguration der
  Container App»).
  - **Auftragsverarbeitung (DPA, gelesen am 9.12.2026):** Das DPA ist Anhang 3 der Terms of Service von Brevo
    (`brevo.com/legal/termsofuse/`, Version vom 1.10.2025) und gilt mit dem Konto, ohne eigene Unterschrift.
    Vertragspartner ist Brevo SAS in Paris; die Zusatzbedingungen mit Brevo GmbH (Berlin) gelten nur für Firmen
    mit Sitz in der Schweiz, Deutschland oder Österreich. Wir sind Verantwortliche, Brevo ist Auftragsverarbeiter
    (3.1). Gehostet wird bei OVH in Frankreich und bei Google Cloud in Belgien; davor steht Cloudflare (USA) als
    CDN und Firewall, mit Servern in den USA und der EU, über das DPF und Standardvertragsklauseln (Annex 2). Die
    Schweiz zählt im DPA zum EWR; Übermittlungen ausserhalb stützen sich auf Standardvertragsklauseln oder das DPF
    (9). Neue Unterauftragnehmer meldet Brevo per Mail oder im Konto, und bei einem Verstoss gegen EU-Recht kann
    man innert 30 Tagen kündigen (7.3). Nach dem Ende des Vertrags löscht Brevo auf Anfrage innert 3 Monaten
    (5.3).
  - **Was Brevo speichert:** Beim Versand über die API, wie bei uns, nur Nutzungsdaten (Annex 1): Empfänger,
    Betreff, Zeit, eine Vorschau des Inhalts (in den Einstellungen abschaltbar) und, mit Pixel und umgeschriebenen
    Links, Öffnungen und Klicks mit der IP-Adresse. Für die Fristen sind laut DPA wir zuständig (4.3); eine Frist
    für die Logs nennt es nicht.
  - **Tracking (Stand 10.12.2026):** Das UTM-Tracking ist aus (CS 1); es hängt nur Parameter an Links an, für die
    Statistik der Zielseite. Die Links zeigen direkt auf `sanktready.ch`, Klicks zählt Brevo also nicht.
  - **Pixel:** Brevo setzt in jede HTML-Mail ein Pixel. Bis #84 kamen die Mails als reines `text/html` an, weil die
    App nur `textContent` schickte und Brevo daraus HTML machte, das Pixel zuoberst; Apple Kalender zeigte es als
    Link in der Notiz einer Einladung, und daran hat #84 nichts geändert (nächster Punkt). Seit #84 schickt die App
    einen eigenen HTML-Teil mit (`html_body` in `app/services/email.py`): Die Mail ist multipart mit unserem Text-
    und HTML-Teil, das Pixel steckt in unserem HTML-Teil. In den 30 Tagen bis 9.12.2026 zählte Brevo 139
    zugestellte Mails, 175 Öffnungen, davon 127 eindeutige, und 0 Klicks
    (`GET /v3/smtp/statistics/aggregatedReport`, nur Zahlen).
  - **Pixel in der Notiz einer Einladung (Test vom 10.12.2026, CS 1):** Eine Buchung vom 10.12.2026 um etwa
    17:55 UTC, nach dem Deploy von #84, in Apple Mail am Mac mit dem HSG-Konto angenommen: Die Notiz begann weiter
    mit `[https://…sendibt2.com/tr/op/…]` über «Hello,». Grund: Die Postfächer der HSG sind Exchange Online, und
    Outlook ersetzt beim Import einer Einladung die `DESCRIPTION` durch den ersten `text/html`-Teil der Mail
    (Microsoft, MS-STANOICAL, «[RFC6047] Section 2.4 Content-Type Header Field», V0346). Apple Kalender zeigt den
    Eintrag so, wie Exchange ihn anlegt.
    - **Versuch über das SMTP-Relay** (Branch `cs1/invite-smtp`, nie gepusht): zwei Einladungen über
      `smtp-relay.brevo.com:587` als echte Einladung (iMIP), nur mit `text/plain` und `text/calendar`, an die
      eigene HSG-Adresse. Brevo nahm sie an (250) und ersetzte `text/plain` durch `text/html` mit dem Pixel
      (zweimal: für Outlook und versteckt für alle anderen); `text/calendar; method=REQUEST` und die
      `DESCRIPTION` kamen unverändert an (neu als base64). SPF, DKIM und DMARC bestanden. Die Notiz in Apple
      Kalender begann trotzdem mit dem Pixel. Die Doku von Brevo zum Relay (`developers.brevo.com`) sagt zu Pixel
      und HTML-Teil nichts.
    - **Folgerung:** Mit Brevo steht das Pixel bei HSG-Konten auf jedem Weg in der Notiz; weglassen geht nur im
      Enterprise-Plan. CS 1 hat den Branch am 10.12.2026 verworfen: Das Relay brächte nur, dass Outlook eine
      Besprechungsanfrage statt der Datei `invite.ics` bekommt. Offen, beides ungetestet und von CS 1 und CS 2 zu
      entscheiden: eine Einladung ganz ohne Text- und HTML-Teil (braucht für den Text eine zweite Mail, also das
      doppelte Mail-Budget), oder ein anderer Anbieter ohne Tracking für die Einladungen.
    - Die zwei Testmails zählen in der Statistik von Brevo für den 10.12. mit.
  - **Einwilligung pro Kontakt (CS 1, 9.12.2026):** Settings → Contacts → Per-contact pixel tracking consent auf
    **Yes**, und «Track contacts whose consent is unknown» auf **No**. Laut Brevo gilt das auch für die API
    (`help.brevo.com`, Artikel «About email tracking pixels and the CNIL recommendation in Brevo»).
  - **Was das bewirkt** (API-Doku zu `POST /v3/smtp/email` auf `developers.brevo.com`, Felder
    `contactPixelTrackingConsent` und `removeTrackingPixel` pro Empfänger; gelesen von CS 2 und CS 1 am
    10.12.2026): Ohne Einwilligung **anonymisiert** Brevo Öffnungen und Klicks, sie zählen nur noch in der
    Gesamtstatistik («counted in aggregate statistics only»). Nur mit Einwilligung ordnet Brevo sie einer Person
    zu. Der DPA (Annex 1) nennt allgemein Zeit und IP-Adresse pro Öffnung; ob das auch für anonymisierte Öffnungen
    gilt, sagt die Doku nicht. **Das Pixel bleibt** in jeder Mail («the open pixel is
    added as usual»): Weglassen geht nur mit `removeTrackingPixel`, und das wirkt nur im Enterprise-Plan (bei
    anderen Konten wird es übergangen); Klicks lässt es unverändert. Einen Header zum Abschalten dokumentiert
    Brevo nicht.
  - **Geprüft am 10.12.2026:** `aggregatedReport` für den 10.12.: 1 zugestellte Mail, 1 Öffnung, wie bei der
    anonymen Zählung zu erwarten. Zu welcher Mail die Öffnung gehört, sagen die Zahlen nicht: Brevo zählt sie am
    Tag, an dem sie passiert (am 9.12. 4 Öffnungen, aber keine Mail). Die Datenschutzerklärung nennt das Pixel
    und die anonyme Zählung seit 10.12.2026 (Abschnitt 2, «E-mails»; #86).
  - **Logs und Vorschau:** Ohne eigene Regel behält Brevo die Logs und die Vorschau jeder Mail **unbegrenzt**
    (`help.brevo.com`, «Configure a custom retention period for your transactional logs and email previews»).
    Einstellen unter Settings → Transactional emails → Retention rules: alle Absender, **1 Monat** (das Minimum,
    Brevo braucht es für Spam-Erkennung und Reputation), und «**Never store previews**». Die Frist wirkt auch auf
    alte Logs, die Einstellung zur Vorschau nur auf neue Mails; die Vorschauen von vorher verschwinden mit ihren
    Logs nach spätestens einem Monat. **Eingestellt von CS 1 am 9.12.2026**; die Datenschutzerklärung nennt die
    Frist und keine Vorschau mehr.
  - **Abmelden-Link (Risiko, seit `cs1/mail-block` von der App abgefangen):** Brevo hängt jeder Mail einen Header
    `List-Unsubscribe` mit einem Link zu Brevo an (gesehen an einer Mail der App vom 8.12.2026). Outlook und Gmail
    zeigen dafür «Abmelden». Abschalten oder durch `List-Help` ersetzen geht laut Brevo nur im Enterprise-Plan. Wer
    sich so abmeldet, landet auf der Sperrliste für Transaktions-Mails (DPA 6.1: Brevo führt Abmeldungen selbst
    aus). Danach stellt Brevo dieser Person **keine Mail der App mehr zu**, auch keine Buchung und keine Einladung;
    im Log steht «Blocked», und beim Senden antwortet die API trotzdem mit Erfolg. Stand 9.12.2026: niemand auf der
    Liste (`GET /v3/smtp/blockedContacts`, Anzahl 0).
    - **Was die App tut** (`app/services/mail_blocks.py`): Der Tick liest alle 10 Minuten die ganze Sperrliste (100
      pro Seite, älteste zuerst) und setzt bei einem Konto mit dieser Adresse `users.mail_blocked_at` auf die Zeit
      von Brevo; steht die Adresse nicht mehr drauf, löscht er sie. Adressen ohne Konto speichert die App nicht.
      Jeder Grund zählt (abgemeldet, als Spam markiert, Hard Bounce, im Konto gesperrt): Wer sich einloggen kann,
      will die Mails seiner Sessions. Die Übersicht zeigt dann «Our e-mails no longer reach you» mit dem Knopf
      «Receive e-mails again» (`DELETE /api/me/mail-block`); die App gibt bei Brevo nur die eigene Adresse frei
      (`DELETE /v3/smtp/blockedContacts/{email}`, 404 heisst «nicht gesperrt» und gilt als erledigt). Brevo fragt
      sie dabei nur, solange der Tick die Adresse gesperrt fand, und höchstens 5-mal in 15 Minuten pro Konto
      (`rate_limit.mail_unblocks_by_user`, danach 429). Mails aus der Zeit der Sperre kommen nicht nach.
    - **Nie ein Teil der Liste** (Review von PR #82 durch CS 2): Eine unvollständige Liste würde die Meldung aller
      Fehlenden löschen. Darum bricht der Tick ab, wenn die Liste mehr als 5000 Adressen hat, wenn sich `count` von
      Brevo zwischen den Seiten ändert (eine Freigabe während des Lesens verschiebt die Seiten danach) oder wenn
      das Lesen länger als 20 Sekunden dauert (der Job läuft als letzter, und `curl` gibt dem Tick 90). Das Ende
      ist die erste nicht volle Seite; nach einer vollen 50. Seite fragt er einmal mehr.
    - **Nur mit `MAIL_BACKEND=brevo`**, lokal und in der CI fragt die App Brevo nie. Beim Wechsel auf das SMTP-Relay
      (`MAIL_BACKEND=smtp`) ist die Prüfung aus, obwohl die Sperrliste dort genauso gilt: dann `make_blocklist`
      anpassen.
    - **Fehler:** Erreicht der Tick Brevo nicht oder bricht er ab (siehe oben), steht in seiner Antwort
      `sync_mail_blocks_failed: 1` und im Log «Tick job sync_mail_blocks failed» mit dem Grund; die Konten behalten
      ihren Stand, der nächste Tick versucht es wieder. Beim Freigeben antwortet die App mit 502 («Our mail service
      could not be reached»), und die Meldung bleibt.
    - **Von Hand:** Settings → Transactional emails → Blocked or Unsubscribed contacts, oder dieselbe API. Wieder
      freigeben nur, wenn die Person es will; die Meldung in der App verschwindet mit dem nächsten Tick.
    - **Nach dem Deploy geprüft (CS 1, 11.12.2026):** In einer Mail der App («Forgot password») an die eigene
      HSG-Adresse «Abmelden» geklickt; danach stand die Meldung in der Übersicht. Nach «Receive e-mails again» war
      `users.mail_blocked_at` des Kontos leer, die Sperrliste von Brevo hatte 0 Einträge, und eine neue Mail kam an.
      Wiederholen mit denselben Schritten; die Meldung kommt nach höchstens 10 Minuten. Outlook zeigt «Abmelden»
      nicht bei jeder Mail und nie im Junk-Ordner; dann den `https`-Link aus dem Header `List-Unsubscribe`
      (Nachrichtendetails) im Browser öffnen, er wirkt gleich. Die App lässt `startDate` und `endDate` weg,
      und die Referenz von Brevo nennt dafür keinen Standard-Zeitraum: Zeigt die API später weniger Adressen als die
      Liste im Konto, braucht es beide (ab 2026-11-22, dem Tag des Kontos). Die Referenz sagt auch nicht, ob `count`
      die ganze Liste zählt oder nur die Seite: Bei mehr als 100 Adressen und `count` pro Seite bricht jeder Tick
      mit «Brevo's block list changed while it was read» ab; dann den Vergleich in `blocked()` anpassen.
- **Antworten auf Kalender-Einladungen** (#46): Outlook schickt «Angenommen» oder «Abgelehnt» an den
  Organisator `noreply@sanktready.ch`, auch mit `RSVP=FALSE`. Diese Mails nimmt **Forward Email** an (MX,
  Server in den USA) und gibt sie seit #66 per Webhook an die App (`POST /api/calendar/replies`, in Polen).
  Die App wertet nur «Abgelehnt» aus (`docs/calendar.md`) und speichert davon nur eine Markierung an der
  Buchung, nichts aus der Antwort; alles andere verwirft sie, und im Log steht nur das Ergebnis. Kein Postfach,
  niemand von uns liest die Antworten. Abwägung im Threat Model, Abschnitt 6.
  - **Was Forward Email behält** (Datenschutzerklärung, `forwardemail.net/en/privacy`, gelesen am 7.12.2026):
    Weitergeleitete Mail nur im Speicher, Fehler-Logs mit Headern 7 Tage. Jede Antwort mit 4xx oder 5xx
    landet 7 Tage im Log, mit Envelope und Headern (ohne Text und Anhänge) und womöglich IP und Hostname des
    sendenden Servers. Mail an `noreply@` bekommt 250 und kommt nicht ins Log, solange die App den Webhook mit
    200 beantwortet; ist sie nicht erreichbar, bekommt der sendende Server 421 («Webhook statt verwerfen»,
    Abschnitt «Eigene Domain»), und auch diese Mail liegt 7 Tage im Log. Jede andere Adresse ausser `hello@`
    (Kontakt, Abschnitt «Eigene Domain») bekommt 550 (auch `postmaster@`, `abuse@` oder ein Tippfehler in
    `noreply@`): Dann liegen Absender, Empfänger und Betreff 7 Tage dort, bei einer Antwort auf eine
    Einladung meist mit dem Namen der anderen Person im
    Betreff.
  - **Was eine Antwort enthalten kann:** Name und Adresse der antwortenden Person und ihre Zusage oder
    Absage, dazu alles aus der Einladung: der Titel mit dem Namen der anderen Person und dem Format, Beginn
    und Ende, Ort oder Meeting-Link, der Link zur Session und in der Beschreibung Fokus und Vorbereitung, so
    wie die beiden sie geschrieben haben. Ob Outlook die Beschreibung mitschickt oder die Einladung anhängt,
    haben wir noch nicht gesehen; wir rechnen darum mit allem.
  - **Keine Grundlage für die USA** (gelesen am 7.12.2026, Review CS 2 zu #48): Forward Email nennt für sich
    keine Zertifizierung unter dem Data Privacy Framework (DPF); seine GDPR-Seite (`forwardemail.net/en/gdpr`)
    nennt noch das alte Privacy Shield. Als DPF-zertifiziert führt sie Cloudflare, GitHub, Google und Stripe,
    die Server laufen aber vor allem bei DataPacket (USA/UK), DigitalOcean und Vultr (USA), alle drei ohne
    DPF. Das DPA (`forwardemail.net/en/dpa`) passt für die Schweiz nur die Standardvertragsklauseln der EU an
    (kein eigener Zusatz) und gilt für den «Customer», der die Terms angenommen hat. Wir nutzen den
    Gratis-Plan ohne Konto und haben weder Terms noch DPA angenommen: Für die Übermittlung in die USA greift
    also keine Grundlage. Als Restrisiko akzeptiert (Threat Model, Abschnitt 6).
- Der CV-Upload (FR-19) schickt das PDF an Claude auf **Amazon Bedrock**, über das Profil
  `eu.anthropic.claude-sonnet-4-6`: Es rechnet nur in EU-Regionen. Die App speichert das PDF nicht; Bedrock speichert laut AWS weder Eingaben noch Antworten und trainiert nicht damit (ADR-0005).
- Der **Videocall in der App** (ADR-0006, Erweiterung von FR-11, freiwillig) läuft über das Zoom Video SDK.
  Ton, Bild, Bildschirm und Chat gehen über Zoom-Server in Deutschland und den Niederlanden und werden nicht
  aufgezeichnet. Zoom (USA) erhält zusätzlich Verbindungs- und Gerätedaten (IP-Adresse, Browser) und
  Nutzungsdaten des SDK, verarbeitet in den USA, dazu den Vornamen als Namen im Call (`call.py`, `_first_name`;
  Review von CS 2 zu #79).
  Bei uns gespeichert werden der zufällige Name der Zoom-Session pro Buchung, wann jemand den Hinweis dazu
  bestätigt hat und wann jemand zum ersten Mal ein Token holte (`call_joins.joined_at`; sperrt die No-Show-Meldung).
  Unabhängig vom Call speichert eine Buchung, wer sie früher beendet hat und wann (`ended_by`, `ended_at`, #54).
  Vor dem ersten Call zeigt die App diesen Hinweis; wer Zoom nicht will, nimmt einen Teams-Link.
- Im Repository stehen keine echten Daten und keine Schlüssel; gitleaks prüft das in der CI.
- **Kalender (FR-31, FR-32):** Gespeichert werden nur Beginn und Ende belegter Zeiten der nächsten vier Wochen.
  Der Link zum veröffentlichten Kalender ist **sensibel**: Er gibt Lesezugriff auf die belegten Zeiten (bei
  Google mit Titeln). Er liegt nur in der Datenbank, nie in Logs oder Antworten der API, und wird beim Trennen
  gelöscht (`docs/calendar.md`).

## Aufbau

```mermaid
flowchart LR
  user([Studierende<br/>Browser]) -- HTTPS --> dns[sanktready.ch<br/>A-Eintrag]
  dns --> ingress
  subgraph azure["Azure, polandcentral, rg-sanktready"]
    subgraph cae["Container Apps Environment cae-sanktready-plc"]
      ingress[Ingress<br/>TLS, verwaltetes Zertifikat] --> app["Container App ca-sanktready<br/>FastAPI + gebautes Frontend<br/>0–1 Replica, 0.25 vCPU / 0.5 GiB<br/>bis zur Bewertung 1 Replica, 0.5 vCPU / 1 GiB"]
      job["Container Apps Job job-sanktready-tick<br/>alle 10 min"] -- "POST /internal/tick<br/>X-Tick-Secret" --> ingress
    end
    app -- "TLS, sslmode=require" --> pg[("PostgreSQL Flexible Server<br/>psql-sanktready, B1ms, 32 GiB")]
    cae -. Logs .-> logs[(Log Analytics<br/>log-sanktready, max. 0.1 GB/Tag)]
  end
  app -- "HTTPS API" --> brevo[Brevo<br/>EU]
  user -. "Videocall mit Token der App<br/>(ADR-0006)" .-> zoom[Zoom Video SDK<br/>Medien DE/NL]
  brevo --> inbox([HSG-Postfach])
  inbox -. "Antwort an noreply@<br/>(MX, #46)" .-> fe[Forward Email<br/>USA]
  fe -. "Webhook HTTPS<br/>(#66)" .-> ingress
  gh[GitHub Actions] -- "Image" --> ghcr[(GHCR)]
  ghcr -- "Pull mit Token" --> app
  gh -- "OIDC, Managed Identity<br/>id-sanktready-deploy" --> app
```

| Ressource | Name | Zweck |
|---|---|---|
| Ressourcengruppe | `rg-sanktready` | alles für Sankt Ready |
| Log Analytics | `log-sanktready` | Logs der Container, 30 Tage, Tageslimit 0.1 GB |
| Container Apps Environment | `cae-sanktready-plc` | Netzwerk, Ingress, Logs |
| Container App | `ca-sanktready` | API und Frontend in einem Container (Port 8000) |
| Container Apps Job | `job-sanktready-tick` | ruft alle 10 min `/internal/tick` auf: unbestätigte Registrierungen löschen (FR-23), später Erinnerungen und Sperren (FR-9, FR-12, FR-30) |
| PostgreSQL Flexible Server | `psql-sanktready` | Datenbank `sanktready`, Version 16 |
| Managed Identity | `id-sanktready-deploy` | Login von GitHub Actions (OIDC), Rolle Contributor nur auf `rg-sanktready` |

Eingerichtet mit `infra/azure-setup.sh` (Schritte `base`, `core`, `deploy-id`, `budget`) und
`infra/set-secrets.sh` (persönliche Zugangsdaten, von Hand ausgeführt).

## Kosten: Regeln, damit es bei (fast) 0 $ bleibt

- **Postgres:** nur **ein** B1ms-Server. Das Gratis-Kontingent (750 h, 32 GB pro Monat) gilt für alle Server zusammen.
  Speicher fix 32 GiB, **Autogrow aus**, kein High Availability, kein Geo-Backup, Backups 7 Tage. Die PDFs zu
  Sessions (#55) liegen in derselben Datenbank: zusammen höchstens 2 GB, nach 7 Tagen gelöscht.
- **Container App:** `minReplicas 0`, ausser für Demo und Lasttest (siehe unten). Bleibt im monatlichen Gratis-Kontingent.
  **Bis zur Bewertung** läuft sie aber immer, mit 0.5 vCPU / 1 GiB (Entscheid CS 1, 17.12.2026); das geht über das
  Gratis-Kontingent hinaus (180 000 vCPU-Sekunden und 360 000 GiB-Sekunden, bei dieser Grösse je etwa 4 Tage).
  Nach den Preisen für `polandcentral` kostet ein Monat dann etwa 10 $, wenn Azure die Replica meist als «idle»
  abrechnet, und höchstens etwa 34 $, wenn alles als «active» zählt (vCPU 0.000024 $ pro Sekunde aktiv und
  0.000003 $ im Leerlauf, Speicher 0.000003 $ pro GiB-Sekunde; Review CS 2 zu #114). Die Warnung bei 20 $ kann
  darum anschlagen.
- **Log Analytics:** Tageslimit 0.1 GB; die ersten 5 GB pro Monat sind gratis.
- **Region:** alles in `polandcentral`, weil Datenverkehr zwischen Regionen extra kostet. Die Policy des Abos erlaubt nur fünf Regionen (ADR-0004).
- **Budget-Warnungen:** Budget `sankt-ready` über 50 $; E-Mail an CS 1 bei 20 $ (40 %) und 50 $ (100 %).
- **Zoom Video SDK:** ohne Kreditkarte, also ohne Kosten; CS 1 behält das Gratiskontingent im Blick (Abschnitt «Videocall»).
- **Kosten prüfen:** Portal → Cost Management → Cost analysis, Bereich `rg-sanktready`.

## Warum diese Werte

Fragen aus der Review von PR #4 (CS 1), hier beantwortet, damit die Entscheide nachvollziehbar bleiben.

**PostgreSQL 16**
- Lokal (`docker-compose.yml`), in der CI und auf Azure läuft dieselbe Hauptversion. Was in den Tests
  läuft, läuft so auch in Produktion; Migrationen und SQL verhalten sich überall gleich.
- 16 wird noch bis November 2028 gepflegt, also weit über das Projektende hinaus.
- Neuere Versionen (Azure bietet bis 18) bringen für dieses Projekt nichts, was wir brauchen. Ein
  Wechsel hiesse, alle drei Umgebungen gleichzeitig umzustellen.

**Backups 7 Tage**
- 7 Tage ist das Minimum, das Azure zulässt (möglich sind 7 bis 35).
- Backup-Speicher ist gratis bis zur Grösse des Datenspeichers (32 GiB); längere Aufbewahrung braucht mehr
  Backup-Speicher und kann Kosten auslösen.
- Für ein Semesterprojekt reicht es, einen Fehler der letzten Woche rückgängig machen zu können. Echte
  Daten, die länger aufbewahrt werden müssten, gibt es nicht.
- Ein gelöschtes Konto (#52) steht noch bis zu 7 Tage in den Backups; der Dialog zum Löschen sagt das. Wird ein
  Backup zurückgespielt, sind Konten wieder da, die in der Zwischenzeit gelöscht wurden: in den Logs nach
  `DELETE /api/me` suchen und diese Konten nochmals löschen.
- Ein neuer `SECRET_KEY` vergisst die Punkte gelöschter Konten (#52): Der HMAC der Adresse in `kept_points` hängt
  an ihm. Wer sich danach mit derselben Adresse neu registriert, beginnt ohne Punkte. Den Schlüssel darum nur
  wechseln, wenn er bekannt geworden ist.

**Container App: 0.25 vCPU, 0.5 GiB, 0–1 Replica**
- **Stand 17.12.2026:** Seit 14.12.2026 (Revision 85) läuft die App mit 0.5 vCPU / 1 GiB und `minReplicas 1`; so
  liefen auch die Messungen von NFR-7 und NFR-8. Das bleibt bis zur Bewertung (Entscheid CS 1, 17.12.2026), damit
  die App ohne Kaltstart antwortet. Die Werte und Gründe unten gelten für den normalen Betrieb; zurück geht es mit
  `az containerapp update -g rg-sanktready -n ca-sanktready --cpu 0.25 --memory 0.5Gi --min-replicas 0`.
  NFR-7 und die rund 20 s für 40 Logins (A20) sind nur auf 0.5 vCPU gemessen: nach dem Zurückstellen NFR-7
  nochmals laufen lassen (Debt Ledger D-4).
- **0.25 vCPU / 0.5 GiB** ist die kleinste Kombination im Consumption-Profil. FastAPI mit einem
  uvicorn-Prozess braucht im Leerlauf rund 100 MB, und für 50 Personen (NFR-7) sollte das reichen.
  Ob es reicht, zeigt der Lasttest; sonst geht es mit einem Befehl auf 0.5 vCPU / 1 GiB.
  **Ausnahme argon2:** Jede Passwortprüfung braucht 64 MiB, solange sie läuft. Ohne Grenze reichte
  im Lasttest vom 17.12.2026 auch 1 GiB nicht, 50 Logins auf einmal liessen den Container beenden
  (Protokoll NFR-7, Threat Model A20). Darum laufen höchstens 2 gleichzeitig
  (`security.MAX_PARALLEL_HASHES`), mit der App etwa 300 MiB; das passt auch in 0.5 GiB.
- **`minReplicas 0`:** Läuft keine Anfrage, läuft auch kein Container, und es kostet nichts. Das
  monatliche Gratis-Kontingent (180 000 vCPU-Sekunden) entspricht nur etwa 8 Tagen Dauerbetrieb mit
  0.25 vCPU (0.25 × 86 400 s = 21 600 vCPU-Sekunden pro Tag). Rund um die Uhr wären es geschätzt 10–15 $
  pro Monat. Der Preis dafür ist ein Kaltstart von einigen Sekunden nach einer Pause. Für Demo und
  Lasttest stellen wir darum kurz auf `minReplicas 1` (siehe «Betrieb»).
- **`maxReplicas 1`** (geändert nach der Review von PR #4 durch CS 2, vorher 2): Die Rate-Limits und
  das Mail-Budget zählen im Speicher des Containers (`app/services/rate_limit.py`). Mit zwei Containern
  zählte jeder für sich; die Login-Limits würden sich verdoppeln und das Tagesbudget von 280 Mails
  würde zu 560, über dem Gratis-Limit von Brevo (300). Eine Replica reicht für die Kursgrösse; ob sie
  NFR-7 schafft, zeigt der Lasttest. Braucht es mehr, müssen zuerst die Zähler nach Postgres.
- **Bekannte Grenze:** Bei `minReplicas 0` gehen die Zähler verloren, wenn der Container nach einer
  ruhigen Phase stoppt. Wer langsam und mit Pausen rät, beginnt dann wieder bei null. argon2 macht jeden
  Versuch langsam; für das Projekt vertretbar.

**Warum `app-db-user` die Firewall kurz öffnet**
- Die Datenbank lässt nur Verbindungen von Azure-Diensten durch (Regel `0.0.0.0`); der eigene Rechner
  gehört nicht dazu.
- Rollen anlegen und Tabellen übergeben geht nur mit SQL, das jemand mit Admin-Rechten ausführt. Das
  Skript tut das vom eigenen Rechner aus mit Python und psycopg; dafür muss der Rechner den Server
  erreichen.
- Darum gibt es eine Regel nur für die eigene IP, und nur für die Dauer des Schritts. Sie wird danach
  gelöscht, auch wenn der Schritt fehlschlägt.
- **Alternative ohne Firewall:** dasselbe SQL als einmaliger Container Apps Job *innerhalb* von Azure
  ausführen. Der Job bräuchte dafür aber die Admin-Verbindung als Secret, und es gäbe einen Teil mehr,
  der kaputtgehen kann. Für einen Schritt, der selten läuft, ist die kurze Öffnung einfacher und genauso sicher.

## Konfiguration der Container App

| Variable | Quelle | Wert / Zweck |
|---|---|---|
| `DATABASE_URL` | Secret `database-url` | Postgres als User `sanktready_app` (nur Rechte auf `sanktready`), `sslmode=require` |
| – | Secret `db-admin-url` | Admin-Verbindung; **keine** Umgebungsvariable, die App sieht sie nicht. Nur für `infra/azure-setup.sh app-db-user` und den Notfall |
| `SECRET_KEY` | Secret `secret-key` | zufällig erzeugt; ohne ihn startet die App nicht |
| `TICK_SECRET` | Secret `tick-secret` | gleicher Wert im Tick-Job |
| `BREVO_API_KEY` | Secret `brevo-api-key` | von CS 1 mit `infra/set-secrets.sh` gesetzt |
| `MAIL_BACKEND` | Klartext | `brevo` |
| `SMTP_USER`, `SMTP_PASSWORD` | Secrets (noch nicht gesetzt) | Brevo-SMTP-Relay für Kalender-Einladungen, die Outlook selbst einträgt; dann `MAIL_BACKEND=smtp`, `SMTP_HOST=smtp-relay.brevo.com`, `SMTP_PORT=587`, `SMTP_STARTTLS=true` (`docs/calendar.md`) |
| `MAIL_REPLY_TO` | Klartext | **in Produktion bewusst leer** (Entscheid CS 1, 5.12.2026, Review CS 2 zu #48): Antworten auf Mails der App gehen an `noreply@`, das kein Postfach ist. Niemand liest sie, und es kommt kein Bounce (Threat Model, Abschnitt 6). Sollen sie jemanden erreichen: ein Postfach, das jemand liest, nicht auf `sanktready.ch` (dort bekommt jede andere Adresse 550); `az containerapp update -g rg-sanktready -n ca-sanktready --set-env-vars "MAIL_REPLY_TO=…"` |
| `ENVIRONMENT` | Klartext | `production` (API-Doku aus, NFR-1) |
| `APP_BASE_URL` | Klartext | `https://sanktready.ch`; Links in Mails, Origin-Check, Ziel der `www`-Weiterleitung |
| `MAIL_FROM` | Klartext | `noreply@sanktready.ch`; die Domain muss in Brevo bestätigt sein |
| `TRUSTED_PROXY_HOPS` | Klartext | `1` (Azure-Ingress), für die echte Client-IP in den Rate-Limits |
| `AWS_BEARER_TOKEN_BEDROCK` | Secret `aws-bearer-token-bedrock` | Bedrock-API-Schlüssel von CS 2 (gilt bis 9.2.2127, läuft also praktisch nicht ab; nach der Bewertung von Hand löschen, Schritt 5); ohne ihn sagt der CV-Upload «unavailable» |
| `BEDROCK_REGION` | Klartext | `eu-north-1`; die App startet nur mit einer `eu-`-Region (NFR-5) |
| `CV_MODEL` | Klartext | `eu.anthropic.claude-sonnet-4-6`; die App startet nur mit einem `eu.`-Profil (NFR-5) |
| `ZOOM_SDK_KEY` | Secret `zoom-sdk-key` | Video SDK von CS 1, mit `infra/set-secrets.sh zoom`; ohne ihn bietet das Setup den Videocall nicht an |
| `ZOOM_SDK_SECRET` | Secret `zoom-sdk-secret` | gehört zum Key; nur beide zusammen, sonst startet die App nicht |
| Registry `ghcr.io` | Secret | GitHub-Token (classic, `read:packages`) von CS 1 |

Die Secrets stehen nur in Azure und werden nirgends ausgegeben. Einsehen kann sie, wer Rechte auf der
Ressourcengruppe hat: `az containerapp secret show -g rg-sanktready -n ca-sanktready --secret-name …`.

## Deployment

**Automatisch:**
- Nach jedem Merge auf `main`, sobald die CI grün ist, läuft `.github/workflows/deploy.yml`.
- Er baut das Image, pusht es nach GHCR, setzt es auf der Container App und prüft danach `/api/health/db`.
- Von Hand auslösen: GitHub → Actions → Deploy → «Run workflow».
- Nach einem Deploy prüfen, welche Revision den Traffic hat. Der Smoke-Test allein reicht nicht: Scheitert
  die neue Revision, beantwortet die alte `/api/health/db`.
  ```bash
  az containerapp revision list -g rg-sanktready -n ca-sanktready -o table \
    --query "[].{rev:name, traffic:properties.trafficWeight, health:properties.healthState, image:properties.template.containers[0].image}"
  ```
- Erster automatischer Deploy: 24.11.2026, Revision `ca-sanktready--0000009` mit `ghcr.io/luggias/aip-sankt-ready:d87304d`.

**Migrationen:**
- Jeder Container führt beim Start `alembic upgrade head` aus (`docker/start.sh`).
- Starten zwei Replicas gleichzeitig, wartet die zweite an einem Postgres-Advisory-Lock (`migrations/env.py`).
- Migrationen müssen darum rückwärtskompatibel sein: Die alte Revision läuft noch, während die neue startet.

**Manuell vom Mac** (nur im Notfall; braucht `docker login ghcr.io`):
```bash
docker buildx build --platform linux/amd64 -t ghcr.io/thierrysuhner/sankt-ready:$(git rev-parse --short HEAD) --push .
az containerapp update -g rg-sanktready -n ca-sanktready --image ghcr.io/thierrysuhner/sankt-ready:$(git rev-parse --short HEAD)
```

## Betrieb

**Logs:**
```bash
az containerapp logs show -g rg-sanktready -n ca-sanktready --follow --tail 50
az containerapp job execution list -g rg-sanktready -n job-sanktready-tick -o table
```

**Zähl-Link des QR-Codes (`/s/screen`, `app/api/links.py`, 10.12.2026):** Der QR-Code auf den Infoscreens der HSG
zeigt auf `https://sanktready.ch/s/screen`. Die App zählt pro Tag (Datum in St. Gallen) einen Aufruf in
`link_visits` und leitet mit 302 auf `/` weiter. Für die Zählung gespeichert ist nur die Zahl, ohne Cookie,
Adresse oder Uhrzeit (Datenschutzerklärung, «Technical data»); die Anfrage selbst steht wie jede im Server-Log. Es sind Aufrufe, nicht Personen: Wer zweimal scannt, zählt zweimal.
`HEAD` und unbekannte Namen zählen nicht; ein neuer Zähl-Link ist ein neuer Eintrag in `SOURCES`. Lesen, nur
lesend:
```bash
az containerapp exec -g rg-sanktready -n ca-sanktready --command "python -c \"from sqlalchemy import text; from app.db import engine; [print(*r) for r in engine.connect().execute(text('select source, day, n from link_visits order by day'))]\""
```
`az containerapp exec` braucht ein Terminal. Ohne eines (aus einem Skript oder einem Agenten) bricht es mit
`termios.error` ab; dann `script -q /dev/null az containerapp exec … < /dev/null` davorsetzen. Geprüft nach dem
Deploy (CS 1, 11.12.2026): nach einem Scan stand `screen 2026-12-11 1`.

**Zurück auf die vorherige Version (Rollback):**
```bash
az containerapp revision list -g rg-sanktready -n ca-sanktready -o table
az containerapp update -g rg-sanktready -n ca-sanktready --image <vorheriges Image>
```
Hat die neue Version eine Migration mitgebracht, vorher prüfen, ob die alte Version mit dem neuen Schema läuft.

**Demo und Lasttest (NFR-7):** vorher ohne Kaltstart, danach wieder zurück (Ablauf des Lasttests im Abschnitt «Lasttest und Mail-Zeiten»).
**Bis zur Bewertung nicht zurückstellen:** Bis dahin bleibt `minReplicas 1` (Stand 17.12.2026, Entscheid CS 1).
```bash
az containerapp update -g rg-sanktready -n ca-sanktready --min-replicas 1
az containerapp update -g rg-sanktready -n ca-sanktready --min-replicas 0
```

**Datenbank:**
- Azure macht täglich Backups und hält sie 7 Tage; wiederherstellen kann man auf jeden Zeitpunkt
  dieser 7 Tage. Die Wiederherstellung legt einen *neuen* Server an; danach `DATABASE_URL` umstellen
  und den alten Server löschen (Kostenregel: nur ein Server).
- Für den Zugriff vom eigenen Rechner kurz die eigene IP in der Firewall freigeben und danach wieder entfernen:
  ```bash
  az postgres flexible-server firewall-rule create -g rg-sanktready -s psql-sanktready -n me --start-ip-address <IP> --end-ip-address <IP>
  az postgres flexible-server firewall-rule delete -g rg-sanktready -s psql-sanktready -n me --yes
  ```

**Datenbank-Passwörter wechseln:**
```bash
infra/azure-setup.sh app-db-user          # neues Passwort für sanktready_app, direkt ins Secret
infra/azure-setup.sh rotate-db-password   # neues Admin-Passwort, nach db-admin-url
```
`app-db-user` öffnet die Firewall kurz für die eigene IP und schliesst sie danach wieder.

**Secrets wechseln:**
- Neuer Wert: `az containerapp secret set …`, danach `az containerapp revision restart …`.
- Bei `tick-secret` auch den Job anpassen: `az containerapp job secret set …`.

## Lasttest und Mail-Zeiten (NFR-7, NFR-8)

Beide laufen gegen die echte App auf `sanktready.ch`, vom eigenen Rechner aus. Ergebnisse ins Protokoll
`docs/reviews/nfr7-nfr8-systemtest.md`.

**Vorbereitung (einmal):**
1. **Testkonten:** sechs Konten über das normale Onboarding, mit Plus-Adressen des eigenen HSG-Postfachs
   (`vorname.nachname+lt1@student.unisg.ch` bis `+lt6`; die Bestätigungsmails landen im eigenen
   Postfach, erst der Klick auf den Link legt das Konto an). Alle mit demselben Passwort, nur für diesen
   Test. Profil so, dass die Suchen im Skript etwas finden (Consulting, Deutsch und Englisch); `+lt1` bis
   `+lt3` veröffentlichen je zwei, drei Slots. Sechs, weil die Suche 300 pro Konto und Stunde erlaubt
   (`searches_by_student`) und 50 Personen in 5 Minuten rund 1400-mal suchen; mit drei Konten scheitert
   der Lasttest an 429 statt an der Zeit. Nach dem Test die Konten löschen.
2. Locust braucht nichts im Projekt: `uvx --from locust==2.47.0 locust` lädt es beim ersten Aufruf.

**NFR-7, Lasttest** (50 Personen gleichzeitig, p95 unter 2 Sekunden):
1. Kaltstart vermeiden: `az containerapp update -g rg-sanktready -n ca-sanktready --min-replicas 1`, dann
   prüfen, dass die neue Revision läuft (Befehl unter «Deployment»).
2. Im Repo, in zsh:
   ```bash
   export LOAD_ACCOUNTS="vorname.nachname+lt1@student.unisg.ch,vorname.nachname+lt2@student.unisg.ch,vorname.nachname+lt3@student.unisg.ch"
   read -s "LOAD_PASSWORD?Password of the test accounts: "; export LOAD_PASSWORD
   export LOAD_WRITES=1
   uvx --from locust==2.47.0 locust -f tests/manual/nfr7_load.py --host https://sanktready.ch --headless -u 50 -r 5 -t 5m --csv nfr7 --html nfr7.html
   ```
   50 simulierte Studierende, 5 neue pro Sekunde, 5 Minuten. Jede loggt sich einmal ein und klickt dann alle
   1 bis 5 Sekunden: Übersicht, Suche, eigene Slots, eigenes Profil, Startseite; mit `LOAD_WRITES=1` dazu
   Slot veröffentlichen und gleich wieder löschen. Keine Mails, kein CV-Upload, keine Buchungen (die prüft
   NFR-3). Am Ende steht «NFR-7: … passed» oder «FAILED», der Exit-Code ist 1 bei p95 ≥ 2 s oder mehr als
   1 % Fehlern.
3. Während des Laufs: Portal → Container App → Metrics, CPU und Arbeitsspeicher notieren.
4. Danach `--min-replicas 0`, aber nicht vor der Bewertung (Stand 17.12.2026: bis dahin `minReplicas 1`), und
   `nfr7.html` sowie `nfr7_stats.csv` zum Protokoll legen.
5. Reicht 0.25 vCPU nicht: einmal mit 0.5 vCPU / 1 GiB wiederholen
   (`az containerapp update … --cpu 0.5 --memory 1Gi`), beide Ergebnisse ins Protokoll, danach zurück (auch das
   erst nach der Bewertung).

**NFR-8, Mail-Zeiten** (Mails innerhalb von 2 Minuten): erst, wenn #14 deployt ist. Vorher gibt es die Mail
nach einer Buchung (FR-8) noch nicht. Am besten auch erst nach der Umstellung auf das SMTP-Relay von Brevo
(`docs/calendar.md`, Offen, Punkt 1), damit die Messung den Weg misst, den die Mails dann nehmen.
```bash
export NFR8_ACCOUNTS="vorname.nachname+lt1@student.unisg.ch,vorname.nachname+lt2@student.unisg.ch"
PYTHONPATH=. uv run python tests/manual/nfr8_mail_latency.py https://sanktready.ch reset --rounds 3
PYTHONPATH=. uv run python tests/manual/nfr8_mail_latency.py https://sanktready.ch booking --rounds 3
```
- Misst pro Mail die Zeit vom Request bis Brevo sie angenommen hat und bis der Mailserver der HSG sie
  angenommen hat (Ereignisse `requests` und `delivered` im Log von Brevo; der API-Key kommt aus der `.env`).
- `booking`: Konto 2 bucht einen Slot von Konto 1 in 30 Tagen und storniert ihn gleich wieder, ohne Punkt;
  gemessen werden die zwei Buchungsmails und die Storno-Mail. Danach wird der Slot gelöscht.
- Grenzen: höchstens 3 Reset-Mails pro Adresse und Stunde; ein Lauf `booking` mit 3 Runden sind 9 Mails.
- Mails aus dem Tick-Job (Erinnerung und Storno nach FR-12, FR-29) kommen bewusst bis zu 10 Minuten später
  (ein Tick alle 10 Minuten) und gehören nicht zu dieser Messung.

## Bedrock für den CV-Upload (CS 2)

Konto: AWS-Konto von CS 2, Paid plan, 100 $ Startguthaben (Session 2: Budget 100 $). Einrichtung am
25.11.2026, in dieser Reihenfolge, weil jeder Schritt sonst mit derselben Meldung «not available for
this account» scheitert:

1. **Paid plan.** Im Free plan sind Modelle aus dem AWS Marketplace gesperrt, Claude gehört dazu.
2. **Anwendungsfall an Anthropic** (einmal pro Konto): Bedrock → Modellkatalog → Claude → «Submit use case details».
3. **Vereinbarung pro Modell** (Marketplace-Abo, Abrechnung pro Token, keine Grundgebühr):
   ```bash
   TOKEN=$(aws bedrock list-foundation-model-agreement-offers --region eu-north-1 --model-id anthropic.claude-sonnet-4-6 --query 'offers[0].offerToken' --output text)
   aws bedrock create-foundation-model-agreement --region eu-north-1 --model-id anthropic.claude-sonnet-4-6 --offer-token "$TOKEN"
   ```
4. **Kontingente.** Neue Konten bekommen 0 Anfragen und 0 Tokens pro Minute. Erhöhung über Service Quotas
   (z. B. `L-94A31E46`) bzw. einen Support-Fall. AWS gab am 25.11.2026 Bedrock in Stockholm frei, aber nur
   mit «reduced quotas»: Die neuesten Modelle (Sonnet 5.5, Sonnet 5, Haiku 5.5) sind auf dieser Stufe
   gesperrt; Sonnet 4.6 und Haiku 4.5 laufen. Die Freigabe von Sonnet 5.5 ist im Support-Fall angefragt;
   kommt sie, genügt `CV_MODEL=eu.anthropic.claude-sonnet-5-5`.
5. **API-Schlüssel:** Bedrock → API-Schlüssel → langfristig, Ablauf 9.2.2127; nach der Bewertung im IAM löschen, CS 2. Lokal in `.env`,
   auf Azure als Secret mit `infra/set-secrets.sh bedrock` (CS 1; nur dieser Schritt).
6. **Zählen erlauben.** Die Policy des Schlüssels (`AmazonBedrockLimitedAccess`) enthält `bedrock:CountTokens`
   nicht; ohne diese Erlaubnis sagt jeder Upload «unavailable». Dem Benutzer des Schlüssels
   (`BedrockAPIKey-…`) eine eigene Policy geben (alle EU-Regionen, damit ein Wechsel von `BEDROCK_REGION`
   das Zählen nicht stilllegt):
   ```bash
   aws iam put-user-policy --user-name BedrockAPIKey-XXXX --policy-name AllowCountTokens --policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":"bedrock:CountTokens","Resource":"arn:aws:bedrock:eu-*::foundation-model/anthropic.*"}]}'
   ```

Erster echter Aufruf (25.11.2026, erfundenes CV, eine Seite): 3097 Tokens hinein, 89 heraus, 7.7 s, alle
Felder richtig erkannt; Kosten etwa 1.2 Rappen.

Diagnose, welcher Schritt fehlt:
```bash
aws bedrock get-foundation-model-availability --region eu-north-1 --model-id anthropic.claude-sonnet-4-6
aws service-quotas list-service-quotas --service-code bedrock --region eu-north-1 --query "Quotas[?contains(QuotaName,'Sonnet 4.6')].[QuotaName,Value]" --output table
```
`agreementAvailability`, `authorizationStatus` und `entitlementAvailability` müssen auf `AVAILABLE`
bzw. `AUTHORIZED` stehen, die Kontingente über 0.

**Kosten.** Preise aus dem Marketplace-Angebot (25.11.2026), Sonnet 4.6 im EU-Profil: 3.30 $ pro Million
Tokens Eingabe, 16.50 $ Ausgabe (10 % mehr als «Global»). Ein typisches CV (etwa 4000 Tokens hinein, 500
heraus) kostet rund 2 Rappen. Schlimmster Fall mit den Grenzen im Code (`cv_total` 200 pro Tag,
`MAX_CV_TOKENS` 25 000, `MAX_ANSWER_TOKENS` 1500): 200 × (25 000 × 3.30 + 1500 × 16.50) / 10⁶ = **21.45 $ pro
Tag**, etwas mehr, weil das Zählen das JSON-Schema der Antwort nicht mitzählt.

**Diese 21.45 $ gelten nur, solange der Container läuft** (Review PR #19 durch CS 1): Die Zähler liegen im
Speicher, und mit `minReplicas 0` stoppt der Container nach einer ruhigen Phase. Danach beginnen alle bei
null, auch `cv_total`. Wer 200 CVs hochlädt, eine Pause macht und weitermacht, bekommt die nächsten 200.
Die echte obere Grenze ist das Kontingent von Bedrock (abfragen mit dem Befehl unter «Diagnose»; Stand
29.11.2026 für Sonnet 4.6 im EU-Profil: 10 Anfragen und 6 Mio. Tokens pro Minute). Über die App sind das
bis zu 14 400 Aufrufe à 25 000 Tokens, also rund **1 544 $ pro Tag**; mit einem gestohlenen Schlüssel bis
zu rund 28 500 $ pro Tag allein für Eingaben. Das Guthaben bremst nichts: Ist es aufgebraucht, läuft die
Rechnung im Paid plan weiter.

**Was wirklich stoppt: das Spend Limit des AWS-Kontos** (Abrechnungs- und Kostenmanagement → Budgets,
«Sankt-Ready monthly spend limit», eingerichtet von CS 2, Stand 29.11.2026): **20 $ pro Monat**. Es gilt für
das ganze Konto, also auch für Bedrock und für einen gestohlenen Schlüssel. Laut AWS-Konsole:
- Benachrichtigung an CS 2 bei 50, 75 und 90 % oder wenn die Prognose das Limit innerhalb von 10 Tagen
  überschreitet;
- Prognose «Limit in 7 Tagen erreicht»: neue Ressourcen gesperrt; «in 5 Tagen»: Ressourcen pausiert;
- Limit erreicht: Das Projekt pausiert, bis CS 2 es wieder aktiviert. Der CV-Upload funktioniert dann
  nicht mehr; das Onboarding geht ohne CV weiter (FR-22).

Die Kosten in der Konsole hinken nach («Updated 20m ago», manchmal Stunden). Bei Missbrauch mit 10
Anfragen pro Minute wächst die Rechnung um bis zu rund 1 $ pro Minute; bis das Projekt pausiert, kann sie
also über 20 $ steigen, aber nicht mehr unbegrenzt. 20 $ reichen für rund 1 000 CVs im Monat, genug für
Präsentation und Lasttest. Klassische Budgets setzen laut AWS keine harte Grenze, sie melden nur.
Soll schon die App die Kosten halten: `cv_total` in Postgres zählen (eigener PR).

**Notfall** (ungewöhnliche Kosten oder Verdacht auf einen gestohlenen Schlüssel): den Schlüssel im IAM
deaktivieren. Der Bedrock-API-Schlüssel ist eine dienstspezifische Anmeldeinformation des Benutzers
`BedrockAPIKey-…`:
```bash
aws iam list-service-specific-credentials --user-name BedrockAPIKey-XXXX --service-name bedrock.amazonaws.com
aws iam update-service-specific-credential --user-name BedrockAPIKey-XXXX --service-specific-credential-id ID --status Inactive
```
Der CV-Upload funktioniert danach nicht mehr; das Onboarding geht ohne CV weiter (FR-22). Nach der
Präsentation den Schlüssel löschen.

## Videocall (ADR-0006)

Konto: Zoom Video SDK, Pay as you go, angelegt und verwaltet von CS 1, ohne Kreditkarte. Laut Preisliste
10 000 Minuten pro Monat gratis; ohne Kreditkarte kann Zoom nichts belasten.

**Datenstandort (NFR-5), Pflicht:** Im Zoom-Konto unter den Einstellungen der Datenregionen nur
**Deutschland** und **Niederlande** aktivieren. Das Token verlangt zwar `geo_regions=DE,NL`, wirkt aber nur
für Regionen, die im Konto aktiviert sind. Ohne diese Einstellung lief der Test über Ashburn (USA), mit ihr
über Frankfurt (ADR-0006, Test vom 25.11.2026).

**Einrichten:** Key und Secret aus dem Zoom-Konto in die eigene `.env` schreiben (`ZOOM_SDK_KEY`,
`ZOOM_SDK_SECRET`), dann `infra/set-secrets.sh zoom`. Danach bietet das Setup «Video call in Sankt Ready» an.
Gesetzt von CS 1 am 28.11.2026; wirksam ab dem Deploy dieses Branches.

**Auftragsverarbeitung (gelesen am 9.12.2026):** Zooms «Global Data Processing Addendum», Version November 2024
(`explore.zoom.us/docs/doc/Zoom_GLOBAL_DPA.pdf`, dieselbe Adresse wie im DPF-Eintrag von Zoom). Vertragspartner ist
Zoom Communications, Inc. in San Jose (USA).
- Wir sind Verantwortliche, Zoom ist Auftragsverarbeiter (2.1). Selbst verantwortlich ist Zoom nur für eine
  abschliessende Liste eigener Zwecke: Konto und Abrechnung, rechtliche Pflichten, Schutz vor Missbrauch, und
  pseudonymisiert oder aggregiert für Betrieb, Planung und Verbesserung (2.4); nicht für Werbung (2.5).
- Zoom darf die Daten in die USA übermitteln und dort verarbeiten (7.2). Grundlage sind die
  Standardvertragsklauseln der EU, für die Schweiz angepasst, mit dem EDÖB als Aufsicht (7.3 d, Exhibit A).
- **Data Privacy Framework:** Auf der offiziellen Liste (`dataprivacyframework.gov/list`, nachgesehen am
  9.12.2026) ist Zoom Communications, Inc. unter dem EU-U.S. DPF, der UK Extension und dem **Swiss-U.S. DPF**
  aktiv, für HR- und andere Daten; die nächste Zertifizierung ist am 19.12.2026 fällig, danach nochmals
  nachsehen. Seit dem 15.9.2024 gelten zertifizierte Firmen in den USA für die Schweiz als angemessen.
- Die Telemetrie des SDK (Gerät, Browser, IP-Adresse, Ereignisse) zählt im DPA zu den Diagnosedaten (1.6 e,
  Exhibit A). Eine feste Frist nennt Zoom nicht, nur «so lange wie für die Zwecke nötig».
- Unterauftragnehmer stehen auf `explore.zoom.us/docs/en-us/subprocessors.html`. Über neue informiert Zoom 30
  Arbeitstage vorher, aber nur, wer dort eine Adresse einträgt (5.3).
- **Gilt für unser Konto, ohne Unterschrift:** Das PDF ist die Vorlage, mit leerem Feld für eine Unterschrift. Zooms
  Seite zur DSGVO (`zoom.com/de/trust/gdpr/`, Stand 8.8.2024) sagt aber, Zoom gebe die Garantie **allen Kunden**,
  indem es das DPA in die Nutzungsbedingungen aufnimmt, und nennt dabei ausdrücklich Entwickler, die Zooms
  Dienste nutzen. Die Terms selbst nennen Business-, Enterprise- und Education-Konten (31.3, Stand 7.12.2026)
  und schliessen Entwickler nicht aus. Eine Übermittlungs-Folgenabschätzung bietet Zoom für das SDK nicht an; mit
  dem Swiss-U.S. DPF braucht es für die USA keine.
- **Minuten:** Zoom zählt pro Person. Abgerechnet werden «Session minutes», die Summe der Verbindungsminuten aller
  Teilnehmenden, angefangene Minuten aufgerundet (`developers.zoom.us/docs/build/dashboard/`). Ein Call von 60
  Minuten zu zweit kostet also 120 der 10 000 Gratisminuten. Nachsehen im Web-Portal des Build-Kontos unter
  **Dashboard** (Nutzung, Session Minutes, Teilnehmende); die Daten kommen einmal am Tag um 12:00 GMT.
- **Privacy Statement von Zoom** (`zoom.com/en/trust/privacy/privacy-statement/`, Stand 7.12.2026): Es gilt
  auch für das Video SDK, denn das steht nicht unter den Produkten mit eigener Policy. Es bestätigt das DPF
  (EU-U.S., UK, Swiss-U.S.) und für andere Länder Standardvertragsklauseln. Das DPA und das SDK nennt es nicht.
  Es beschreibt, was Zoom als eigener Verantwortlicher tut, und ist kein Vertrag über eine Verarbeitung in
  unserem Auftrag.

**Wie es läuft:**
- Ab 15 Minuten vor Beginn (#76) bis 30 Minuten nach dem geplanten Ende holt die Seite `/call.html?session=<id>`
  ein Token bei `POST /api/bookings/<id>/call-token` (`app/api/call.py`). Nur die zwei Teilnehmenden einer
  aktiven Buchung, nicht gesperrt (FR-28), Besitzerin des Slots als Host.
- Das Token gilt 30 Minuten (das Minimum bei Zoom) und lässt sich nicht zurückziehen. Ein laufender Call hält
  über den Ablauf hinaus: geprüft am 11.12.2026 auf `sanktready.ch`, 36 Minuten mit zwei Personen, das Token seit
  6 Minuten abgelaufen (ADR-0006). Wer nach dem Ablauf die Seite neu lädt, holt ein neues Token, solange das
  Fenster des Calls offen ist.
- Die Call-Seite ist eine eigene HTML-Seite: Das UI Toolkit von Zoom bringt sein eigenes React 18 und
  globale Styles mit. Seine Programmdateien lädt es vom CDN von Zoom (`source.zoom.us`).

**Abschalten:** die beiden Secrets entfernen oder leeren. Das Setup bietet den Call dann nicht mehr an;
bestehende Setups mit Call bekommen beim Beitritt «not available» und einigen sich auf einen Link.

## Eigene Domain

`sanktready.ch`, registriert am 28.11.2026 bei Swizzonic, am selben Tag zu **Metanet** umgezogen
(Registrar und DNS). Nameserver `ch.pro.io`, `nl.pro.io`, `p.dnh.net`. Die Zertifikate erneuert Azure
selbst. Bis 28.11.2026 lief die App unter `sanktready.tsuhner.com`; diese Adresse ist in Azure entfernt.

1. DNS-Einträge bei Metanet:

   | Typ | Name | Wert | Zweck |
   |---|---|---|---|
   | A | `@` | statische IP des Environments (`74.153.32.133`) | App |
   | TXT | `asuid` | Verifizierungs-ID des Environments | Azure prüft die Domain |
   | CNAME | `www` | `ca-sanktready.<…>.polandcentral.azurecontainerapps.io` | `www`, leitet weiter |
   | TXT | `asuid.www` | dieselbe Verifizierungs-ID | Azure prüft `www` |
   | TXT | `@` | `brevo-code:…` | Brevo prüft die Domain |
   | TXT | `@` | `v=spf1 -all` | SPF: Die Domain selbst verschickt nichts (gesetzt am 9.12.2026, unten) |
   | CNAME | `brevo1._domainkey`, `brevo2._domainkey` | Ziele aus Brevo | DKIM |
   | TXT | `_dmarc` | `v=DMARC1; p=quarantine; rua=mailto:rua@dmarc.brevo.com` | DMARC (bis 9.12.2026 `p=none`) |
   | MX | `@` | `mx1.forwardemail.net` und `mx2.forwardemail.net`, beide Priorität 0 | nimmt Antworten an `noreply@` an (#46) |
   | TXT | `@` | `forward-email=noreply:https://sanktready.ch/api/calendar/replies?attachments=false` | Forward Email: `noreply@` annehmen und an die App geben (#66, gesetzt am 7.12.2026 nach dem Deploy, unten) |
   | TXT | `@` | `forward-email=` und der verschlüsselte Wert von `hello:<Adresse CS 1>,hello:<Adresse CS 2>` | Forward Email: `hello@` an CS 1 und CS 2 weiterleiten (Kontakt, unten; gesetzt am 9.12.2026) |

   - Auf `@` ein **A-Eintrag**: Ein CNAME geht auf der Domain selbst nicht, und dort liegt auch der Brevo-TXT.
   - **Nur ein** DMARC-Eintrag: Anbieter legen oft selbst einen an; bei zweien werten Empfänger keinen aus.
   - Keine CAA-Einträge, oder `digicert.com` erlauben: Von dort kommen die Gratis-Zertifikate.
   - Kein AAAA auf `@` oder `www`: Die App hat kein IPv6, solche Clients landeten sonst beim Anbieter.
   - **SPF `-all` und DMARC `p=quarantine`** (gesetzt von CS 1 am 9.12.2026; offen seit der Review CS 2 zu #48):
     Vorher konnte jeder Mail mit `From: noreply@sanktready.ch` schicken, und Empfänger lehnten sie nicht ab.
     Geprüft an einer Mail der App vom 8.12.2026: Der `Return-Path` ist eine Adresse von Brevo
     (`bounces-…@gx.d.sender-sib.com`). Empfänger prüfen SPF darum bei Brevo (`spf=pass`), und DMARC besteht über
     DKIM mit `d=sanktready.ch` (`dkim=pass`, `dmarc=pass`). Für unsere Mails ändert `-all` also nichts. Live
     nachgesehen am selben Tag beim Nameserver der Domain, bei 1.1.1.1 und 8.8.8.8. Wer später **als** `hello@`
     oder eine andere Adresse der Domain senden will, muss den Dienst in den SPF-Eintrag aufnehmen. Zurück: den
     SPF-TXT löschen und `_dmarc` wieder auf `p=none`.
   - **MX auf Forward Email** (#46, seit 2.12.2026): Ohne MX lieferte Outlook die Zusage auf eine Einladung
     (trotz `RSVP=FALSE`, bemerkt am 1.12.2026) an den A-Eintrag (die App, kein Port 25) und meldete nach
     einem Tag «unzustellbar». Jetzt nimmt Forward Email beim `RCPT TO` jede Adresse an (250) und entscheidet erst nach dem Inhalt (`DATA`): Mail an
     `noreply@` verwirft es mit dem TXT von #48 (`!`: Antwort 250, nichts wird zugestellt; seit #66 Webhook,
     unten), andere Adressen lehnt es in derselben
     Verbindung mit `550 5.1.1 … does not exist` ab. Den Bounce schreibt also der Server des Absenders, nicht
     Forward Email, und gefälschte Absender bekommen von Forward Email nichts (kein Backscatter; im Quellcode
     von Forward Email, `helpers/on-data.js` und `helpers/get-forwarding-addresses.js`, Stand 3.12.2026).
     Auch `postmaster@` und `abuse@` bekommen 550, obwohl RFC 5321 (4.5.1) `postmaster@` verlangt, sobald die
     Domain Mail annimmt: bewusst akzeptiert, denn eine Weiterleitung stünde öffentlich im TXT-Eintrag, und
     ein Postfach gehörte unter NFR-5.
     Gratis-Plan, nur über DNS, ohne Konto; die Regel steht öffentlich im TXT-Eintrag. Laut FAQ nimmt Forward
     Email nur Mails an, die SPF oder DKIM bestehen, wie die von Outlook. DKIM, DMARC und der Brevo-TXT bleiben,
     der Versand über Brevo ändert sich nicht. Zurück: die beiden MX und den TXT löschen.
     Getestet am 2.12.2026: Eine Mail an `noreply@` kam nicht zurück; eine an `test-46@` kam nach wenigen Minuten
     mit `550 5.1.1 … does not exist` zurück, also erreicht die Mail Forward Email und nicht mehr die App. Am
     3.12.2026 nachgeprüft (Review CS 2): Beim `RCPT TO` antwortet Forward Email für jede Adresse mit 250.
     Verworfen: Brevo Inbound (braucht eine andere Domain als der Absender), Metanet (Weiterleitung nur mit
     Business Mail, kostet), ein eigener Empfang in Azure (das Environment hat kein VNet, also kein Port 25),
     Null-MX (sofort ein Fehler statt nach einem Tag).
   - **Webhook statt verwerfen** (#66): Vorher stand im TXT `forward-email=/^noreply$/:!` (annehmen und verwerfen,
     #48). Der neue Wert gibt die Mail an `noreply@` als JSON an die App (`raw`: die ganze Mail; mit
     `?attachments=false` ohne die Anhänge als Zahlenlisten, die App liest das `.ics` aus `raw`). Laut FAQ von
     Forward Email geht das im Gratis-Plan über den TXT-Eintrag; der Schlüssel für die Signatur des Webhooks
     nur im bezahlten Plan, darum prüft die App die DKIM-Signatur der Mail selbst. Antwortet die App nicht mit
     200, stellt Forward Email die Mail zurück (421) und versucht es tagelang; die App antwortet darum immer
     200. **Reihenfolge:** erst deployen, dann den TXT ändern. Der TXT hat eine TTL von 24 Minuten, so lange
     kann Forward Email noch den alten Wert verwenden: Am 7.12.2026 ging eine Ablehnung 15 Minuten nach der
     Änderung noch verloren, eine nach 28 Minuten kam an. **Prüfen:** in Outlook (HSG) eine Einladung
     ablehnen; nach wenigen Minuten kommt die Mail «… still takes place», und im Log steht
     `Calendar reply: declined` (`az containerapp logs show`, Abschnitt «Betrieb»). Steht dort
     `Calendar reply: not signed`, deckt die Signatur der HSG nicht `From`, `Content-Type` und `MIME-Version`
     ab, die die App verlangt (am 7.12.2026 tat sie es: `d=student.unisg.ch`, `s=selector1`,
     `h=From:Date:Subject:Message-ID:Content-Type:MIME-Version:X-MS-Exchange-SenderADCheck`). Nachsehen: aus
     dem HSG-Postfach eine Mail an eine Adresse ausserhalb der HSG schicken (intern signiert Exchange nicht),
     dort den Quelltext öffnen (Gmail: «Original anzeigen») und `h=` in der `DKIM-Signature` mit
     `d=student.unisg.ch` lesen. Fehlt einer der drei Header, nicht `replies.SIGNED` lockern (das öffnet die
     Lücke aus der Review von #67 wieder): Ablehnungen bleiben dann ohne Wirkung wie vor #66, bis eine andere
     Prüfung entschieden ist. Die Warnungen `over the limit of its IP` und
     `over the limit of all calls` heissen: mehr als 100 Aufrufe in einer Stunde von einer IP (auch die von
     Forward Email, wenn jemand viele Mails an `noreply@` schickt) oder 300 von allen; `too large`,
     `headers too …`, `too many MIME parts` und `blanks too long`: eine Mail über 256 KB, mit zu langen
     oder zu vielen Headern, mit mehr als 100 MIME-Teilen oder mit mehr als 200 Leerzeichen am Stück. Ablehnungen gehen so
     verloren (Threat Model). **Zurück:** den alten TXT-Wert setzen; die App braucht dafür nichts.
   - **Kontaktadresse `hello@`** (9.12.2026, Entscheid CS 1): Impressum und Datenschutzerklärung (`/imprint`,
     `/privacy`, `frontend/src/pages/legal.tsx`) brauchen eine Adresse, an die jemand schreiben kann, etwa für
     Auskunft oder Löschung nach DSG. Forward Email leitet `hello@` an CS 1 und CS 2 weiter, über einen **eigenen,
     verschlüsselten TXT-Eintrag**; der von `noreply@` bleibt, wie er ist. Laut Quellcode von Forward Email
     (`helpers/get-forwarding-addresses.js`, `parseTxtRecords`, Stand 9.12.2026) liest es alle TXT-Einträge, die mit
     `forward-email=` beginnen, und hängt sie mit Komma zusammen; ein verschlüsselter Wert (Base64) wird zuerst
     entschlüsselt und dann gleich gelesen wie ein offener. Zweimal derselbe Name (`hello:a,hello:b`) geht an
     beide Ziele. Ohne Verschlüsselung stünden die Ziele öffentlich im DNS (darum gab es bisher keine
     Weiterleitung, auch nicht für `postmaster@`); verschlüsseln geht laut Forward Email auch im Gratis-Plan.
     1. Auf `https://forwardemail.net/en/encrypt` den Klartext `forward-email=hello:<Adresse CS 1>,hello:<Adresse CS 2>`
        verschlüsseln (ohne Leerzeichen).
     2. Bei Metanet auf `@` einen **neuen** TXT-Eintrag mit dem Ergebnis anlegen; die Einträge von Brevo und
        `noreply@` nicht ändern. Ist der Wert länger als 255 Zeichen, teilt ihn Metanet in Stücke; Forward Email
        setzt sie ohne Trennzeichen wieder zusammen.
     3. **Vor dem Merge**, sonst nennen die Seiten eine Adresse, die mit 550 zurückkommt. Die TTL ist 24 Minuten.
     **Gesetzt am 9.12.2026** (CS 1): Die drei Nameserver von Metanet und die Resolver 1.1.1.1, 8.8.8.8 und 9.9.9.9
     lieferten danach beide `forward-email=`-Einträge; der verschlüsselte Wert ist Base64 eines Base64url-Werts, der
     mit `A` beginnt (Format `encryptV2` im Quellcode). Eine Testmail von einer dritten Adresse kam bei CS 1 und
     CS 2 an.
     Die Mail geht wie die Antworten über die USA, ohne Grundlage (oben, NFR-5; Datenschutzerklärung, Abschnitt 4);
     die Postfächer von CS 1 und CS 2 halten dann Personendaten unter NFR-5: Anfragen nach dem Erledigen löschen.
     **Prüfen:** `dig +short TXT sanktready.ch` zeigt drei Einträge; von aussen eine Mail an
     `hello@sanktready.ch` schicken, sie kommt in beiden Postfächern an; eine Ablehnung im Kalender kommt weiter
     in der App an (`Calendar reply: …` im Log). **Zurück:** den neuen TXT-Eintrag löschen.
   ```bash
   az containerapp env show -g rg-sanktready -n cae-sanktready-plc --query "{ip:properties.staticIp, asuid:properties.customDomainConfiguration.customDomainVerificationId}"
   az containerapp show -g rg-sanktready -n ca-sanktready --query properties.configuration.ingress.fqdn -o tsv
   ```
2. Hostnamen hinzufügen und verwaltete Zertifikate (gratis) binden; `sanktready.ch` über HTTP
   (A-Eintrag), `www` über den CNAME:
   ```bash
   az containerapp hostname add -g rg-sanktready -n ca-sanktready --hostname sanktready.ch
   az containerapp hostname bind -g rg-sanktready -n ca-sanktready --hostname sanktready.ch --environment cae-sanktready-plc --validation-method HTTP
   az containerapp hostname add -g rg-sanktready -n ca-sanktready --hostname www.sanktready.ch
   az containerapp hostname bind -g rg-sanktready -n ca-sanktready --hostname www.sanktready.ch --environment cae-sanktready-plc --validation-method CNAME
   ```
3. Domain in Brevo bestätigen, danach `APP_BASE_URL=https://sanktready.ch` und
   `MAIL_FROM=noreply@sanktready.ch` setzen (vorher lehnt Brevo den Absender ab).

**DNSSEC:** Metanet signiert die Zone (Schlüssel 47569) und hat ihn als CDS-Eintrag veröffentlicht. Am
28.11.2026 stand noch kein DS-Eintrag bei der Registry; am 2.12.2026 steht er (47569, Algorithmus 13),
die Zone wird also geprüft. Metanet hat ihn selbst eingetragen. Prüfen, ob der DS-Eintrag da ist:
```bash
dig +norecurse +noall +answer DS sanktready.ch @a.nic.ch
```

**DNS-Anbieter wechseln** (so am 28.11.2026 von Swizzonic zu Metanet):
1. Zone beim neuen Anbieter mit allen Einträgen oben anlegen, seine Vorgaben löschen und die Zone
   direkt bei seinen Nameservern abfragen (`dig … @ch.pro.io`), bevor sie live geht.
2. DNSSEC beim alten Anbieter ausschalten und warten, bis der DS-Eintrag bei **allen** .ch-Servern
   fehlt (`a`, `b`, `d`, `e`, `f.nic.ch`), danach noch 10 Minuten (TTL 600 s). Steht der alte DS
   noch, wenn die Nameserver wechseln, scheitert jede DNSSEC-Prüfung, und die Seite ist für viele weg.
   Swizzonic hörte gleich nach dem Entfernen auf zu signieren; Google (8.8.8.8) antwortete darum bis
   zu 10 Minuten lang ab und zu mit SERVFAIL, solange der alte DS im Cache lag. Sonst kein Unterbruch.
3. Erst dann die Nameserver umstellen und DNSSEC beim neuen Anbieter einschalten.

Die Registry veröffentlicht Änderungen mit Verzögerung: whois zeigt sie sofort, das Zonenfile erst
nach rund einer Stunde, und nicht auf allen Servern gleichzeitig. Massgebend ist `dig … @a.nic.ch`
und die anderen .ch-Server, nicht whois.

**Weiterleitung von `www`:** DNS kann nicht weiterleiten, der CNAME bringt `www` nur zum selben
Server. Die App antwortet darum auf `www.<Domain aus APP_BASE_URL>` mit 308 auf `APP_BASE_URL`
(`app/main.py`), weil Origin-Check und Session-Cookie nur für eine Adresse gelten. Andere Namen
leitet sie nicht weiter: Tick-Job und Smoke-Test rufen die App über `azurecontainerapps.io` auf.

## Wer hat Zugriff

- **CS 1 (Thierry):** Besitzer des Abos.
- **GitHub Actions:** Managed Identity `id-sanktready-deploy`, Contributor nur auf `rg-sanktready`;
  vertraut nur Workflows auf `main` von `Luggias/AIP-Sankt-Ready` (Regel `github-main-immutable`).
- **CS 2 (Lukas):** Rolle Contributor auf `rg-sanktready` seit 23.11.2026. Eine Gast-Einladung war nicht
  nötig, weil seine HSG-Adresse schon zum Tenant gehört. Contributor sieht auch die Werte der Secrets.

## Bekannte Eigenheiten

- **Öffentliche Route `/api/feed/{token}.ics`:** der Kalender-Feed pro Person, ohne Login; der Zugang ist das
  Geheimnis im Link (nur der Hash in der Datenbank). Ausserdem ruft die App die veröffentlichten Kalender der
  Personen ab (ausgehend, nur öffentliche https-Adressen); beides in `docs/calendar.md`.

- **Link-Scanner von HSG-Outlook:** Microsoft Safe Links öffnet Links aus Mails vorab, auch mit
  JavaScript. Darum bestätigt die Seite `/confirm` erst auf Knopfdruck (Review von PR #4, Befund T1).
- **Firewall «Allow Azure services»:** Ressourcen aller Azure-Kunden erreichen den Server. Die App
  verbindet sich darum mit einem User ohne Admin-Rechte; ein VNet würde mehr kosten.
- **Secrets in Skripten:** Die Werte gehen als `@datei` an die Azure-CLI, nie auf die Kommandozeile.
- **OIDC-Subject mit IDs:** Das Repo schickt das Subject im Format mit festen IDs
  (`repo:Luggias@157932318/AIP-Sankt-Ready@1461179331:ref:refs/heads/main`, Einstellung
  `use_immutable_subject`). Der erste automatische Deploy scheiterte darum mit `AADSTS700213`, weil die
  Regel noch `repo:Luggias/AIP-Sankt-Ready:…` erwartete. Die Regel ist angepasst (24.11.2026), und
  `infra/azure-setup.sh` fragt das Subject jetzt bei GitHub ab. Vorteil: Die Regel bleibt bei einer
  Umbenennung gültig, und ein gleichnamiges neues Repo könnte sie nicht übernehmen.
- **Merge von gestapelten PRs:** Nach jedem Merge den Branch löschen. Sonst stellt GitHub die Basis des
  nächsten PRs nicht auf `main` um, und er landet im alten Branch (so geschehen mit #4, nachgeholt mit #9).
