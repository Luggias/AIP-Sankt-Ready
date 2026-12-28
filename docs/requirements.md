# Requirements of Sankt Ready

Status: 18.12.2026, FR-45 added on 28.12.2026 · group work · in English, because the reports quote it

This is the full list of requirements, in the wording of the app **as built**. It is based on the group's
requirements document (SRD), which itself is not in this repository. Where the app differs from the SRD, the
column «Changed since the SRD» says what changed and where it was decided («–»: nothing). Each requirement was compared with
the code on 18.12.2026, with Claude Code.

- **Which test checks which requirement:** `docs/test-plan.md`, section «Abdeckung nach FR/NFR».
- **Count:** 46 functional requirements: FR-1 to FR-38 without FR-35, plus FR-3a and FR-3b (39), and seven
  extensions, FR-39 to FR-45 (FR-45 came after the submission of 18.12.2026). Eight non-functional requirements.
- **Features** are the seven of the project proposal of 6 October 2026: (1) HSG-exclusive access, (2) personal
  profiles, (3) multi-track preparation, (4) partner matching, (5) booking tool, (6) guided session setup,
  (7) mutual ratings and feedback. «New» means added after the proposal.

## Functional requirements

### Access and profiles

| ID | Requirement | Feature | Changed since the SRD |
|---|---|---|---|
| FR-1 | The system shall accept a registration only with an e-mail address ending in «@student.unisg.ch», in any capitalisation. | 1 | Capitalisation added |
| FR-2 | The system shall activate an account only after the student has opened the confirmation link sent to that address and entered the password chosen at registration. | 1 | Password added, so that the link alone is not enough (review of PR #3) |
| FR-3 | The system shall let a student create and edit a profile with name, programme at HSG, current semester, target tracks (consulting, law, investment banking, private equity, other), GPA category (FR-3a), internship experience (FR-3b) and languages, and optionally the firms they are preparing for and a LinkedIn link. | 2, 3 | «Programme» instead of «major»; target firms; the interview format moved to the slot, FR-4 (all Session 2, 24.11.); LinkedIn and a name for the track «other» (#51); the semester goes up by itself each February and August (#18) |
| FR-3a | The system shall let a student choose one of three GPA categories on the HSG grading scale (5.5 and above, 5.0 to 5.49, below 5.0) or not state it. | 2 | Stating it is optional |
| FR-3b | The system shall let a student name the firms of their internships and derive from them the number of internships per tier, one per firm: Tier 1 and Tier 2 from a fixed list of firms (`domain/firms.py`), Tier 3 for every other firm. | 2, 4 | The student names firms instead of typing numbers per tier |

### Availability and matching

| ID | Requirement | Feature | Changed since the SRD |
|---|---|---|---|
| FR-4 | The system shall let a student publish time slots with date, start time, one interview format, a duration allowed for that format, meeting format (online or in person), one of their target tracks and at least one of their languages, and delete their own slots that are not booked. Allowed are 90 or 120 minutes for a case study, 60, 90 or 120 for a technical interview, and 30, 45, 60 or 90 for a personal fit interview. | 5 | Format and durations per slot (Session 2; 120 minutes since 10.12.); track and languages per slot (#49) |
| FR-5 | The system shall list the students who have a free slot of a chosen track, interview format and at least one chosen language, optionally filtered by programme, minimum semester, minimum GPA category, internship tier and target firm, each with their scores of FR-15, sorted by the earliest fitting slot. | 4 | The slot decides instead of the profile (#49, #56); semester and GPA category are a minimum instead of an exact value; several languages; filter by target firm; order by the earliest slot; the three scores of FR-15 instead of one «reliability score» |
| FR-6 | The system shall show in the search results only students who have at least one free future slot that fits the search, and never the searching student. | 4 | «That fits the search» added (#56) |

### Booking

| ID | Requirement | Feature | Changed since the SRD |
|---|---|---|---|
| FR-7 | The system shall let a student book a free future slot of another student and then no longer show that slot to anyone else. | 5 | «Future» added: a slot that has started cannot be booked |
| FR-8 | The system shall send a confirmation e-mail to both students when a slot is booked. | 5 | – |
| FR-9 | The system shall send both students a reminder e-mail 24 hours before the session, unless it was booked less than 24 hours before the start. | 5 | Exception for bookings at short notice (30.11.) |
| FR-10 | The system shall let either student cancel a booking before its start and record a cancellation less than 24 hours before the start as a late cancellation (1 blacklist point), unless both students agreed to the cancellation. | 5, 7 | «Before its start» added; no point if both agree (#57) |

### Session setup

| ID | Requirement | Feature | Changed since the SRD |
|---|---|---|---|
| FR-11 | The system shall let both students agree on the interview focus, the meeting format (online with a meeting link or the app's video call of FR-39, or in person with a place) and any preparation. Once both have agreed and the session starts within 24 hours, a change shall apply only after the other student has accepted it. | 6 | Meeting link and place are part of the setup; video call (ADR-0006); agreed setup frozen in the last 24 hours (threat model, A12) |
| FR-12 | The system shall remind both students 48 hours before a session if they have not both agreed to the setup, and cancel the booking without points for anyone and inform both if they still have not both agreed 24 hours before the start, provided the reminder was sent. Sessions booked or moved less than 36 hours before the start shall have no such deadline. | 6 | Cancelled only after a reminder (review of PR #8). No deadline for sessions at short notice (Session 2, `docs/session-2-decisions.md`, section 3): decided were 24 hours, built are 36, because the reminder must go out at least 12 hours before the deadline (`REMIND_AT_LEAST`, review of PR #14); the same for moved sessions (#57) |

### Ratings and feedback

| ID | Requirement | Feature | Changed since the SRD |
|---|---|---|---|
| FR-13 | The system shall ask both students, after the session, to rate each other from 1 to 5 on punctuality, engagement (how well the other interviewed them, and how useful their feedback was) and preparation, and to fill in a feedback sheet with the criteria of the session's interview format and the other student's target track, with optional written feedback. The performance rating is the mean of the sheet. | 7 | «After the session» instead of «after the scheduled end», see FR-14; feedback sheet (#36); performance from the sheet instead of a number of its own (#58) |
| FR-14 | The system shall accept one rating per student per session, only from its two participants and only from the start of the session until 7 days after its scheduled end. | 7 | From the start instead of the end, because interviews often end early (25.11.) |
| FR-15 | The system shall show each student's punctuality, engagement and preparation score, the average of the ratings they received and can see themselves (FR-16), once at least three exist. | 7 | Only ratings already visible under FR-16 count |
| FR-16 | The system shall show performance ratings, the feedback sheet and written feedback only to the student they are about, and only after that student has submitted their own rating or 7 days have passed. | 7 | The second condition is new, so that nobody answers a bad rating with a bad one (review of package G); feedback sheet (#36) |
| FR-17 | The system shall show each student their upcoming bookings, past sessions and the feedback they received. | 2 | – |

### Onboarding with CV upload

| ID | Requirement | Feature | Changed since the SRD |
|---|---|---|---|
| FR-18 | The system shall let a student go through onboarding without an account and ask for the e-mail address of FR-1 only as the last step. | New | – |
| FR-19 | The system shall let a student upload one CV as a PDF file of at most 5 MB as the first onboarding step, and let them skip this step. | New | Also possible later, on the profile page |
| FR-20 | The system shall derive from the uploaded CV suggested values for the profile fields of FR-3 and show them preselected. | New | The fields follow FR-3: firms instead of numbers per tier (FR-3b), no interview formats |
| FR-21 | The system shall let the student confirm or change every suggested value and save the profile only after the student has confirmed it. | New | – |
| FR-22 | The system shall show the profile fields without preselection if no CV was uploaded, the file could not be read, the model is not available, or no value could be derived for a field. | New | «The model is not available» added |
| FR-23 | The system shall keep a confirmed profile until the confirmation link of FR-2 is used, then create the account with this profile, and delete a profile whose link was not used within 24 hours. | New, 1 | «Used» instead of «clicked», because of the password in FR-2 |
| FR-24 | The system shall let a student choose a password of at least 10 characters together with the e-mail address in the last onboarding step, log in with HSG address and password, and reset a forgotten password via a link sent to the HSG address. | New, 1 | – |
| FR-25 | The system shall not ask for time slots during onboarding and shall ask the student to publish slots (FR-4) right after the account is created. | New, 5 | – |

### Blacklist

| ID | Requirement | Feature | Changed since the SRD |
|---|---|---|---|
| FR-26 | The system shall let each student state in the rating of FR-13 that the other student did not show up, at the earliest 15 minutes after the start and only if both had agreed to the setup, record this as a no-show (2 blacklist points) for that student, and skip the other rating criteria. If both report each other, the first such case in 120 days shall give no points. | 7 | The two conditions and the mutual report (PR #12, #29). With the app's video call, a student who joined in time cannot be reported (threat model, A12) |
| FR-27 | The system shall show each student their current blacklist points, with the session and the reason (late cancellation or no-show) for each point. | 7 | – |
| FR-28 | The system shall suspend a student for 120 days as soon as they have more than three blacklist points. | 7 | 120 days instead of «one semester (four months)» (Session 2) |
| FR-29 | The system shall, while a student is suspended, not show them in search results, not let them publish slots or book, cancel their future bookings without blacklist points for anyone, and inform all affected students by e-mail, the suspended student with the end date. | 7 | «For anyone» instead of «for the other student» |
| FR-30 | The system shall reset a student's blacklist points to zero when their suspension ends or when 120 days have passed without a new point. | 7 | Points expire (PR #12) |

### Calendar integration

| ID | Requirement | Feature | Changed since the SRD |
|---|---|---|---|
| FR-31 | The system shall let a student connect up to three external calendars (Microsoft 365/Outlook, Apple/iCloud Calendar or Google Calendar) by the links of the published calendars after giving explicit consent, and remove each of them at any time, which deletes its stored link and the calendar information read from it. | New, 5 | Published links instead of a login, which would need the consent of the HSG's IT (25.11.); three instead of one (#50) |
| FR-32 | The system shall store from a connected calendar only the start and end of the busy times of the next four weeks, never the titles, participants or contents of events, and update them at least every 15 minutes. | New, 5 | «Store» instead of «read»: Google's link also contains the titles, which the app discards. With many connected calendars an update can take longer (`docs/calendar.md`) |
| FR-33 | The system shall let a student with a connected calendar set weekly availability windows, an interview format and a session duration, and then propose as slots of FR-4 all times inside these windows that do not overlap a busy time, an own slot or an own session. The student decides which of them to publish. | New, 5 | Interview format (Session 2); own slots and sessions |
| FR-34 | The system shall warn the student on the page of their slots when the connected calendar shows a busy time that overlaps a free published slot. | New, 5 | A note on the page, no e-mail (25.11.) |
| FR-35 | *Not used.* The SRD contains no FR-35 (confirmed by CS 1, 25.11.2026); the number stays free. | | |
| FR-36 | The system shall, when a slot is booked, send each student a calendar invitation by e-mail with date, time, partner's name, interview focus, meeting format and the meeting place or online link. | New, 5, 6 | Invitation instead of writing into the calendar (25.11.) |
| FR-37 | The system shall update the calendar entries of FR-36 when the setup of FR-11 or the time of the session (FR-40) changes and remove them when the booking is cancelled (FR-10, FR-12, FR-29), in both cases within 5 minutes. | New, 5 | New times (#54). If the daily mail budget is used up, the mails of automatic cancellations come later (#32) |
| FR-38 | The system shall not treat its own entries (FR-36) as busy times under FR-33 and FR-34. | New, 5 | References corrected |

### Extensions

Built after the SRD. In the code, the tests and the other documents they run under the issue or decision in the
last column; the numbers FR-39 to FR-44 were given for the reports, FR-45 continues them.

| ID | Requirement | Feature | Source and tests |
|---|---|---|---|
| FR-39 | The system shall offer, for online sessions, a video call inside the app for the two participants, open from 15 minutes before the start until 30 minutes after the scheduled end, with media servers in Germany or the Netherlands. | New, 6 | ADR-0006, #76; `tests/api/test_call.py` |
| FR-40 | The system shall let either student propose a new start time for a booked session or its cancellation, and move or cancel the session only after the other student has accepted. | New, 5 | #54, #57; `tests/api/test_session_changes.py` |
| FR-41 | The system shall let either student end a session for both, between its start and its scheduled end; from then on the session counts as past and its video call admits nobody. | New, 6 | #54; `tests/api/test_session_changes.py` |
| FR-42 | The system shall let each of the two students add up to three PDF files of at most 5 MB to a session until it is over, show them only to these two students, and delete them 7 days after the end. | New, 6 | #55; `tests/api/test_session_files.py` |
| FR-43 | The system shall let a student delete their account after entering the password again. It shall cancel their future sessions as in FR-10 and delete the profile, the calendar data, their files, and the scores and texts of the ratings they received. Blacklist points that still count shall apply again if the same address registers again. | New, 2 | #52; `tests/api/test_delete_account.py` |
| FR-44 | The system shall offer each student a private link to a calendar feed of their sessions, to which their calendar program can subscribe as an alternative to the invitations of FR-36. | New, 5 | `docs/calendar.md`; `tests/api/test_calendar_feed.py` |
| FR-45 | The system shall list for each student the partners of their past sessions, with these sessions, and let the two exchange text messages of at most 1,000 characters, at most 100 per student and 24 hours (messages deleted with a recipient's account no longer count). A session counts if it was not cancelled, is over and nobody reported a no-show. A suspended student can read but not write. Deleting an account (FR-43) deletes the messages of both. | New, 4 | #91; `tests/api/test_partners.py` |

Built as well, without a number of its own: a student who declines an invitation in their calendar gets an
e-mail that the session still takes place, and can have the entry sent again; a reply never cancels a session
(#66, `tests/api/test_calendar_replies.py`).

## Non-functional requirements

| ID | Quality | Requirement | Changed since the SRD | How it is checked |
|---|---|---|---|---|
| NFR-1 | Access control | The system shall return no content to a visitor without a confirmed login, except on a fixed list of public routes: registration, confirmation, login, logout, password reset, the lists of programmes and firms for the sign-up form, CV suggestions before the account exists (FR-19), the calendar feed with its secret link (FR-44), the webhook for replies to invitations, the background job with its own secret, the short link of the posters, health checks, and the pages of the front end. | A fixed list of routes instead of «landing, registration and login pages»: the CV upload without an account (FR-18, FR-19), the feed, the webhook and the background job came later | `tests/api/test_access_control.py`: every protected route answers 401 without a login; a second test fails if a route becomes public unnoticed |
| NFR-2 | Privacy | The system shall show performance ratings and written feedback to 0 users other than the student rated. | – | A third student calls every GET route without an id in its path; no response contains them |
| NFR-3 | Consistency | The system shall create 0 double bookings of a slot, even when several students book it at the same moment. | – | 20 simultaneous requests against Postgres: exactly one booking; a partial unique index enforces it |
| NFR-4 | Integrity | The system shall never change or delete a submitted rating on a student's request. Exception: deleting one's own account (FR-43) empties the ratings received. | The exception for a deleted account (#52) | The author and the rated student try to edit and delete a rating: refused; a test over all routes |
| NFR-5 | Data protection | The system shall store personal data only on servers in Switzerland or the EU, and the repository shall contain no real student data and no password or key. Exceptions, all in the USA: connection and usage data of the video call (Zoom, FR-39), replies to the app's mails, and mail to its contact address; Forward Email passes the last two on. | The three exceptions (ADR-0006; #48; contact address since 9.12.2026), accepted in `docs/threat-model.md` | Runbook and ADR-0004 (Azure, Poland Central); the app starts only with an EU profile and an EU region for the CV; gitleaks in the CI |
| NFR-6 | Usability | A first-time user shall register, complete a profile and book a session in under 15 minutes without help. | – | Planned: acceptance test with 5 HSG students outside the group, at least 4 in time. There is no record of it in this repository |
| NFR-7 | Performance | The system shall answer 95 % of page requests in under 2 seconds with 50 simultaneous users. | – | Load test on Azure on 17.12.2026: passed over all requests, after a fix; the login alone was slower (`docs/reviews/nfr7-nfr8-systemtest.md`) |
| NFR-8 | Timeliness | The system shall send the booking confirmation to both students within 2 minutes of the booking. | – | Measured on Azure on 17.12.2026: passed (same record) |

## In the proposal, but not in the app

- **Assigning roles** (feature 6): the students agree on the focus and the preparation, but the app does not ask
  who is the candidate and who the interviewer.
- **M&A as a track of its own** (feature 3): it fits under investment banking or «other».
- **One visible reliability score** (feature 7): the app shows three averages instead, punctuality, engagement
  and preparation (FR-15).
