# Architektur: UML-Diagramme aus dem Code

Stand: 14.12.2026 · Code-Stand: `main` bei Commit `0f53383` (#104) · Lectures: Use Case und Activity
(L03), Komponenten (L04), Klassen und Sequenz (L05, L08)

Am 17.12.2026 gegen `main` bei `9560944` (#108) geprüft: Seither änderten sich in `app/`, `domain/` und
`migrations/` nur `app/api/auth.py` und `app/services/security.py` (höchstens zwei Passwortprüfungen
gleichzeitig, Threat Model A20). Keine Tabelle, kein Domänentyp und keine Abhängigkeit zwischen den
Schichten ist neu; `security.py` importiert zusätzlich nur `threading`. Die Diagramme gelten weiter.
Nach der Review von CS 2 zu #112 korrigiert: die Setup-Frist (Abschnitt 4), die Imports nach `domain/`
(Abschnitt 2.1, neu gezählt auf `9560944`) und einige Kleinigkeiten. Nach der zweiten Review (18.12.):
Abschnitt 5 auf dem Stand von #115, `domain/testing.py` in Abschnitt 2 und 2.1, FR-25 und die Imports aus
`app/db.py`.

Alle Diagramme sind aus dem Code abgeleitet, nicht aus dem Plan. Jedes Element ist gegen den Code
geprüft (Datei in Klammern) und, wo es eine gibt, gegen die FR. Die FRs selbst stehen in
`docs/requirements.md`, belegt sind sie über `docs/test-plan.md` (Abdeckung nach FR) und die Kommentare
im Code. Das Sequenzdiagramm gibt es schon: `docs/cv-upload-sequence.md`.

| Diagramm | Format | Quelle | Export für Slides |
|---|---|---|---|
| Use Case (Abschnitt 1) | PlantUML | `docs/diagrams/use-cases.puml` | `docs/diagrams/use-cases.svg` |
| Komponenten (Abschnitt 2) | PlantUML | `docs/diagrams/components.puml` | `docs/diagrams/components.svg` |
| Klassen (Abschnitt 3) | Mermaid | in dieser Datei | `docs/diagrams/class-*.svg` |
| Activity (Abschnitt 4) | PlantUML | `docs/diagrams/activity-booking.puml` | `docs/diagrams/activity-booking.svg` |
| Sequenz | Mermaid | `docs/cv-upload-sequence.md` | – |

**Warum zwei Formate:** GitHub rendert Mermaid, darum ist das Klassendiagramm Mermaid. Mermaid kennt
aber keine Akteure mit Systemgrenze (Use Case), keine angebotenen und benötigten Schnittstellen
(Komponenten) und weder Swimlanes noch Zeitereignisse (Activity). Für diese drei gibt es PlantUML; es
rendert lokal mit Java und Graphviz (Abschnitt 6), ohne Repo-Inhalt an einen Dienst zu schicken. Die
SVGs liegen neben den Quellen und werden hier eingebunden.

---

## 1. Use-Case-Diagramm (L03)

![Use-Case-Diagramm](diagrams/use-cases.svg)

**Akteure**
- **Studierende/r (HSG):** jede Person mit Konto. Zwei Rollen erben davon (Generalisierung):
  **Suchende/r** sucht und bucht (FR-5 bis FR-7), **Anbietende/r** veröffentlicht Slots und legt
  Verfügbarkeiten fest (FR-4, FR-33, FR-34). Dieselbe Person ist meist beides.
- **Zeit (Tick-Job):** Ein Azure Container Apps Job ruft alle 10 Minuten `POST /internal/tick`
  (`infra/azure-setup.sh`, `app/api/internal.py`). Was er auslöst, hat keinen menschlichen Akteur.
- **Externe Systeme:** Amazon Bedrock EU (CV lesen), Brevo (alle Mails), Zoom Video SDK (Call im
  Browser), die Kalender der Studierenden (Outlook, Google, Apple: ihre veröffentlichten .ics-Feeds
  und unser Feed), Forward Email (leitet Antworten auf Einladungen per Webhook an die App).

**Zuordnung zu den FRs**
- Nur Use Cases, die eine Person oder der Tick-Job auslöst. Reine Regeln sind keine Use Cases und
  stehen im Activity-Diagramm: FR-14 (wer wann bewerten darf), FR-15 (Scores ab 3 Bewertungen), FR-28
  (Sperre ab mehr als 3 Punkten), FR-30 (Punkte verfallen).
- FR-8 (Bestätigung) gehört zu «Slot buchen», FR-25 (nach dem Konto leitet `confirm.tsx` auf
  `/slots?welcome=1` weiter, dort steht «Now publish your first slots», `slots.tsx`) zu «Registrieren», FR-21 und FR-22 zu «CV hochladen», FR-38 (eigene
  Sessions nicht als belegt) zu «Sessions im eigenen Kalender». FR-35 gibt es nicht mehr
  (`docs/calendar.md`).
- «Am Videocall teilnehmen» ist eine Erweiterung von FR-11 (ADR-0006), in `docs/requirements.md` FR-39.
- Nicht gezeigt, weil nach dem SRD dazugekommen: neue Zeit oder Absage im Einvernehmen vorschlagen (#54,
  FR-40), früher beenden (#54, FR-41), Dateien zur Vorbereitung (#55, FR-42), Konto löschen (#52, FR-43)
  und Nachrichten an frühere Partner (#91, FR-45).
  Sie sind gebaut und getestet (`docs/test-plan.md`).

---

## 2. Komponentendiagramm (L04)

![Komponentendiagramm](diagrams/components.svg)

**Legende:** grau mit «gekauft» = gekaufter oder gemieteter Dienst; weiss = von uns gebaut. Ein Kreis
ist eine angebotene Schnittstelle, ein gestrichelter Pfeil eine Abhängigkeit (wer wen aufruft oder
importiert). **Rot = weicht von der strengen Schichtung ab.**

**Interne Komponenten**

| Komponente | Inhalt | Gedacht als Abhängigkeit nach unten |
|---|---|---|
| SPA | `frontend/` (React, Vite); vom Container als statische Dateien ausgeliefert, läuft im Browser | nur `/api/*` |
| `app/api` | 18 Router-Module in `app/api/`, dazu `app/schemas.py` (Pydantic), `app/auth.py`, `app/main.py` | `app/services` |
| `app/services` | 19 Module, u. a. `rules.py` (Fassade zu `domain/`), `jobs.py` (Tick), `email.py`, `cv.py`, `busy.py` | `app/repositories`, `domain/` |
| `app/repositories` | ein Modul `app/repositories.py` (der Plan sah ein Paket vor): Zeilen ↔ frozen dataclasses | `app/models`, `domain/types.py` |
| `app/models` | SQLAlchemy-Tabellen in `app/models/`, `app/db.py` (Engine, Session) | Postgres |
| `domain/` | reine Python-Module der BWL-Personen: `matching.py` (BWL 1), `booking_rules.py` (BWL 2), `ratings_blacklist.py` (BWL 3), dazu `firms.py`, `programmes.py`, `semester.py`, `zones.py`, `languages.py`, `testing.py` (Hilfen für Tests) | `domain/types.py`, andere Module in `domain/` (`matching.py` → `firms.py`, `testing.py` → `zones.py`) und die Standardbibliothek |
| `domain/types.py` | der Vertrag zwischen App und BWL-Modulen: `Profile`, `Slot`, `Booking`, `Rating`, `Point`, die Enums, `DURATIONS`, `POINTS` | – |
| Postgres | Postgres 16 auf Azure Database for PostgreSQL (B1ms), Schema per Alembic (`migrations/`) | – |

**Externe Komponenten (gekauft):** Azure Container Apps samt Tick-Job (ADR-0002, ADR-0004), Amazon
Bedrock EU (ADR-0005, `app/services/cv.py`), Brevo (`app/services/email.py`,
`app/services/mail_blocks.py`), Zoom Video SDK (ADR-0006: das Backend signiert nur das Token in
`app/services/video_call.py`, Bild und Ton laufen zwischen Browser und Zoom), Forward Email (MX der
Domain, Webhook auf `POST /api/calendar/replies`, `app/services/replies.py`) und die fremden
Kalender-Feeds (`app/services/busy.py` liest sie per HTTPS).

### 2.1 Die echten Abhängigkeiten

Gezählt am 14.12.2026 mit einem AST-Durchlauf über alle Imports in `app/` und `domain/`, auch Imports
in Funktionen; am 17.12.2026 auf `9560944` nachgezählt (Review CS 2 zu #112), am
28.12.2026 mit #91 nachgeführt. `app/api` hat 18 Module
mit Code und ein leeres `__init__.py`; «von 18» zählt nur diese, `app/schemas.py`, `app/auth.py` und
`app/main.py` (in derselben Komponente) sind gesondert genannt.

| Von → nach | Module | Bewertung |
|---|---|---|
| `app/api` → `app/services` | 15 von 18 | wie geplant |
| `app/api` → `app/models` | **14 von 18** importieren die Tabellen (`app.models`): auth, blacklist, bookings, calendar, call, links, partners, profile, ratings, search, session_changes, session_files, setup, slots. `app/db.py` aus derselben Komponente importieren alle 18: 16 die Datenbank-Session (`DbSession`) und `ReleasingRoute`, `cv.py` und `firms.py` nur `ReleasingRoute` | Abkürzung: Die Route baut ihre SQL-Abfrage selbst |
| `app/api` → `app/repositories` | **5 von 18**: blacklist, bookings, ratings, search, session_changes | Abkürzung an `app/services` vorbei |
| `app/api` → `domain/` (ohne `types.py`) | **8**: 7 von 18 und `app/schemas.py`. Funktionen rufen auf: `ratings.py` (`validate_rating`, `point_from_rating`, `performance_of`, `scores`), `blacklist.py` (`mutual_no_shows`, `status`), `firms.py` (`tier_of`), `auth.py` (`semester.term_of`), `app/schemas.py` (`firms.normalize_firm`, `normalize_firms`, `count_tiers`). Nur Konstanten, Listen und Typen holen `bookings.py` (`NO_SHOW_DELAY`), `links.py` (`zones.ZURICH`) und `search.py` (`matching.Criteria`); dazu `blacklist.py` (`LATE_CANCELLATION`, `RATING_WINDOW`), `firms.py` (`KNOWN_FIRMS`, `PROGRAMMES`), `auth.py` (`zones.ZURICH`) und `app/schemas.py` (Sprachen, Programme, Semester, Grenzen der Bewertung) | Abkürzung an `rules.py` vorbei |
| `app/api` → `domain/types.py` | 6 von 18, dazu `app/schemas.py` | Vertrag, für alle Schichten gedacht |
| `app/services` → `app/api` | **1**: `jobs.py` importiert `has_teams_meeting` aus `app/api/setup.py` | **nach oben** |
| `app/services` → `app/schemas.py` | **2**: `calendar.py` (`looks_like_link`), `replies.py` (`HSG_DOMAIN`) | nach oben, nur eine Hilfsfunktion und eine Konstante |
| `app/services` → `app/repositories` | 2: `rules.py`, `jobs.py` | wie geplant |
| `app/services` → `app/models` | 10 | Services ohne eigenes Repository |
| `app/services` → `domain/` (ohne `types.py`) | **7**: `rules.py` (die Regeln von BWL 1 bis 3), `cv.py` (normalisiert Firmen, Programme, Semester); nur Konstanten holen `accounts.py`, `session_files.py` (`RATING_WINDOW`), `email.py` (`zones.ZURICH`), `practice_tips.py` (`SUB_FEEDBACK`); `jobs.py` holt das Enum `SetupStatus` | wie geplant |
| `app/services` → `domain/types.py` | 5 | Vertrag |
| `app/repositories` → `app/models`, `domain/types.py` | 1 | wie geplant |
| `app/repositories` → `domain/` (ohne `types.py`) | 1: `ratings_blacklist.RATING_WINDOW` | nur eine Konstante |
| `app/models` → `domain/types.py` | 4 (die Enums als Spaltentypen), `profile.py` auch `domain/semester.py` und `domain/zones.py` | wie geplant |
| `domain/` → `domain/` | `matching.py` → `firms.py` (`firm_key`), `testing.py` → `zones.py` (`ZURICH`) | erlaubt, der Test lässt `domain.*` zu |
| `domain/` → irgendetwas ausserhalb | **0** | durch einen Test erzwungen, siehe unten |

**Die Regel und wo wir abweichen**
- Die Ordnerstruktur im Plan (`docs/plan-cs1.md`, Abschnitt 2) legt die Schichten API → Services →
  Repositories → Models nahe; als Regel aufgeschrieben ist nur die für `domain/` (Kopf von
  `domain/types.py`: «Import only this module and the standard library»). Streng eingehalten ist
  genau diese: `domain/` importiert ausschliesslich die Standardbibliothek und sich selbst.
  `tests/domain/test_types.py::test_domain_imports_only_stdlib` geht mit `ast` jedes Modul in
  `domain/` durch und schlägt fehl, sobald eines etwas ausserhalb einer Positivliste importiert (z. B.
  SQLAlchemy oder FastAPI). Der Test läuft im Pre-commit-Hook und in der CI.
- Darüber ist die Schichtung locker (relaxed layering): Die meisten Routen lesen und schreiben ihre
  Tabellen selbst, in einer Transaktion mit Zeilensperren (`lock_student` in `app/api/slots.py`,
  `with_for_update` für Buchungen; NFR-3). Die Regeln der BWL-Module rufen sie über
  `app/services/rules.py` auf, vier Router-Module und `app/schemas.py` aber auch direkt.
- Der eine Import nach oben in ein Router-Modul (`jobs.py` → `app/api/setup.py`) ist ein Versehen:
  `has_teams_meeting` ist eine reine Funktion über `BookingSetup` und gehört in einen Service. Nach
  oben gehen auch die zwei Imports aus `app/schemas.py` (`calendar.py`, `replies.py`); sie holen nur
  eine Hilfsfunktion und eine Konstante. Siehe Abschnitt 7.

---

## 3. Klassendiagramm (L05, L08)

Zwei Sichten, beide aus dem Code: die **Domänentypen** (`domain/types.py` und die Klassen der
BWL-Module), mit denen die Regeln rechnen, und die **Tabellen** (`app/models/`), in denen die Daten
liegen. `app/repositories.py` übersetzt zwischen beiden (Abschnitt 3.3).

### 3.1 Domänenmodell (`domain/`)

Alle Klassen sind `@dataclass(frozen=True)`, alle Zeiten timezone-aware in UTC. Beziehungen über eine
ID (z. B. `Rating.booking_id`) sind gestrichelt und mit dem Feld beschriftet: `domain/` hält keine
Objektreferenzen ausser `Booking.slot` und `Match.profile`, `Match.free_slots`.

```mermaid
classDiagram
    direction LR
    class Track {
        <<enumeration>>
        CONSULTING
        LAW
        IB
        PE
        OTHER
    }
    class Format {
        <<enumeration>>
        CASE
        TECHNICAL
        FIT
    }
    class Gpa {
        <<enumeration>>
        HIGH
        MID
        LOW
    }
    class Reason {
        <<enumeration>>
        LATE_CANCELLATION
        NO_SHOW
    }
    class Profile {
        <<frozen>>
        +student_id: int
        +programme: str
        +semester: int
        +tracks: frozenset~Track~
        +gpa: Gpa or None
        +internships: dict tier to count
        +languages: frozenset~str~
        +target_firms: frozenset~str~
    }
    class Slot {
        <<frozen>>
        +slot_id: int
        +owner_id: int
        +start: datetime
        +duration: timedelta
        +format: Format
        +online: bool
        +booked: bool
        +track: Track or None
        +languages: frozenset~str~
    }
    class Booking {
        <<frozen>>
        +booking_id: int
        +slot: Slot
        +booker_id: int
        +agreed: frozenset~int~
        +booked_at: datetime
        +moved_at: datetime or None
    }
    class Rating {
        <<frozen>>
        +booking_id: int
        +rater_id: int
        +rated_id: int
        +submitted: datetime
        +no_show: bool
        +punctuality: int or None
        +engagement: int or None
        +preparation: int or None
        +performance: float or None
        +feedback: str
    }
    class Point {
        <<frozen>>
        +student_id: int
        +reason: Reason
        +booking_id: int
        +at: datetime
    }
    class Criteria {
        <<frozen>>
        +track: Track
        +format: Format
        +languages: frozenset~str~
        +programmes: frozenset~str~
        +semester: int or None
        +gpa: Gpa or None
        +tier: int or None
        +firm: str or None
    }
    class Match {
        <<frozen>>
        +profile: Profile
        +free_slots: list~Slot~
        +scores: dict or None
    }
    class Status {
        <<frozen>>
        +points: int
        +suspended_until: datetime or None
    }
    class SetupStatus {
        <<enumeration>>
        PENDING
        CONFIRMED
        REMIND
        CANCEL
    }
    class matching {
        <<module BWL 1>>
        +find_partners(searcher_id, criteria, profiles, slots, suspended, now, scores) list~Match~
    }
    class booking_rules {
        <<module BWL 2>>
        +can_book(booker_id, slot, suspended, now) bool
        +cancellation_points(cancelled_at, start, agreed_by_both) int
        +can_move(booking, new_start, suspended, now) bool
        +setup_status(booking, now) SetupStatus
    }
    class ratings_blacklist {
        <<module BWL 3>>
        +validate_rating(rating, booking, existing) list~str~
        +point_from_rating(rating, booking) Point or None
        +mutual_no_shows(ratings) set~int~
        +status(points, now, mutual_no_show_bookings) Status
        +scores(received) dict or None
    }

    Booking "0..*" --> "1" Slot : slot
    Slot "0..*" ..> "1" Profile : owner_id
    Booking "0..*" ..> "1" Profile : booker_id
    Rating "0..2" ..> "1" Booking : booking_id
    Rating "0..*" ..> "1" Profile : rater_id, rated_id
    Point "0..*" ..> "1" Booking : booking_id
    Point "0..*" ..> "1" Profile : student_id
    Match "0..*" --> "1" Profile : profile
    Match "0..*" --> "1..*" Slot : free_slots
    matching ..> Criteria
    matching ..> Match
    booking_rules ..> Booking
    booking_rules ..> SetupStatus
    ratings_blacklist ..> Rating
    ratings_blacklist ..> Point
    ratings_blacklist ..> Status
```

**Gelesen aus:** `domain/types.py` (Profile, Slot, Booking, Rating, Point, die vier Enums),
`domain/matching.py` (Criteria, Match, `find_partners`), `domain/booking_rules.py` (SetupStatus und
vier Funktionen), `domain/ratings_blacklist.py` (Status und die Funktionen, die die App aufruft; das
Modul hat weitere, z. B. `validate_sub_feedback`, `performance_of`). Die Module haben keine Klassen
mit Methoden, nur Funktionen; im Diagramm sind sie als Klassen mit Stereotyp «module» gezeichnet.
`Gpa or None` steht für Pythons `Gpa | None` (Multiplizität 0..1).

### 3.2 Tabellen (`app/models/`)

Zwei Ausschnitte, damit die Diagramme lesbar bleiben. Fremdschlüssel mit ihrer Löschregel; RESTRICT
heisst: Verlaufsdaten werden nie hart gelöscht (ADR-0003, NFR-4).

**Buchung, Session, Bewertung**

```mermaid
classDiagram
    direction LR
    class User {
        <<table users>>
        +id: int PK
        +email: str or None, unique
        +password_hash: str or None
        +deleted_at: datetime or None
    }
    class Profile {
        <<table profiles>>
        +student_id: int PK FK
        +name, programme: str
        +semester_entered, semester_term: int
        +tracks, languages: JSON
        +gpa: Gpa or None
        +internships_tier1..3: int
        +internship_firms, target_firms: JSON
    }
    class Slot {
        <<table slots>>
        +id: int PK
        +start: timestamptz
        +duration_minutes: int
        +format: Format
        +track: Track or None
        +languages: JSON
        +online: bool
        +deleted_at: timestamptz or None
    }
    class Booking {
        <<table bookings>>
        +id: int PK
        +status: BookingStatus
        +created_at, moved_at
        +setup_reminded_at, reminded_at
        +cancelled_at, cancel_reason: CancelReason
        +calendar_sequence: int
        +call_topic, ended_at
    }
    class BookingStatus {
        <<enumeration>>
        ACTIVE
        CANCELLED
    }
    class CancelReason {
        <<enumeration>>
        BY_STUDENT
        SETUP_TIMEOUT
        SUSPENSION
        AGREED
    }
    class BookingSetup {
        <<table booking_setups>>
        +focus, location, preparation: str
        +online, video_call: bool
    }
    class SetupAgreement {
        <<table setup_agreements>>
        +agreed_at: timestamptz
    }
    class SetupProposal {
        <<table setup_proposals>>
    }
    class SessionProposal {
        <<table session_proposals>>
        +kind: ProposalKind
        +start: timestamptz or None
    }
    class CallJoin {
        <<table call_joins>>
        +joined_at: timestamptz
    }
    class SessionFile {
        <<table session_files>>
    }
    class PendingNotice {
        <<table pending_notices>>
        +kind: NoticeKind
    }
    class Rating {
        <<table ratings>>
        +id: int PK
        +submitted_at: timestamptz
        +no_show: bool
        +punctuality, engagement, preparation: int or None
        +performance: numeric 2,1 or None
        +feedback: text
        +track: str or None
        +sub_feedback: JSON
    }
    class Point {
        <<table points>>
        +id: int PK
        +reason: Reason
        +at: timestamptz
    }
    class SuspensionNotice {
        <<table suspension_notices>>
        +until: timestamptz
        +lifted_mail_at: timestamptz or None
    }
    class KeptPoints {
        <<table kept_points>>
        +email_key: HMAC
    }

    Profile "0..1" --> "1" User : student_id CASCADE
    Slot "0..*" --> "1" User : owner_id RESTRICT
    Booking "0..*" --> "1" Slot : slot_id RESTRICT, max. 1 aktiv
    Booking "0..*" --> "1" User : booker_id RESTRICT
    Booking ..> BookingStatus
    Booking ..> CancelReason
    BookingSetup "0..1" --> "1" Booking : CASCADE
    SetupAgreement "0..2" --> "1" Booking : CASCADE
    SetupProposal "0..1" --> "1" Booking : CASCADE
    SessionProposal "0..1" --> "1" Booking : CASCADE
    CallJoin "0..2" --> "1" Booking : CASCADE
    SessionFile "0..*" --> "1" Booking : CASCADE
    PendingNotice "0..2" --> "1" Booking : CASCADE
    Rating "0..2" --> "1" Booking : RESTRICT, unique je Rater
    Rating "0..*" --> "1" User : rater_id, rated_id RESTRICT
    Point "0..*" --> "1" Booking : RESTRICT
    Point "0..*" --> "1" User : student_id RESTRICT
    SuspensionNotice "0..1" --> "1" User : CASCADE
    KeptPoints "0..1" --> "1" User : user_id RESTRICT
```

`SetupAgreement`, `CallJoin`, `PendingNotice` und `SetupProposal`, `SessionProposal` haben zusätzlich
einen Fremdschlüssel auf `users` (die Person, die zustimmt, beitritt, benachrichtigt wird oder
vorschlägt), ebenso `SessionFile` (`uploader_id`), `Booking` (`cancelled_by`, `ended_by`, SET NULL) und
`KeptPoints` (`successor_id`, das neueste Konto derselben Adresse, SET NULL).
Sie fehlen im Bild, damit es lesbar bleibt.

`PartnerMessage` (`partner_messages`, #91, 28.12.2026) ist in den Bildern noch nicht gezeichnet: Text, `created_at`,
`read_at` und zwei Fremdschlüssel auf `users` (`sender_id`, `recipient_id`, CASCADE). Sie hängt nicht an einer
Buchung; ob die zwei sich schreiben dürfen, prüft `app/services/partners.py` bei jeder Anfrage an ihren Sessions.

**Konto, Kalender, Betrieb**

```mermaid
classDiagram
    direction LR
    class User {
        <<table users>>
    }
    class PendingRegistration {
        <<table pending_registrations>>
        +email: str unique
        +profile: JSON
        +token_hash: str
        +expires_at: timestamptz
    }
    class AuthSession {
        <<table auth_sessions>>
        +token_hash: str unique
        +expires_at: timestamptz
    }
    class PasswordResetToken {
        <<table password_reset_tokens>>
        +token_hash: str unique
        +expires_at, used_at
    }
    class CalendarSettings {
        <<table calendar_settings>>
        +feed_token_hash: str or None
        +invitations: bool
    }
    class CalendarSource {
        <<table calendar_sources>>
        +url: text, secret
        +synced_at, error
    }
    class BusyTime {
        <<table busy_times>>
        +starts, ends: timestamptz
    }
    class AvailabilityWindow {
        <<table availability_windows>>
        +weekday: 0..6
        +earliest, latest: time
    }
    class RateCount {
        <<table rate_counts>>
        +name, hour: PK
        +n: int
    }
    class LinkVisit {
        <<table link_visits>>
        +source, day: PK
        +n: int
    }

    AuthSession "0..*" --> "1" User : CASCADE
    PasswordResetToken "0..*" --> "1" User : CASCADE
    CalendarSettings "0..1" --> "1" User : CASCADE
    CalendarSource "0..3" --> "1" User : CASCADE
    BusyTime "0..*" --> "1" CalendarSource : CASCADE
    BusyTime "0..*" --> "1" User : CASCADE
    AvailabilityWindow "0..*" --> "1" User : CASCADE
```

`PendingRegistration` (vor der Bestätigung gibt es noch keinen `User`, FR-2, FR-23), `RateCount` (die
Tagesbudgets, `app/services/rate_limit.py`) und `LinkVisit` (Zähler der Kurzlinks) haben keine
Fremdschlüssel. «0..3» bei `CalendarSource` prüft die API (`MAX_SOURCES` in `app/api/calendar.py`), nicht
die Datenbank.

### 3.3 Von der Tabelle zum Domänentyp

`app/repositories.py` übersetzt; die BWL-Module sehen nie ein SQLAlchemy-Objekt.

| Domänentyp | Aus | Was die Übersetzung tut |
|---|---|---|
| `Profile` | `profiles` | `internships_tier1..3` → `internships` als dict; `semester` zählt seit der Eingabe weiter (#18); Name, Firmen der Praktika, LinkedIn bleiben weg |
| `Slot` | `slots` | `duration_minutes` → `timedelta`; `booked` gibt es nicht als Spalte: abgeleitet aus einer aktiven Buchung |
| `Booking` | `bookings`, `slots`, `setup_agreements` | `agreed` = Personen mit einer Zeile in `setup_agreements`; `booked_at` = `created_at`; **kein Status**: Die Domäne sieht eine Absage nicht, darum gehen nur aktive Buchungen hinein |
| `Rating` | `ratings` | `submitted_at` → `submitted`; `track` und `sub_feedback` (Feedbackbogen, #36) bleiben weg und werden mit `validate_sub_feedback` separat geprüft |
| `Point` | `points` | eins zu eins |

`app/services/jobs.py` baut `Booking` für die Setup-Frist selbst (`_decide_setup`), statt
`to_domain_booking` zu nutzen; das Ergebnis ist dasselbe.

### 3.4 Abweichungen zum Entwurf (`docs/plan-cs1.md`, Abschnitt 3)

Der Entwurf ist vom 23.11.2026, vor Session 2. Pro Abweichung: Ändert sich der Code oder das Design,
und warum (L08, Folie 52). «Beschlossen» heisst: Der Entscheid steht in einem Protokoll, einem Issue oder
einer Review; «Vorschlag» heisst: noch nicht von der Gruppe entschieden.

| # | Entwurf | Code heute | Code oder Design? | Warum |
|---|---|---|---|---|
| A1 | `users`: E-Mail endet auf `@student.unisg.ch` | CHECK nur auf Kleinschreibung; die HSG-Domain prüft die API (`app/schemas.py`, `HSG_DOMAIN`). E-Mail und Passwort-Hash dürfen NULL sein; neu `deleted_at`, `call_notice_at`, `mail_blocked_at` | **Design** (beschlossen) | Konto löschen (#52) behält die Zeile ohne Adresse, weil Slots, Buchungen und Punkte auf sie zeigen (RESTRICT, ADR-0003). FR-1 ist an der Eingabe getestet (`test_fr1_*`) |
| A2 | `profiles`: Formate pro Person; Praktika «pro Tier» eingegeben | keine Formate; `internship_firms`, die Tier-Zahlen daraus berechnet (`domain/firms.py`, `count_tiers`); neu `other_track`, `linkedin_url` (#51), `semester_term` (#18) | **Design** (beschlossen) | Das Format gehört zum Slot (Session 2, 24.11.2026). Tiers vom Server statt eingetippt (Testfall T-3); der Wortlaut von FR-3b muss nachziehen (`docs/plan-cs2.md`) |
| A3 | `slots`: owner, start, duration, online, Soft-Delete | dazu `format` (Session 2), `track` und `languages` pro Slot (#49) | **Design** (beschlossen) | Session 2; Weekly vom 2.12.2026 (#49): Die Suche vergleicht den Slot, nicht das Profil |
| A4 | `bookings`: Status, `cancelled_by`, `cancelled_at`, Partial Unique Index | alles wie geplant, dazu `cancel_reason`, `moved_at`, `setup_reminded_at`, `reminded_at`, `calendar_sequence`, `*_invited`, `*_declined`, `call_topic`, `ended_at`, `ended_by` | **Design** ergänzen (beschlossen) | Der Tick muss wissen, was er schon getan hat (jede Erinnerung genau einmal); Grund der Absage entscheidet über Punkte (FR-10, FR-12, FR-29); Kalender-Updates (FR-36, FR-37); #54; ADR-0006 |
| A5 | `booking_setup`: Fokus, **Format**, Vorbereitung | Tabelle `booking_setups`: Fokus, online, Ort oder Link, Videocall, Vorbereitung; kein Format. Neu `setup_proposals` (eingefrorenes Setup) und `session_proposals` (#54) | **Design** (beschlossen) | Format am Slot (Session 2). Wo man sich trifft, ist der Kern von FR-11. Das Einfrieren nach der Frist schliesst A12 im Threat Model |
| A6 | `ratings`, `points`: «nur das Schema» | `ratings` mit vier Scores (`performance` mit einer Dezimale, #58), Feedback, Feedbackbogen (`track`, `sub_feedback`, #36), unique pro Buchung und Rater (FR-14); `points` wie geplant | **Design** (beschlossen) | FR-13 als Feedbackbogen (#36, #53) |
| A7 | (kein Eintrag) | `points` hat keinen Unique-Constraint auf (Person, Grund, Buchung), den `ratings_blacklist.py` empfiehlt | **Vorschlag: Code** ergänzen, nach der Abgabe | Heute verhindern andere Regeln Duplikate: Eine Buchung wird nur einmal abgesagt (gesperrte Zeile, Status), ein No-Show-Punkt entsteht nur mit einem Rating (unique pro Rater und Buchung). Ein Constraint wäre die zweite Sicherung |
| A8 | Kalender-Tabellen «erst nach Session 2» | `calendar_settings`, `calendar_sources` (bis 3, #50), `busy_times`, `availability_windows` | **Design** ergänzen (beschlossen) | FR-31 bis FR-34, FR-36 bis FR-38; nur der Feed, kein Login bei Microsoft oder Google (`docs/calendar.md`) |
| A9 | (nicht im Entwurf) | `kept_points` (#52), `suspension_notices` (FR-27), `pending_notices` und `rate_counts` (Review PR #35), `call_joins` (A12), `session_files` (#55), `link_visits`, `partner_messages` (#91) | **Design** ergänzen (beschlossen) | je ein Issue oder eine Review; `rate_counts`, weil Zähler im Speicher bei Scale-to-zero verloren gehen |
| A10 | Abschnitt 2: `app/repositories/` als Paket; Schichten API → Services → Repositories (nur über die Struktur) | ein Modul `app/repositories.py`; 14 von 18 Router-Modulen nutzen `app/models` direkt, 5 `app/repositories` (Abschnitt 2.1) | **Design** beschreiben, wie es ist (Vorschlag) | Umbauen vor der Abgabe wäre riskant und bringt keine Funktion; die Abweichung ist hier dokumentiert |
| A11 | Abschnitt 2: Services liegen unter der API (nur über die Struktur) | `app/services/jobs.py` importiert `has_teams_meeting` aus `app/api/setup.py` | **Vorschlag: Code** (klein, Abschnitt 7) | Eine reine Funktion am falschen Ort; Verschieben ändert kein Verhalten |
| A12 | «`domain/types.py` gilt so, wie im Aufteilungsentwurf beschlossen» | seither geändert: `Profile` ohne Formate, `Slot.format`, `Slot.track`, `Slot.languages`, `Booking.booked_at`, `Booking.moved_at`, `Rating.performance` als float, `DURATIONS` | **Design** (beschlossen) | jede Änderung nur mit der Gruppe (Kopf von `types.py`): Session 2 und PR #8 (`booked_at` für die FR-12-Frist), #49, #57, #58; 120 Minuten für Case und Technical seit 10.12.2026 |

---

## 4. Activity-Diagramm: Buchung bis Sperre (L03)

![Activity-Diagramm](diagrams/activity-booking.svg)

**Notation:** vier Swimlanes (Student A, Student B, Sankt Ready, Tick-Job). Die Sanduhr ist ein
Zeitereignis (time event): Der Tick-Job wird nicht von einer Person ausgelöst, sondern alle 10
Minuten. Der schwarze Balken teilt in zwei parallele Flüsse (fork) und führt sie wieder zusammen (join).
● mit Ring = Ende der ganzen Aktivität; ⊗ = Ende nur dieses Flusses (ein unhappy path, nach dem nichts
mehr passiert).

**Ablauf und wo er im Code steht**
1. **Buchen:** `booking_rules.can_book` (frei, künftig, nicht der eigene, nicht gesperrt), dazu prüft
   `app/api/bookings.py` Konflikte mit eigenen Sessions und die Limits (`repositories.booking_limit`).
   Zwei gleichzeitige Buchungen: Der Partial Unique Index lässt nur eine durch, die andere erhält 409
   (NFR-3, `tests/db/test_nfr3_concurrency.py`).
2. **Setup:** Jede Änderung löscht die Zustimmungen (FR-12, `app/api/setup.py`). Parallel prüft der
   Tick `booking_rules.setup_status`: ab 48 h vorher einmal erinnern, ab 24 h vorher absagen, aber nur,
   wenn die Erinnerung ausging (`app/services/jobs.py`, `setup_deadlines`). Die Erinnerung geht nur raus,
   solange bis zur Frist noch `REMIND_AT_LEAST` (12 h, `app/services/rules.py`) bleiben, also zwischen
   48 h und 36 h vor Beginn. Diese Absage beendet die ganze Aktivität, auch den Zweig der Studierenden.
   Wer weniger als 36 h vorher bucht oder verschiebt, hat keine Frist.
3. **Absage:** `booking_rules.cancellation_points`: unter 24 h vor Beginn 1 Punkt, sonst 0; 0, wenn
   beide zustimmten (#54). Nach Beginn lehnt die API ab (409).
4. **No-Show:** frühestens 15 min nach Beginn (`NO_SHOW_DELAY`), nur wenn beide dem Setup zugestimmt
   hatten, der Gemeldete nicht rechtzeitig dem Call beigetreten ist und die Session nicht vorher beendet
   wurde (`ratings_blacklist.validate_rating`, `app/api/ratings.py`, `no_show_refusal`). Der Punkt
   (2 Punkte) ist auf den Beginn der Session datiert (`point_from_rating`).
5. **Punkte und Sperre:** `ratings_blacklist.status` zählt in Zeitfolge. Mehr als 3 Punkte sperren für
   120 Tage (FR-28); 120 Tage ohne neuen Punkt lassen alle verfallen (FR-30); der erste gegenseitige
   No-Show in 120 Tagen zählt nicht (Option D). Die Sperre wirkt sofort beim Buchen und
   Veröffentlichen (`app/api/bookings.py`, `app/api/slots.py`); die bestehenden Sessions sagt der
   nächste Tick ab (FR-29, `suspension_cancellations`) und zieht dabei die gebuchten Slots der Person
   zurück. Ihre freien Slots bleiben, aber die Suche zeigt sie nicht (`app/api/search.py`), und Buchen
   lehnt sie ab (409). Die Mail zum Ende der Sperre schickt `suspension_lifted` (FR-27).

**Vereinfachungen:** Absagen geht jederzeit vor Beginn; das Diagramm zeigt die Entscheidung nach der
Setup-Phase, damit es lesbar bleibt. B kann ebenso absagen und melden wie A. Verschieben (#54), die
Erinnerung 24 h vorher (FR-9) und das Ende einer Sperre mitten in der Zeitfolge sind weggelassen.

---

## 5. Sequenzdiagramm (L05, L08)

`docs/cv-upload-sequence.md`: CV-Upload von der Auswahl bis zur Registrierung, mit allen Fehlerwegen
(FR-19 bis FR-22, NFR-5).

Es war seit dem 1.12.2026 nicht nachgeführt und wich in zwei Punkten vom Code ab; CS 2 hat es mit #115
nachgeführt (18.12.2026, Design geändert, nicht der Code): Das Tagesbudget `cv_total` (200) zählt seit der
Review von PR #35 in Postgres (`rate_counts`, `shared="cv"` in `app/services/rate_limit.py`) und überlebt
einen Neustart; nur die Limits pro IP leben im Speicher. Ausserdem liest das Modell seit #51 auch den
LinkedIn-Link aus dem CV (`linkedin_url` in `app/services/cv.py`).

---

## 6. Diagramme neu erzeugen

PlantUML braucht Java und Graphviz (`dot`), beides lokal; das JAR liegt nicht im Repo
(z. B. `plantuml.jar` von plantuml.com oder aus der VS-Code-Erweiterung «PlantUML»):

```bash
java -jar plantuml.jar -tsvg docs/diagrams/*.puml
```

Am 17.12.2026 mit PlantUML 1.2024.3 aus der VS-Code-Erweiterung erzeugt.

Die Mermaid-Diagramme rendert GitHub selbst. Die SVGs für die Slides erzeugt die Mermaid-CLI
(`@mermaid-js/mermaid-cli` 11, sie startet Chrome) aus dieser Datei. Sie nummeriert die drei
Klassendiagramme in ihrer Reihenfolge:

```bash
mkdir -p /tmp/arch
npx -p @mermaid-js/mermaid-cli@11 mmdc -b white -i docs/architecture.md -o /tmp/arch/architecture.md
cp /tmp/arch/architecture-1.svg docs/diagrams/class-domain.svg
cp /tmp/arch/architecture-2.svg docs/diagrams/class-tables-booking.svg
cp /tmp/arch/architecture-3.svg docs/diagrams/class-tables-account.svg
```

Mit einem installierten Chrome statt des mitgelieferten: vorher `PUPPETEER_SKIP_DOWNLOAD=1` setzen und
`mmdc` mit `-p puppeteer.json` aufrufen, darin `{"executablePath": "<Pfad zu Chrome>"}`. So am
17.12.2026 erzeugt (mmdc 11.17.1); die erste Fassung vom 14.12. war im Browser gerendert.

---

## 7. Offene Punkte

- **Import nach oben beheben (Vorschlag, A11):** `TEAMS_HOSTS` und `has_teams_meeting` aus
  `app/api/setup.py` nach `app/services/calendar.py` verschieben; `app/api/setup.py`,
  `app/api/bookings.py`, `app/api/session_changes.py` und `app/services/jobs.py` importieren sie von
  dort. Kein Verhalten ändert sich; die Tests zu Teams (u. a. `tests/api/test_cancel.py`,
  `tests/api/test_session_changes.py`) decken es ab.
- **Lockerere Imports aus `app/schemas.py`** in `app/services/calendar.py` und `app/services/replies.py`:
  `looks_like_link` und `HSG_DOMAIN` gehören eher in einen Service; kleiner, aber mehr Dateien.
- **Toter Ersatzcode:** `app/services/rules.py` hat für `find_partners` noch die Ersatzlogik aus der Zeit
  vor BWL 1. Sie läuft nie (`domain/matching.py` wirft kein `NotImplementedError` mehr) und kennt #56
  nicht; sie kann weg.
