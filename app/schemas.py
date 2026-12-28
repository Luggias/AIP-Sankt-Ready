"""Request and response bodies of the API (Pydantic)."""

import re
import unicodedata
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StringConstraints,
    ValidationInfo,
    field_validator,
    model_validator,
)

from app.services import linkedin, names
from app.services.email import visible_text
from app.services.security import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH
from domain import languages, programmes, universities
from domain import semester as hsg
from domain.firms import count_tiers, normalize_firm, normalize_firms
from domain.programmes import Level
from domain.ratings_blacklist import SUB_COMMENT_MAX, SUB_FEEDBACK
from domain.types import DURATIONS, Format, Gpa, Reason, Track

_LOCAL_PART = re.compile(r"^[a-z0-9._%+-]+$")

Text120 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Firm = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


def _known_language(code: str) -> str:
    """Only the codes the form offers (domain/languages.py; review of PR #19 by CS 1)."""
    if code not in languages.CODES:
        raise ValueError(f"Unknown language code: {code!r}.")
    return code


Language = Annotated[str, AfterValidator(_known_language)]  # ISO 639-1, e.g. "de"


NOT_A_UNIVERSITY = "Use the e-mail address of your university. This one is not on our list."
NOT_AN_ADDRESS = (
    "Check the part before the @: only letters without accents, digits and . _ % + - are possible."
)


def normalize_university_email(value: str) -> str:
    """FR-1 (#120): only addresses of the universities in domain/universities.py, in any
    capitalisation; stored in lower case (CHECK in DB)."""
    email = value.strip().lower()
    local = email.rpartition("@")[0]
    if universities.of_email(email) is None:
        raise ValueError(NOT_A_UNIVERSITY)
    if not _LOCAL_PART.fullmatch(local):
        raise ValueError(NOT_AN_ADDRESS)
    return email


UniversityEmail = Annotated[str, Field(max_length=254)]
Password = Annotated[str, Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH)]


# A name shows in mails to others, also in their subject, and in calendar entries: letters, spaces,
# ' ’ - and a dot at the end of a word only (#32, review of PR #35 by CS 2; app/services/names.py).
NOT_A_NAME = (
    "Use only letters, spaces and ' - in your name; a dot only at the end of a word (J. Doe)."
)
# #51: the text to the track "Other", the rule of a name with digits, "&" and "/" (names.py).
OTHER_TRACK_MAX = 40
NOT_A_TRACK_NAME = (
    "Use letters, spaces and ' - & / for the track, at most 4 digits; a dot only at the end of a"
    " word."
)
NOT_A_PROGRAMME = (  # #120, the rule of names.is_a_programme
    "Use letters, spaces and ' - & / , ( ) for the programme, at most 4 digits, and no dots within"
    " a word (BSc, not B.Sc.)."
)


class _ProfileFields(BaseModel):
    """FR-3, FR-3a, FR-3b and the optional target firms.

    The CV upload of CS 2 (FR-19, FR-20) fills exactly these fields as suggestions; see
    docs/onboarding-cv-autofill.md for the expected format of each one.
    """

    name: Text120
    programme: Text120  # a label of domain.programmes or typed (#120)
    level: Level  # #120; follows from the programme if that is one of the labels
    semester: int = Field(ge=hsg.FIRST, le=hsg.LAST)
    tracks: list[Track] = Field(min_length=1)
    languages: list[Language] = Field(min_length=1, max_length=10)
    gpa: Gpa | None = None
    # FR-3b: firms of completed internships; the tiers are derived from them, never typed in.
    internship_firms: list[Firm] = Field(default_factory=list, max_length=20)
    target_firms: list[Firm] = Field(default_factory=list, max_length=10)
    # #51: which track "Other" is ("Marketing"), shown as "Other (Marketing)"; only with "Other".
    # Checked in ProfileIn only, so a stored profile still loads if a rule gets stricter.
    other_track: str | None = Field(None, validate_default=True)
    # #51: optional, shown on the card in the search (linkedin.normalize, in ProfileIn).
    linkedin_url: str | None = None

    @field_validator("tracks", "languages")
    @classmethod
    def _unique(cls, values: list) -> list:
        return list(dict.fromkeys(values))

    @field_validator("other_track")
    @classmethod
    def _other_track(cls, value: str | None, info: ValidationInfo) -> str | None:
        """Kept only with the track "Other": who drops it loses the text (#51)."""
        return value if Track.OTHER in info.data.get("tracks", []) else None

    @field_validator("target_firms", "internship_firms")
    @classmethod
    def _normalise_firms(cls, values: list[str]) -> list[str]:
        return normalize_firms(values)


class ProfileIn(_ProfileFields):
    """What the student confirms in the onboarding (FR-21). Tier counts are not accepted."""

    model_config = ConfigDict(extra="forbid")

    level: Level | None = None  # None only on the way in, see _level_of_a_known_programme

    @field_validator("name")
    @classmethod
    def _full_name(cls, value: str) -> str:
        if len(value.split()) < 2:
            raise ValueError("Enter your full name: first and last name.")
        # NFC: "ü" typed as u and its accent is stored as the one letter, as names.py expects
        name = unicodedata.normalize("NFC", " ".join(value.split()))
        # Text120 counts before NFC, which can make a name longer ("क़" is two code points)
        if len(name) > 120:
            raise ValueError("Use at most 120 characters for your name.")
        if not names.is_a_name(name):
            raise ValueError(NOT_A_NAME)
        return name

    @field_validator("programme")
    @classmethod
    def _programme(cls, value: str) -> str:
        text = unicodedata.normalize("NFC", " ".join(value.split()))
        if len(text) > 120:  # after NFC, as for the name
            raise ValueError("Use at most 120 characters for your programme.")
        if not names.is_a_programme(text):
            raise ValueError(NOT_A_PROGRAMME)
        return text

    @model_validator(mode="after")
    def _level_of_a_known_programme(self) -> "ProfileIn":
        """What the server knows, it does not take from the client: a Master is no Bachelor. So
        the level is only needed for a typed programme, and a page opened before #120, which
        sends none, still works (it only has programmes of the list)."""
        self.level = programmes.level_of(self.programme) or self.level
        if self.level is None:
            raise ValueError("Choose your level.")
        return self

    @field_validator("other_track")
    @classmethod
    def _other_track_given(cls, value: str | None, info: ValidationInfo) -> str | None:
        """#51: with the track "Other", say which one, by the rule of names.is_a_track_name. Not in
        ProfileOut: older profiles have "Other" without the text and must still load."""
        if Track.OTHER not in info.data.get("tracks", []):
            return None
        text = unicodedata.normalize("NFC", " ".join((value or "").split()))
        if not text:
            raise ValueError("Say which other track, e.g. Marketing.")
        # after NFC, which can make a text longer ("क़" is two code points): the column holds 40
        if len(text) > OTHER_TRACK_MAX:
            raise ValueError(f"Use at most {OTHER_TRACK_MAX} characters for the track.")
        if not names.is_a_track_name(text):
            raise ValueError(NOT_A_TRACK_NAME)
        return text

    @field_validator("linkedin_url")
    @classmethod
    def _linkedin(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        link = linkedin.normalize(value)
        if link is None:
            raise ValueError(
                "Paste the link to your LinkedIn profile, e.g. https://www.linkedin.com/in/your-name."
            )
        return link


class ProfileUpdate(ProfileIn):
    """The profile page (PUT /me/profile): like the onboarding, but the semester is left out
    when the student did not change it. The stored one counts on by itself (domain.semester);
    a form opened before 1 February or 1 August would send the old number back and keep the
    profile one semester behind for good (review of #88 by CS 2)."""

    semester: int | None = Field(None, ge=hsg.FIRST, le=hsg.LAST)


class ProfileOut(_ProfileFields):
    """Profile as stored. Validated loosely, so an older profile still loads if a list changes."""

    model_config = ConfigDict(extra="ignore", from_attributes=True)

    internships_tier1: int = 0
    internships_tier2: int = 0
    internships_tier3: int = 0

    @model_validator(mode="after")
    def _tiers_from_firms(self) -> "ProfileOut":
        tiers = count_tiers(self.internship_firms)
        self.internships_tier1, self.internships_tier2, self.internships_tier3 = (
            tiers[1],
            tiers[2],
            tiers[3],
        )
        return self


class FirmOut(BaseModel):
    name: str
    aliases: list[str]
    tier: int


class ProgrammeOut(BaseModel):
    label: str
    abbreviation: str
    aliases: list[str]
    level: Level
    universities: list[str]  # short names, e.g. ["ETH", "UZH"]


class UniversityOut(BaseModel):
    name: str
    domains: list[str]


class RegisterIn(BaseModel):
    email: UniversityEmail
    password: Password
    profile: ProfileIn

    @field_validator("email")
    @classmethod
    def _universities_only(cls, value: str) -> str:
        return normalize_university_email(value)


class ConfirmIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    # The password chosen at registration (review of PR #3 by CS 2): only the person who
    # registered can turn the link into an account, not whoever owns the mailbox.
    password: str = Field(max_length=MAX_PASSWORD_LENGTH)


class DeleteAccountIn(BaseModel):
    """#52: the password again, so a session left open cannot delete the account."""

    model_config = ConfigDict(extra="forbid")

    password: str = Field(max_length=MAX_PASSWORD_LENGTH)


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=MAX_PASSWORD_LENGTH)


class ResetRequestIn(BaseModel):
    email: str = Field(max_length=254)


class ResetConfirmIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    password: Password


class MeOut(BaseModel):
    id: int
    email: str
    # #120: from the address, so not part of the profile the student edits
    university: str | None = None
    profile: ProfileOut | None
    # Brevo drops our mails to the address since then (app/services/mail_blocks.py)
    mail_blocked_at: AwareDatetime | None = None


class Accepted(BaseModel):
    status: str = "accepted"


# --- Slots, bookings, overview (package D) -----------------------------------------------

SLOT_DURATIONS = sorted({m for minutes in DURATIONS.values() for m in minutes})  # all formats
FORMAT_NAMES = {
    Format.CASE: "case study",
    Format.TECHNICAL: "technical",
    Format.FIT: "personal fit",
}


class SlotIn(BaseModel):
    """FR-4. `start` must carry a time zone; the frontend sends UTC (Europe/Zurich converted).
    Session 2: one format per slot, with a duration that fits it (domain.types.DURATIONS)."""

    model_config = ConfigDict(extra="forbid")

    start: AwareDatetime
    format: Format
    duration_minutes: int
    online: bool
    # #49: one track of the profile and some of its languages (api/slots.py checks both against
    # the profile). Left out: the profile's only track, as the form preselects it (with several
    # the slot is refused), and all of its languages.
    track: Track | None = None
    languages: list[Language] | None = Field(default=None, min_length=1, max_length=10)

    @field_validator("languages")
    @classmethod
    def _unique_languages(cls, values: list[str] | None) -> list[str] | None:
        return list(dict.fromkeys(values)) if values is not None else None

    @model_validator(mode="after")
    def _duration_fits_format(self) -> "SlotIn":
        allowed = DURATIONS[self.format]
        if self.duration_minutes not in allowed:
            *rest, last = map(str, allowed)  # "60, 90 or 120"
            minutes = f"{', '.join(rest)} or {last}" if rest else last
            raise ValueError(f"A {FORMAT_NAMES[self.format]} slot takes {minutes} minutes.")
        return self


class PersonOut(BaseModel):
    """What students see of each other next to a slot or booking (FR-6)."""

    id: int
    name: str
    programme: str
    level: Level | None = None  # #120; None only for a deleted account
    university: str = ""  # #120: its name, "" only for a deleted account
    tracks: list[str]
    languages: list[str]
    target_firms: list[str]  # what they are preparing for (optional, may be empty)
    other_track: str | None = None  # #51: shown as "Other (Marketing)"
    # FR-15: averages of punctuality, engagement and preparation; None below 3 ratings, and
    # where they are not looked up. Never performance or feedback (FR-16, NFR-2).
    scores: dict[str, float] | None = None
    ratings_count: int | None = None  # FR-15: how many ratings the scores come from
    deleted: bool = False  # #52: the account was deleted; shown as «Deleted account»


class PersonCardOut(PersonOut):
    """#51: the card of a student in the search, more than ``PersonOut`` shows in mails. Everyone
    sees GPA and the internships here (weekly of 2.12.2026); since the UI review of CS 2
    (decisions Lukas and CS 1, 8.12.2026) also the partner of a session until it ended, in the
    overview, on the session page and on one's own slots, where the name opens the card. The
    profile page says so. The internships only as counts per tier, never the firms."""

    semester: int
    gpa: Gpa | None = None
    internships_tier1: int = 0
    internships_tier2: int = 0
    internships_tier3: int = 0
    linkedin_url: str | None = None


class SlotOut(BaseModel):
    id: int
    start: datetime
    format: Format
    duration_minutes: int
    online: bool
    track: Track | None = None  # #49; None and [] only for slots published before
    languages: list[str] = Field(default_factory=list)
    booked: bool
    # only on one's own slots; the card as in the search until the session ended (review of #75)
    booked_by: PersonCardOut | PersonOut | None = None
    # FR-34: a free slot that overlaps a busy time of the connected calendar
    calendar_clash: bool = False


class SearchIn(BaseModel):
    """FR-5: what a student searches for. Track, format and language are required; the rest
    narrows the result. Sent as query parameters, so a search can be bookmarked or shared."""

    model_config = ConfigDict(extra="forbid")

    track: Track
    format: Format  # of the slots (Session 2)
    languages: list[Language] = Field(min_length=1, max_length=10)  # at least one in common
    programmes: list[Text120] = Field(default_factory=list, max_length=10)  # one of them
    semester: int | None = Field(default=None, ge=hsg.FIRST, le=hsg.LAST)  # this semester or higher
    gpa: Gpa | None = None  # this category or better
    tier: int | None = Field(default=None, ge=1, le=3)  # at least one internship in this tier
    firm: Firm | None = None  # one of the target firms

    @field_validator("programmes")
    @classmethod
    def _known_programmes(cls, values: list[str]) -> list[str]:
        if any(v not in programmes.LABELS for v in values):
            raise ValueError("Choose programmes from the list.")
        return values

    @field_validator("firm")
    @classmethod
    def _normalise_firm(cls, value: str | None) -> str | None:
        return normalize_firm(value) if value is not None else None  # "mck" -> "McKinsey"


class OwnClashOut(BaseModel):
    """The first of the searcher's times that a free slot overlaps (api/slots.py, ``clashes``)."""

    start: datetime
    end: datetime
    # The searcher's own open slot, and the only clash: booking can give it up in the same step
    # (BookingIn.replace_slot_id). None for a session or when more than one time is in the way.
    replace_slot_id: int | None = None
    booking_id: int | None = None  # a session: its page (/sessions/<id>)


class FreeSlotOut(BaseModel):
    id: int
    start: datetime
    format: Format
    duration_minutes: int
    online: bool
    track: Track | None = None  # #49, as in SlotOut
    languages: list[str] = Field(default_factory=list)
    # Idea of CS 2 (review of PR #14), like FR-34 for one's own slots: the searcher's connected
    # calendar is busy then. Only known for the next four weeks (FR-32).
    calendar_busy: bool = False
    # Wish CS 2 (10.12.2026): the searcher's own slot or session at this time, which the booking
    # would refuse; shown before clicking "Book" instead of only after it.
    own_clash: OwnClashOut | None = None


class MatchOut(BaseModel):
    """FR-6: one student who fits the search, with their free future slots, earliest first."""

    person: PersonCardOut
    slots: list[FreeSlotOut]


class SearchOut(BaseModel):
    matches: list[MatchOut]
    # More students fit than are shown (review of PR #8): the page asks to narrow the filters.
    truncated: bool = False


class BookingIn(BaseModel):
    slot_id: int
    # The searcher's own open slot at this time, deleted together with the booking (wish CS 2,
    # 10.12.2026; FreeSlotOut.own_clash). Without it, an overlap is refused as before.
    replace_slot_id: int | None = None


class BookingOut(BaseModel):
    """FR-17: one entry of the overview, from the point of view of the logged-in student."""

    id: int
    start: datetime
    format: Format
    duration_minutes: int
    track: Track | None = None  # #49, of the slot, as in SlotOut
    languages: list[str] = Field(default_factory=list)
    online: bool  # from the setup once there is one, otherwise from the slot
    # ADR-0006: the setup is the video call in Sankt Ready; the overview shows "Join" between
    # call_opens_at and call_closes_at (15 minutes before the start until 30 after the end, or
    # until one of the two ended the session, #54)
    video_call: bool = False
    call_available: bool = False  # and this student can join it (api/setup.can_join_calls)
    call_opens_at: datetime | None = None
    call_closes_at: datetime | None = None
    role: str  # "booker": I booked someone's slot; "owner": someone booked my slot
    # the card as in the search until the session ended, then the name only (review of #75 by CS 1)
    partner: PersonCardOut | PersonOut
    # FR-11: "none" (nothing saved yet), "draft" (saved without link or place, nobody agreed),
    # "you" (waiting for my agreement), "partner" (waiting for the partner's),
    # "agreed" (both agreed to the current setup)
    setup: str = "none"
    # FR-12: both must agree by then, or the session is cancelled. None once both agreed, after
    # the deadline, and for bookings made less than 24 h before the start (no deadline).
    agree_by: datetime | None = None
    # FR-13: "open" (I can rate the session now: from its start until 7 days after its end),
    # "done" (I rated it), None (not started yet, the 7 days are over, or the partner deleted their
    # account and no no-show can be reported either, #52)
    rating: str | None = None
    # FR-13: until when "open" lasts (the planned end plus the 7 days); None when not "open"
    rate_until: datetime | None = None
    # FR-26 in the form: a no-show can be reported from then on; None if never (no setup both
    # agreed to, a video call that could not run, the partner joined it in time, or the session was
    # ended before; ratings.no_show_refusal)
    no_show_from: datetime | None = None
    # A12: why a no-show cannot be reported, the rating route's message; None when it can
    no_show_refusal: str | None = None
    # FR-17: the partner's rating of me for this session, once revealed (see ratings_received)
    received: "ReceivedRatingOut | None" = None
    # #55: how many PDFs the partner put to the session, for a small mark in the overview
    partner_files: int = 0
    # #54: the open proposal to move or cancel, as on the session page, so the overview says who
    # has to answer it (feedback of Lukas, 8.12.2026)
    proposal: "ProposalOut | None" = None


Text200 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Text500 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
Text2000 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


# A link in a text (the place of a session in person, review of PR #35 by CS 2): "://", "www.",
# and a dot with a letter right after it, like in a domain ("sankt-ready-login.ch", second round;
# calendars make those clickable too). Also the full stops of other scripts that browsers read as
# a dot, and an IP address (third round). So "St.Gallen" needs a space after the dot; "J. Doe",
# "Room 09.110" pass. Checked with looks_like_link, on the text as it is shown.
LINKISH = re.compile(
    r"://|\bwww\.|\w[.\u3002\uff0e\uff61][^\W\d_]|\b\d{1,3}(?:\.\d{1,3}){3}\b", re.IGNORECASE
)


# Abbreviations of single letters, "z.B.", "e.g.", "u.a." (fourth review of PR #35 by CS 2): no
# domain ends in a label of one letter, so they are taken out before LINKISH. Not when a letter
# follows the last dot ("z.B.com" stays a link).
ABBREVIATION = re.compile(r"\b[^\W\d_]\.(?:[^\W\d_]\.)+(?!\w)")


def looks_like_link(text: str) -> bool:
    """LINKISH in the text as mails and calendars show it (third review of PR #35 by CS 2):
    without the characters visible_text drops there, which hid the dot from the check
    ("login.<zero-width space>ch" showed as "login.ch"), and in NFKC, which turns the dots that
    only look like one into "." (U+2024 and U+FE52 in "login<dot>ch"). Then without combining
    marks, which hid the letter after the dot ("login.<acute>ch", fourth review), and without
    abbreviations (ABBREVIATION)."""
    shown = unicodedata.normalize("NFKC", visible_text(text))
    shown = "".join(c for c in shown if not unicodedata.category(c).startswith("M"))
    return LINKISH.search(ABBREVIATION.sub(" ", shown)) is not None


# "2.OG" stays refused: "2.ch" could be a domain (fourth review of PR #35 by CS 2)
PLACE_WITH_LINK = (
    "Write the place without a link, and with a space after a dot (St. Gallen, 2. OG)."
)


class SetupIn(BaseModel):
    """FR-11: what the two students agree on for one session."""

    model_config = ConfigDict(extra="forbid")

    focus: Text200 = ""  # e.g. "market sizing case, then fit questions"
    online: bool
    location: Text500 = ""  # online: the meeting link; in person: the place
    # ADR-0006: online in the app's own video call, then without a link.
    video_call: bool = False
    preparation: Text2000 = ""  # what each prepares, e.g. a case to bring

    @model_validator(mode="after")
    def _link_is_a_link(self) -> "SetupIn":
        if self.video_call and not self.online:
            raise ValueError("The video call is for online sessions.")
        if self.video_call and self.location:
            raise ValueError("Choose the video call or a meeting link, not both.")
        # Only https links: the page shows the link as a link, so "javascript:..." must not pass.
        if self.online and self.location and not re.fullmatch(r"https://\S+", self.location):
            raise ValueError("Paste the meeting link, starting with https://.")
        # In person, the place is text: calendars show it as the place of the entry and make a
        # link in it clickable, where it could pose as one of the app (review of PR #35 by CS 2).
        if not self.online and looks_like_link(self.location):
            raise ValueError(PLACE_WITH_LINK)
        return self


class ProposalIn(BaseModel):
    """#54: propose a new start (``time``, with ``start``) or to cancel (``cancel``)."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["time", "cancel"]
    start: AwareDatetime | None = None


class ProposalOut(BaseModel):
    """#54: the open proposal of a session, as one of the two sees it."""

    kind: Literal["time", "cancel"]
    start: datetime | None  # the new start, for ``time``
    by_me: bool
    created_at: datetime  # send back when accepting or declining (like the setup's version)
    expires_at: datetime  # the earlier of the current and the new start
    # ``cancel``: the points of the one who proposed it, fixed when it was proposed (approval of
    # #61 by CS 2, setup.agreed_cancel_points)
    points: int = 0


class ProposalAnswerIn(BaseModel):
    """#54: accept exactly the proposal the student saw."""

    model_config = ConfigDict(extra="forbid")  # like ProposalIn (review of #61 by CS 2)

    created_at: AwareDatetime


class SetupProposalOut(BaseModel):
    """A12: a change to the frozen setup that waits for the partner (setup.py), as one of the two
    sees it. The agreed setup applies until the partner accepts it."""

    focus: str
    online: bool
    location: str
    video_call: bool
    preparation: str
    by_me: bool
    created_at: datetime  # send back when accepting or declining


class SetupOut(BaseModel):
    booking_id: int
    start: datetime
    format: Format
    duration_minutes: int
    track: Track | None = None  # #49, of the slot, as in SlotOut
    languages: list[str] = Field(default_factory=list)
    role: str
    # the card as in the search until the session ended, then the name only (review of #75 by CS 1)
    partner: PersonCardOut | PersonOut
    # Only the two students of a session see each other's address: for the Teams invitation.
    partner_email: str | None  # None: the partner deleted the account (#52)
    # The saved link is a Teams meeting (app/api/setup.py has_teams_meeting).
    teams_meeting: bool
    proposed: bool  # someone saved a setup; before that the fields are only defaults
    version: (
        datetime | None
    )  # send back when agreeing, so nobody agrees to a setup they did not see
    focus: str
    online: bool
    location: str
    preparation: str
    # ADR-0006: the video call in the app. `video_call_available`: the server has Zoom keys, so the
    # form offers it. The call opens and closes at these times (closed when the session was ended
    # early, #54); the notice on what Zoom receives is asked once per student.
    video_call: bool
    video_call_available: bool
    # the video call, and this student can join it: Zoom keys, no suspension (can_join_calls)
    call_available: bool
    call_opens_at: datetime
    call_closes_at: datetime
    call_notice_accepted: bool
    agreed_by_me: bool
    agreed_by_partner: bool
    agree_by: datetime | None  # FR-12, as in BookingOut
    editable: bool  # until the session starts
    free_cancel_until: datetime | None  # FR-10: until then free; None once it gives a point
    proposal: ProposalOut | None = None  # #54: the open proposal, if any
    # #54: the blacklist points of a cancellation both agree to, now, for the one who proposed
    # it (BWL 2's rule, 0 so far); the page says them (review of #61 by CS 2)
    agreed_cancel_points: int = 0
    ended_at: datetime | None = None  # #54: one of the two ended the session early
    # and who: "me" or "partner"; None while it runs, or if that account is gone (review of #61)
    ended_by: Literal["me", "partner"] | None = None
    # #66: this student declined the invitation in their calendar; the page offers to send it again
    entry_declined: bool = False
    # A12: both agreed and the session starts within 24 h; a change becomes a proposal
    setup_frozen: bool = False
    setup_proposal: SetupProposalOut | None = None  # A12: the open change to the frozen setup


class AcceptOut(BaseModel):
    """#54: an accepted proposal moved the session (``setup``: its page again) or cancelled it."""

    cancelled: bool
    setup: SetupOut | None = None


class CancelOut(BaseModel):
    """FR-10: the points the student who cancelled received (0 or 1)."""

    points: int


MAX_FEEDBACK = 2000  # characters of written feedback (FR-16)


# FR-13: at most as many criteria as the longest list of the feedback sheet (8 for a case)
MAX_SUB_POINTS = max(len(keys) for tracks in SUB_FEEDBACK.values() for keys in tracks.values())


class SubPoint(BaseModel):
    """FR-13: one criterion of the feedback sheet, a score 1-5 and/or a comment. Both optional
    here; BWL 3's validate_sub_feedback checks the range, the characters and that one is given.
    Strict ints, so True or "5" are not read as scores."""

    model_config = ConfigDict(extra="forbid")

    score: StrictInt | None = None
    comment: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=SUB_COMMENT_MAX)] | None
    ) = None

    @field_validator("comment", mode="before")
    @classmethod
    def _one_line_break(cls, text):
        # a Windows line break counts and is stored as one, before the length is checked (#42).
        # All CRs before a LF at once: a second pass in the module then changes nothing, so what
        # is stored is what was checked ("\r\r\n" would otherwise be stored as "\r\n").
        return re.sub(r"\r+\n", "\n", text) if isinstance(text, str) else text

    @field_validator("comment")
    @classmethod
    def _no_empty(cls, text: str | None) -> str | None:
        return text or None  # only blanks is no comment (stripped first)


class RatingIn(BaseModel):
    """FR-13, FR-26: three scores 1-5, the feedback sheet and feedback, or a no-show without
    either. The range is checked by BWL 3's validate_rating, so its messages reach the student;
    strict ints only, so True or "5" are not read as numbers. Who is rated follows from the
    booking, the performance from the sheet (#53: performance_of); both are refused as fields."""

    model_config = ConfigDict(extra="forbid")

    no_show: bool = False
    punctuality: StrictInt | None = None
    engagement: StrictInt | None = None
    preparation: StrictInt | None = None
    feedback: Annotated[str, StringConstraints(strip_whitespace=True, max_length=MAX_FEEDBACK)] = ""
    # FR-13: the feedback sheet. The partner's target track it is for (none for personal fit)
    # and per criterion of the session's format and that track a score and/or a comment
    # (ratings_blacklist.SUB_FEEDBACK), checked by rules.sub_feedback_errors. Without a no-show
    # at least one criterion has a score: the performance is their mean (#53, issue #58).
    track: Track | None = None
    sub_feedback: Annotated[
        dict[Annotated[str, StringConstraints(max_length=30)], SubPoint],
        Field(max_length=MAX_SUB_POINTS),
    ] = {}


class RatingOut(BaseModel):
    booking_id: int
    no_show: bool


Scores = dict[str, float]  # FR-15: punctuality, engagement, preparation (averages)


class SubPointOut(BaseModel):
    """FR-13: a stored criterion as it is, without the limits of the request: a later change of
    BWL 3's limits must not make older ratings unreadable (independent review of #39)."""

    score: int | None = None
    comment: str | None = None


class CriterionOut(BaseModel):
    label: str
    low: str  # what a 1 looks like
    mid: str  # a 3
    high: str  # a 5


class SubSheetOut(BaseModel):
    """FR-13: the feedback sheet as BWL 3's module has it, for the rating page and the ratings
    received, so the criteria are written down only once (domain/ratings_blacklist.py)."""

    scale: dict[int, str]  # what 1, 3 and 5 mean
    comment_max: int
    general: list[str]  # the general impression, last in every list
    criteria: dict[str, CriterionOut]
    sheets: dict[Format, dict[Track, list[str]]]  # per format and track, in order


class ReceivedRatingOut(BaseModel):
    """FR-16: one rating the student received, with everything in it. Only the rated student
    gets these; the rater is not named [assumption CS 2], the session is."""

    session_start: datetime
    format: Format
    submitted_at: datetime
    no_show: bool
    punctuality: int | None
    engagement: int | None
    preparation: int | None
    performance: float | None  # FR-16: private; #53: one decimal, old ratings whole numbers
    feedback: str  # FR-16: private
    track: Track | None = None  # FR-13: private, like performance; none for personal fit
    sub_feedback: dict[str, SubPointOut] = {}


class SessionKindOut(BaseModel):
    """#53: a kind of session, a format with a track, as the filters of «Book a slot» have it."""

    format: Format
    track: Track


class CriterionStatOut(BaseModel):
    """#53: one criterion of the feedback sheet over all ratings received (revealed ones only)."""

    key: str  # SUB_CRITERIA of BWL 3; label and anchors come from /ratings/criteria
    mean: float  # of the scores given, not rounded
    count: int  # scores given; comments alone do not count


class FocusOut(CriterionStatOut):
    """#53: one of the weakest criteria, with the newest comments on it."""

    comments: list[str]  # newest session first, at most rules.FOCUS_COMMENTS
    tip: str | None  # how to practise it (services/practice_tips.py, CS 2)
    # the sessions whose sheet has it, for the hint in «Book a slot» (format and track: review of
    # #70 by CS 1, a rating takes the session's track)
    sessions: list[SessionKindOut]


class ReceivedOut(BaseModel):
    scores: Scores | None  # FR-15: what others see; None below 3 ratings with scores
    ratings: list[ReceivedRatingOut]  # newest session first
    # #53: per criterion of the sheet, the best mean first; and what to work on (fixed rules,
    # no LLM): the two weakest with at least rules.FOCUS_MIN_SCORES scores, the weakest first
    criteria: list[CriterionStatOut] = []
    focus: list[FocusOut] = []
    # a criterion has the scores to be one: an empty ``focus`` then means all of them are good
    focus_possible: bool = False


class PointOut(BaseModel):
    """FR-27: one blacklist point with its session."""

    at: datetime  # late cancellation: when cancelled; no-show: the start of the session
    reason: Reason
    points: int  # 1 for a late cancellation, 2 for a no-show (domain.types.POINTS)
    # What it added when it came (status() of BWL 3): 0 for the free mutual no-show (option D)
    # and for a point during a suspension; otherwise ``points``
    counted: int
    # Why ``counted`` is 0: "suspension" (came during one) or "free_mutual" (the student's own
    # free mutual no-show in 120 days); None when it counted
    not_counted_because: str | None
    mutual: bool  # no-show reported by both; only the first in 120 days is free (option D)
    session_start: datetime
    format: Format
    partner: str  # the other student's name


class PointRulesOut(BaseModel):
    """#53: how points work, from the domain modules, so the blacklist page copies no number."""

    points: dict[Reason, int]  # FR-10, FR-26: 1 for a late cancellation, 2 for a no-show
    late_cancellation_hours: int  # FR-10: a cancellation less than this before the start
    max_points: int  # FR-28: suspended with more than this
    suspension_days: int  # FR-28
    expiry_days: int  # FR-30: points expire this long after the last new one
    mutual_free_days: int  # option D: one free mutual no-show in this many days
    no_show_report_days: int  # FR-14: a no-show can be reported until this long after the end
    no_show_after_minutes: int  # FR-26: a no-show can be reported from this long after the start


class BlacklistOut(BaseModel):
    """FR-27, FR-28: the current points (after FR-30 expiry), the end of a suspension, and every
    point received, newest first."""

    points: int
    suspended_until: datetime | None
    # BWL 3: a no-show can be reported until 7 days after a session and is dated at its start,
    # so the points may still change until then.
    provisional_until: datetime | None
    history: list[PointOut]
    rules: PointRulesOut


class AgreeIn(BaseModel):
    version: AwareDatetime


class CallTokenIn(BaseModel):
    """ADR-0006: True once the student accepted the notice on what Zoom receives (NFR-5)."""

    accept_notice: bool = False


class CallCheckOut(BaseModel):
    """The preview of the call page may join (call.call_check): no token, no join (A12)."""

    name: str  # shown in the preview and the call: the first name only


class CallTokenOut(CallCheckOut):
    token: str  # signed JWT for the Zoom Video SDK, valid 30 minutes
    topic: str  # the Zoom session to join


class SessionFileOut(BaseModel):
    """#55: one PDF of a session, without its content (GET /bookings/{id}/files/{file_id})."""

    id: int
    name: str
    size: int
    mine: bool  # uploaded by me; only my own files can be deleted
    uploaded_at: datetime


class SessionFilesOut(BaseModel):
    files: list[SessionFileOut]
    uploads_open: bool  # until the session is over (also ended early, #54)
    max_files: int  # per student: each of the two has their own places
    max_bytes: int


class OverviewOut(BaseModel):
    upcoming: list[BookingOut]
    past: list[BookingOut]
    points: int = 0  # FR-27: current blacklist points, for a notice with a link to the page
    suspended_until: datetime | None = None  # FR-28


BookingOut.model_rebuild()  # BookingOut.received refers to ReceivedRatingOut, defined later
