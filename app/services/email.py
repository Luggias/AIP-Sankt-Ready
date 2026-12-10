"""Sending e-mails behind one interface (CS 1); templates and wording are refined by CS 2.

Backends (``MAIL_BACKEND``):
- ``console``: print the mail to the log (default, nothing leaves the machine)
- ``smtp``: SMTP, locally to Mailpit (http://localhost:8025); with ``SMTP_USER``/``SMTP_PASSWORD``
  and STARTTLS also Brevo's SMTP relay (smtp-relay.brevo.com:587)
- ``brevo``: Brevo HTTP API in production (key only as a secret, NFR-5)

Calendar invitations (FR-36, FR-37): a mail can carry an iCalendar part. Over SMTP it goes out the
way Outlook and Exchange recognise as a meeting request (``multipart/alternative`` with
``text/calendar; method=REQUEST|CANCEL``), so they put it into the calendar themselves. The Brevo
HTTP API cannot shape the MIME parts; there it goes as an ``invite.ics`` attachment, which Gmail
and Apple Mail read as an invitation, while Outlook only shows the file.

Test mail with the configured backend (e.g. Brevo, with the key in your local .env):

    uv run python -m app.services.email firstname.lastname@student.unisg.ch
"""

import base64
import html
import logging
import smtplib
import ssl
import textwrap
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from email.message import EmailMessage
from email.utils import formataddr
from functools import lru_cache, partial
from typing import Protocol

import httpx

from app.config import Settings, get_settings
from app.services import names, video_call
from domain.zones import ZURICH

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class CalendarPart:
    """An iCalendar invitation (iMIP, RFC 6047); ``method`` is the METHOD inside ``ics``."""

    method: str  # REQUEST or CANCEL
    ics: str


@dataclass(frozen=True)
class Mail:
    to: str
    subject: str
    text: str
    calendar: CalendarPart | None = None


ENTRY_LEFT = (
    "This e-mail could not remove the session from your calendar: please delete\n"
    "the entry yourself."
)


def without_entry(mail: Mail) -> Mail:
    """A cancellation without its calendar part, over the cap for removals (session_mail.py,
    jobs._system_mail). The entry it would have removed stays in the calendar for good, so the
    mail says so, before the signature (#32)."""
    signature = "\n\nSankt Ready"
    head, found, _ = mail.text.rpartition(signature)
    text = f"{head}\n\n{ENTRY_LEFT}{signature}" if found else f"{mail.text}\n\n{ENTRY_LEFT}"
    return replace(mail, calendar=None, text=text)


class EmailSender(Protocol):
    def send(self, mail: Mail) -> None: ...


class ConsoleSender:
    def send(self, mail: Mail) -> None:
        invitation = f" (calendar {mail.calendar.method})" if mail.calendar else ""
        log.warning("E-mail to %s: %s%s\n%s", mail.to, mail.subject, invitation, mail.text)


def mime_message(sender: str, mail: Mail, reply_to: str = "") -> EmailMessage:
    """The mail as MIME. An invitation becomes the second alternative ``text/calendar`` with the
    ``method`` parameter and no Content-Disposition, which is what Outlook needs to read it as a
    meeting request instead of a file (calendar spike, CS 1). Name and Reply-To as over the Brevo
    API, so switching to the SMTP relay does not send replies to noreply."""
    message = EmailMessage()
    message["From"] = formataddr(("Sankt Ready", sender))
    message["To"] = mail.to
    if reply_to:
        message["Reply-To"] = reply_to
    message["Subject"] = mail.subject
    message.set_content(mail.text)
    if mail.calendar:
        message.add_alternative(mail.calendar.ics, subtype="calendar")
        part = message.get_payload()[-1]
        part.set_param("method", mail.calendar.method)
    return message


@dataclass
class SmtpSender:
    host: str
    port: int
    sender: str
    user: str = ""
    password: str = ""
    starttls: bool = False
    reply_to: str = ""

    def send(self, mail: Mail) -> None:
        with smtplib.SMTP(self.host, self.port, timeout=10) as smtp:
            if self.starttls:
                # With a context, so the certificate and the host name are checked; without one,
                # smtplib checks neither, and the login below would go to whoever sits in between
                # (review of PR #14 by CS 2).
                smtp.starttls(context=ssl.create_default_context())
            if self.user:
                smtp.login(self.user, self.password)
            smtp.send_message(mime_message(self.sender, mail, self.reply_to))


def html_body(text: str) -> str:
    """The plain text as HTML: escaped, so a name with "<" stays text, with its line breaks and
    the indentation of quoted text. Breaks as <br> and leading spaces as &nbsp;, as the Gmail app
    ignores white-space with other accounts (code review, review of #84 by CS 1); pre-wrap only
    keeps runs of spaces within a line where the style counts. Each break replaced, not followed
    by one, or pre-wrap would show it twice. No links of our own; mail programs make addresses
    clickable themselves."""
    lines = []
    for line in html.escape(text).split("\n"):
        rest = line.lstrip(" ")
        lines.append("&nbsp;" * (len(line) - len(rest)) + rest)
    body = "<br>".join(lines)
    return (
        f'<!DOCTYPE html><html><body><div style="white-space:pre-wrap">{body}</div></body></html>'
    )


@dataclass
class BrevoSender:
    api_key: str
    sender: str
    reply_to: str = ""

    def send(self, mail: Mail) -> None:
        body: dict = {
            "sender": {"name": "Sankt Ready", "email": self.sender},
            "to": [{"email": mail.to}],
            "subject": mail.subject,
            "textContent": mail.text,
            # With text alone Brevo makes the mail HTML only, with its open-tracking pixel first,
            # and Apple Calendar shows that pixel as "[https://…sendibt3.com/tr/op/…]" above the
            # text in the notes of the entry (10.12.2026). With an HTML part of our own the pixel
            # goes there and the text part stays as written. Brevo lets only Enterprise accounts
            # leave the pixel out (removeTrackingPixel).
            "htmlContent": html_body(mail.text),
        }
        if self.reply_to:
            body["replyTo"] = {"email": self.reply_to}
        if mail.calendar:
            content = base64.b64encode(mail.calendar.ics.encode()).decode()
            body["attachment"] = [{"name": "invite.ics", "content": content}]
        response = httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": self.api_key, "accept": "application/json"},
            json=body,
            timeout=10,
        )
        if response.is_error:
            # Brevo explains the reason (unverified sender, quota, ...); the key is not in it.
            log.error("Brevo answered %s: %s", response.status_code, response.text[:500])
        response.raise_for_status()


def make_sender(settings: Settings) -> EmailSender:
    match settings.mail_backend:
        case "smtp":
            return SmtpSender(
                settings.smtp_host,
                settings.smtp_port,
                settings.mail_from,
                settings.smtp_user,
                settings.smtp_password,
                settings.smtp_starttls,
                settings.mail_reply_to,
            )
        case "brevo":
            return BrevoSender(settings.brevo_api_key, settings.mail_from, settings.mail_reply_to)
        case _:
            return ConsoleSender()


@lru_cache
def get_email_sender() -> EmailSender:
    """FastAPI dependency; tests override it with a sender that collects the mails."""
    return make_sender(get_settings())


# --- Templates (plain text; CS 2 may replace them with nicer ones) -------------------------


def confirmation_mail(to: str, link: str) -> Mail:
    return Mail(
        to=to,
        subject="Confirm your Sankt Ready account",
        text=(
            "Hello,\n\n"
            "please confirm your e-mail address to create your Sankt Ready account.\n"
            "Open the link and enter the password you chose when you signed up:\n\n"
            f"{link}\n\n"
            "The link is valid for 24 hours.\n\n"
            "Not you? Ignore this e-mail, nothing will be created. The details are deleted\n"
            "automatically after 24 hours.\n\n"
            "Sankt Ready"
        ),
    )


def already_registered_mail(to: str, login_link: str, reset_link: str) -> Mail:
    return Mail(
        to=to,
        subject="You already have a Sankt Ready account",
        text=(
            "Hello,\n\n"
            "someone tried to create a Sankt Ready account with this address,\n"
            "but it already has one.\n\n"
            f"Log in: {login_link}\n"
            f"Forgot your password? {reset_link}\n\n"
            "If this was not you, you can ignore this e-mail.\n\n"
            "Sankt Ready"
        ),
    )


def password_reset_mail(to: str, link: str) -> Mail:
    return Mail(
        to=to,
        subject="Reset your Sankt Ready password",
        text=(
            "Hello,\n\n"
            "use this link to choose a new password:\n\n"
            f"{link}\n\n"
            "The link is valid for 1 hour and works once. If you did not ask for it,\n"
            "you can ignore this e-mail; your password stays the same.\n\n"
            "Sankt Ready"
        ),
    )


def _when(start: datetime) -> str:
    """E-mails show Zurich time (domain/types.py), e.g. "Tue 1 Dec 2026, 14:00"."""
    local = start.astimezone(ZURICH)
    return f"{local:%a} {local.day} {local:%b %Y, %H:%M}"


def setup_reminder_mail(to: str, partner: str, start: datetime, link: str) -> Mail:
    """FR-12: 48 h before the start, the setup is not agreed by both yet."""
    partner = visible_name(partner)  # only visible characters (package H, #32)
    return Mail(
        to=to,
        subject="Agree on the setup of your mock interview",
        text=(
            "Hello,\n\n"
            f"your session with {partner} on {_when(start)} (Zurich time) has no setup\n"
            "that both of you agreed to yet. Please check it and agree, or change it:\n\n"
            f"{link}\n\n"
            "If you both have not agreed 24 hours before the start, the session is\n"
            "cancelled automatically, without points for anyone.\n\n"
            "Sankt Ready"
        ),
    )


def setup_cancelled_mail(
    to: str, partner: str, start: datetime, calendar: CalendarPart | None = None
) -> Mail:
    """FR-12: 24 h before the start, the setup was still not agreed by both."""
    partner = visible_name(partner)  # only visible characters (package H, #32)
    return Mail(
        calendar=calendar,
        to=to,
        subject="Your mock interview was cancelled",
        text=(
            "Hello,\n\n"
            f"your session with {partner} on {_when(start)} (Zurich time) was cancelled,\n"
            "because you did not both agree on the setup 24 hours before the start.\n"
            "Nobody gets points for this.\n\n"
            "You can book or publish a new slot at any time.\n\n"
            "Sankt Ready"
        ),
    )


FORMAT_NAMES = {
    "case_study": "case study",
    "technical": "technical",
    "personal_fit": "personal fit",
}


@dataclass(frozen=True)
class SessionPlan:
    """What the reminder of FR-9 says about the session. ``agreed``: both agreed to the current
    setup (FR-12). Only then is the place or link in the mail: nobody is sent a link that the
    other has not seen and accepted."""

    format: str
    minutes: int
    agreed: bool
    online: bool = True
    video_call: bool = False
    location: str = ""
    focus: str = ""
    preparation: str = ""


# Characters that show nothing, beyond the categories Cc and Cf: Hangul fillers and the blank
# Braille pattern (independent reviews of package H, second round).
_BLANK = {"\u115f", "\u1160", "\u3164", "\uffa0", "\u2800"}
QUOTE_WIDTH = 72


def visible_text(line: str) -> str:
    """One line of user text as it is shown: no control, bidi or blank characters, at most two
    combining marks in a row (no text that spills over its neighbours), and every run of spaces,
    also non-breaking ones, as one space (no padding that pushes text onto a line of its own)."""
    kept, marks = [], 0
    for c in line:
        category = unicodedata.category(c)
        if category in ("Cc", "Cf") or c in _BLANK:
            continue
        marks = marks + 1 if category in ("Mn", "Me") else 0
        if marks <= 2:
            kept.append(c)
    return " ".join("".join(kept).split())


def quoted(text: str, one_line: bool = False) -> str:
    """User text in a mail, marked as such (security review of package H): every line behind "> ",
    so it cannot pose as a line of Sankt Ready (a fake "Session page:" link). Long lines with
    spaces are wrapped here, each part behind "> ", so a mail app that wraps them does not start
    a line without it (second round). A single word longer than a line (a link) stays whole
    (review of #31); if a mail app wraps it, the rest has no "> ", but without spaces it cannot
    pose as a line like "Session page: …". ``one_line`` joins the lines first (focus, place)."""
    lines = [" ".join(text.split())] if one_line else text.splitlines()
    out = []
    for line in lines:
        # A link (no spaces) stays whole on its line, or mail apps link only its first part
        # (review of #31 by CS 1); text with spaces is still wrapped.
        parts = textwrap.wrap(
            visible_text(line), QUOTE_WIDTH - 2, break_long_words=False, break_on_hyphens=False
        )
        out += [f"> {part}" for part in parts] or [">"]
    return "\n".join(out)


def visible_name(name: str) -> str:
    """A student's name in a mail: one line, only visible characters (second round of the
    reviews of package H). A name from before the rule of the profile that breaks it (a link,
    full-width letters, …) shows as "your partner" (names.py, review of PR #35 by CS 2)."""
    shown = unicodedata.normalize("NFC", visible_text(name)[:120])
    return shown if shown and names.is_a_name(shown) else "your partner"


def _setup_block(plan: SessionPlan) -> str:
    """FR-9: what both agreed to, after the links of Sankt Ready. Only an agreed setup (FR-12)."""
    if not plan.agreed:
        return (
            "The setup is not agreed by both of you yet: agree on it, or change it, on the\n"
            "session page.\n"
        )
    if plan.video_call:
        where = (
            "Online, in the video call of Sankt Ready. Join it from the session page; it\n"
            f"opens {video_call.OPENS_MINUTES} minutes before the start.\n"
        )
    else:
        where = ("Online, link:" if plan.online else "In person, place:") + "\n"
        place = quoted(plan.location, one_line=True) if visible_text(plan.location) else "> -"
        where += place + "\n"
    parts = ["The setup you both agreed to, as written by you and your partner:\n", where]
    if plan.focus:
        parts.append("Focus:\n" + quoted(plan.focus, one_line=True) + "\n")
    if plan.preparation:
        parts.append("Preparation:\n" + quoted(plan.preparation) + "\n")
    return "".join(parts)


# With package G a no-show can only be reported for a setup both agreed to.
NO_SHOW_LINE = "Not coming without cancelling can be reported as a no-show: 2 points.\n"


def session_reminder_mail(
    to: str, partner: str, start: datetime, plan: SessionPlan, link: str
) -> Mail:
    """FR-9: within the 24 h before the start, to each of the two. A booking made less than 24 h
    before the start gets none (package H, decided 30.11.2026): it relies on the booking mail of
    FR-8, which comes with CS 1's #14. Cancelling now always costs a point (FR-10), so the mail
    says so plainly, as the session page does."""
    kind = FORMAT_NAMES.get(plan.format, plan.format)
    return Mail(
        to=to,
        subject=f"Reminder: your mock interview on {_when(start)}",
        text=(
            "Hello,\n\n"
            f"your {plan.minutes}-minute {kind} session starts on {_when(start)}\n"
            "(Zurich time).\n\n"
            f"Session page: {link}\n"
            f"Your partner: {visible_name(partner)}\n\n"
            f"{_setup_block(plan)}\n"
            "If you cannot come, cancel on the session page, so that your partner knows.\n"
            "It starts in less than 24 hours, so cancelling now gives you 1 blacklist point.\n"
            f"{NO_SHOW_LINE if plan.agreed else ''}\n"
            "Sankt Ready"
        ),
    )


# Outlook offers to accept or decline and sends the answer to noreply, where nobody reads it;
# declining changes nothing in the app (CS 2, 2.12.2026). But Outlook removes a declined entry from
# the calendar, without asking, into "Deleted items" (tested by CS 2 in Outlook for Mac, 3.12.2026;
# review of #47 by CS 1): the session stays, without entry and reminder. "In Outlook": only there
# tested; most HSG students use it (decision Lukas, 3.12.2026). Google and Apple not tested. The
# same sentence in the calendar entry (calendar.py) and in the text of every mail with an
# invitation or update: Outlook shows the text rather than the entry.
NO_ANSWER = (
    "No need to answer the calendar invitation. In Outlook, declining it removes the entry and "
    "its reminder but does not cancel the session; cancel it on Sankt Ready."
)

# Sankt Ready cannot remove a Teams meeting from a calendar (no Graph rights, calendar spike).
TEAMS_MEETING_STAYS = (
    "The Teams meeting for this session stays in your calendar. If you created it, cancel it in "
    "Teams, so it disappears for both of you; otherwise remove it from your calendar.\n"
)


@dataclass(frozen=True)
class CancelledSession:
    """One session in the mail to a suspended student (FR-29)."""

    partner: str
    start: datetime
    entry: bool  # it came to the student's calendar as an invitation by e-mail


def suspended_cancelled_mail(
    to: str, sessions: list[CancelledSession], until: datetime, calendar: CalendarPart | None = None
) -> Mail:
    """FR-29: to the suspended student, once per tick with every session cancelled in it, and the
    end of the suspension (#32: one per session were up to 300 mails in one tick). ``calendar``:
    removes the entry of the one session (FR-37). A mail can remove one entry only, so with several
    sessions the entries of invitations by e-mail are to be deleted by hand, and only those are
    marked (review of PR #35 by CS 2): the feed drops the other sessions by itself."""
    several = len(sessions) > 1
    by_hand = calendar is None and any(s.entry for s in sessions)
    mark = by_hand and several  # with one session, the note below says it
    lines = "".join(
        f"- {_when(s.start)} (Zurich time), with {visible_name(s.partner)}"
        f"{' *' if mark and s.entry else ''}\n"
        for s in sessions
    )
    left = ""
    if mark:
        left = (
            "\n* Came as an invitation by e-mail: please delete it from your calendar yourself;\n"
            "this e-mail cannot remove it.\n"
        )
    elif by_hand:
        left = (
            "\nPlease delete this session from your calendar yourself; this e-mail cannot\n"
            "remove the entry of the invitation.\n"
        )
    subject = (
        "Your mock interviews were cancelled" if several else "Your mock interview was cancelled"
    )
    return Mail(
        to=to,
        calendar=calendar,
        subject=subject,
        text=(
            "Hello,\n\n"
            f"your account is suspended until {_when(until)} (Zurich time). Until then you cannot\n"
            f"book or publish slots, so {'these sessions were' if several else 'this session was'} "
            "cancelled:\n\n"
            f"{lines}{left}\n"
            "Sankt Ready"
        ),
    )


def suspension_lifted_mail(to: str, blacklist_link: str) -> Mail:
    """FR-27: the suspension is over, once per suspension (jobs.suspension_lifted)."""
    return Mail(
        to=to,
        subject="Your suspension has ended",
        text=(
            "Hello,\n\n"
            "your suspension has ended. You can book and publish slots again.\n\n"
            f"Your points: {blacklist_link}\n\n"
            "Sankt Ready"
        ),
    )


def partner_suspended_mail(
    to: str,
    partner: str,
    start: datetime,
    slot_open: bool,
    teams: bool = False,
    calendar: CalendarPart | None = None,
) -> Mail:
    """FR-29: to the other student. It does not say why: a suspension is nobody else's business,
    only that the session does not take place and gives no points. ``slot_open``: the mail goes
    to the owner of the slot, which can be booked again."""
    partner = visible_name(partner)  # only visible characters (package H, #32)
    after = (
        "Your slot is open again, so someone else can book it.\n"
        if slot_open
        else "You can book another slot at any time.\n"
    )
    if teams:
        after += TEAMS_MEETING_STAYS
    return Mail(
        to=to,
        calendar=calendar,
        subject="Your mock interview was cancelled",
        text=(
            "Hello,\n\n"
            f"your session with {partner} on {_when(start)} (Zurich time) was cancelled,\n"
            f"because {partner} can no longer take part. Nobody gets points for this.\n"
            f"{after}\n"
            "Sankt Ready"
        ),
    )


def booking_cancelled_mail(
    to: str,
    partner: str,
    start: datetime,
    slot_open: bool,
    calendar: CalendarPart | None = None,
    teams: bool = False,
) -> Mail:
    """FR-10: the partner cancelled the session. ``slot_open``: the mail goes to the owner of the
    slot, which can be booked again. ``teams``: the setup has a Teams link, whose meeting stays in
    the calendar (review of the Teams button, CS 1)."""
    partner = visible_name(partner)  # only visible characters (package H, #32)
    after = (
        "Your slot is open again, so someone else can book it.\n"
        if slot_open
        else "You can book another slot at any time.\n"
    )
    if teams:
        after += TEAMS_MEETING_STAYS
    return Mail(
        to=to,
        calendar=calendar,
        subject="Your mock interview was cancelled",
        text=(
            "Hello,\n\n"
            f"{partner} cancelled your session on {_when(start)} (Zurich time).\n"
            f"{after}\n"
            "Sankt Ready"
        ),
    )


def you_cancelled_mail(to: str, partner: str, start: datetime, calendar: CalendarPart) -> Mail:
    """FR-10, FR-37: the one who cancelled gets the cancellation for their own calendar."""
    partner = visible_name(partner)  # only visible characters (package H, #32)
    return Mail(
        to=to,
        subject="You cancelled your mock interview",
        calendar=calendar,
        text=(
            "Hello,\n\n"
            f"you cancelled your session with {partner} on {_when(start)} (Zurich time).\n"
            "The entry is removed from your calendar.\n\n"
            "Sankt Ready"
        ),
    )


# A paragraph at 72 characters, not at hyphens or inside words: double names and "45-minute" stay
# whole (review of #33). Links get their own line and are not wrapped.
_wrap = partial(textwrap.fill, width=72, break_on_hyphens=False, break_long_words=False)


def calendar_entry_mail(to: str, partner: str, start: datetime, calendar: CalendarPart) -> Mail:
    """FR-36: invitations by e-mail are on again; the entry of a session booked in the meantime
    (review of PR #14 by CS 2, third round)."""
    partner = visible_name(partner)  # only visible characters (package H, #32)
    return Mail(
        to=to,
        subject=f"In your calendar: mock interview with {partner}",
        calendar=calendar,
        text=(
            "Hello,\n\n"
            + _wrap(
                "you get your sessions as calendar invitations by e-mail again. This is the entry "
                f"for your session with {partner} on {_when(start)} (Zurich time). {NO_ANSWER}"
            )
            + "\n\nSankt Ready"
        ),
    )


def calendar_entry_removed_mail(
    to: str, partner: str, start: datetime, calendar: CalendarPart
) -> Mail:
    """FR-36: invitations by e-mail are off, the feed shows the sessions; the entry from the
    invitation leaves the calendar, so the session is not in it twice."""
    partner = visible_name(partner)  # only visible characters (package H, #32)
    return Mail(
        to=to,
        subject=f"Moved to your calendar feed: mock interview with {partner}",
        calendar=calendar,
        text=(
            "Hello,\n\n"
            + _wrap(
                f"your session with {partner} on {_when(start)} (Zurich time) still takes place. "
                "You now get your sessions through your Sankt Ready calendar feed, so the entry "
                "from the invitation is removed from your calendar."
            )
            + "\n\nSankt Ready"
        ),
    )


def _cancel_cost(free_until: datetime, now: datetime) -> str:
    """FR-10 with the actual time (rules.free_cancel_until); booked less than 24 h ahead, there is
    no free window at all (code review of package H, part 2)."""
    if free_until <= now:
        return "It starts in less than 24 hours, so cancelling now gives you 1 blacklist point."
    return (
        f"Cancelling is free until {_when(free_until)} (Zurich time); after that it gives "
        "you 1 blacklist point."
    )


def _where_in_calendar(calendar: CalendarPart | None) -> str:
    if calendar:
        return f"The session is in the calendar invitation of this e-mail. {NO_ANSWER}"
    return "The session is in your Sankt Ready calendar feed."


def booked_mail(
    to: str,
    partner: str,
    start: datetime,
    link: str,
    booker: bool,
    calendar: CalendarPart | None,
    *,
    minutes: int,
    format: str,
    agree_by: datetime | None,
    free_until: datetime,
    now: datetime,
) -> Mail:
    """FR-8, FR-36: the confirmation to both right after a booking, with the calendar invitation.
    NFR-8: it goes out in book() itself, not through the tick (review of PR #5). It says what
    comes next: agree on the setup (with the FR-12 deadline while it applies), and what cancelling
    costs (FR-10: free until 24 h before the start, then 1 point)."""
    partner = visible_name(partner)  # only visible characters (package H, #32)
    session = f"{minutes}-minute {FORMAT_NAMES.get(format, format)} session"
    if booker:
        subject = f"Booked: mock interview with {partner}"
        first = f"you booked a {session} with {partner} on {_when(start)} (Zurich time)."
    else:
        subject = f"{partner} booked your slot"
        first = f"{partner} booked your slot: a {session} on {_when(start)} (Zurich time)."
    cost = _cancel_cost(free_until, now)
    paragraphs = [
        f"{first} {_where_in_calendar(calendar)}",
        "Next, agree on the setup (online or in person, focus, preparation) on the session page:",
    ]
    after = []
    if agree_by:
        after.append(
            f"Please agree by {_when(agree_by)} (Zurich time). Otherwise the session is "
            "cancelled automatically, without points for anyone."
        )
    after.append(
        f"If you cannot come, cancel on the session page, so that your partner knows. {cost}"
    )
    return Mail(
        to=to,
        subject=subject,
        calendar=calendar,
        text=(
            "Hello,\n\n"
            + "\n\n".join(map(_wrap, paragraphs))
            + f"\n\n{link}\n\n"  # not wrapped: a link must stay in one piece
            + "\n\n".join(map(_wrap, after))
            + "\n\nSankt Ready"
        ),
    )


def _draft_deadline(agree_by: datetime) -> str:
    """FR-12 for a draft: the deadline, as a condition rather than a request to agree now, which
    a draft cannot be yet. "Agreed by both": completing it alone is not enough (independent
    review)."""
    return (
        f"If the setup is not completed and agreed by both of you by {_when(agree_by)} (Zurich "
        "time), the session is cancelled automatically, without points for anyone."
    )


def setup_changed_mail(
    to: str,
    partner: str,
    start: datetime,
    link: str,
    by_me: bool,
    calendar: CalendarPart | None,
    *,
    first: bool = False,
    draft: bool = False,
    agree_by: datetime | None = None,
) -> Mail:
    """FR-11, FR-12, FR-37: the setup was proposed (``first``) or changed; both get the updated
    calendar entry. The partner is asked to check and agree (the spot CS 2 had marked in
    save_setup), with the FR-12 deadline while it applies. A ``draft`` (no link or place yet)
    cannot be agreed to, so the partner is asked to complete it instead. Every mail names the
    deadline, also for a draft (review of #47 by CS 1); the author gets one only with a calendar
    entry to update (setup._tell_both), the pages show the deadline to both."""
    partner = visible_name(partner)  # only visible characters (package H, #32)
    done = "proposed a setup for" if first else "changed the setup of"
    if by_me:
        subject = "Your calendar entry was updated"
        then = (
            f"It still needs a meeting link or a place before {partner} can agree."
            if draft
            else f"{partner} now has to agree to it."
        )
        body = (
            f"you {done} your session with {partner} on {_when(start)} (Zurich time). {then} "
            "Your calendar entry is updated."
        )
        if agree_by is not None:  # FR-12 cancels a change the partner leaves open too
            body += (
                f" {_draft_deadline(agree_by)}"
                if draft
                else f" If {partner} has not agreed by {_when(agree_by)} (Zurich time), the "
                "session is cancelled automatically, without points for anyone."
            )
        if calendar:  # the update is an invitation again, with Accept and Decline (review of #47)
            body += f" {NO_ANSWER}"
        body = _wrap(body) + "\n"
    else:
        if draft:
            subject = f"{partner} started the setup of your mock interview"
            body = _wrap(
                f"{partner} started the setup of your session on {_when(start)} (Zurich time). "
                f"It still needs a meeting link or a place. Add it, or wait for {partner}:"
            )
            body += f"\n\n{link}\n"  # not wrapped: a link must stay in one piece
            if agree_by is not None:  # FR-12 runs for a draft too (review of #47 by CS 1)
                body += "\n" + _wrap(_draft_deadline(agree_by)) + "\n"
        else:
            subject = f"{partner} {done} your mock interview"
            body = _wrap(
                f"{partner} {done} your session on {_when(start)} (Zurich time). "
                "Please check it and agree, or change it:"
            )
            body += f"\n\n{link}\n"
            if agree_by is not None:
                body += "\n" + _wrap(
                    f"Please agree by {_when(agree_by)} (Zurich time). Otherwise the session is "
                    "cancelled automatically, without points for anyone."
                )
                body += "\n"
        if calendar:
            body += "\n" + _wrap(f"Your calendar entry is updated. {NO_ANSWER}") + "\n"
    return Mail(
        to=to,
        subject=subject,
        calendar=calendar,
        text=f"Hello,\n\n{body}\nSankt Ready",
    )


def _points(n: int, who: str) -> str:
    """#54: who gets the blacklist points of an agreed cancellation, as BWL 2's rule gives them
    (review of #61 by CS 2: the mails said "nobody" whatever the rule said)."""
    return f"{who} {n} blacklist point{'s' if n > 1 else ''} for it"


def proposal_mail(
    to: str,
    partner: str,
    start: datetime,
    link: str,
    *,
    new_start: datetime | None,
    expires: datetime,
    points: int = 0,
) -> Mail:
    """#54: the partner proposes a new start (``new_start``) or, without one, to cancel. Nothing
    changes until the student accepts; without an answer it lapses at ``expires``, which both
    kinds say (review of #61 by CS 2). ``points``: what the partner who proposed to cancel gets if
    the student accepts now (setup.agreed_cancel_points); the student gets none. Wrapped at 72
    like the other mails of #54; the link stays whole on its own line."""
    partner = visible_name(partner)  # only visible characters (package H, #32)
    if new_start is not None:
        subject = f"{partner} proposes a new time for your mock interview"
        asked = (
            f"{partner} proposes to move your session on {_when(start)} (Zurich time) to "
            f"{_when(new_start)}, with the same length and format."
        )
    else:
        subject = f"{partner} proposes to cancel your mock interview"
        outcome = (
            f"it is cancelled, and {_points(points, partner + ' gets')}; you get none."
            if points
            else "it is cancelled without points for either of you."
        )
        asked = (
            f"{partner} proposes to cancel your session on {_when(start)} (Zurich time). "
            f"If you agree, {outcome}"
        )
    body = (
        _wrap(f"{asked} Accept or decline it here:")
        + f"\n\n{link}\n\n"
        + _wrap(f"Without an answer by {_when(expires)} (Zurich time), the session stays as it is.")
        + "\n"
    )
    return Mail(to=to, subject=subject, text=f"Hello,\n\n{body}\nSankt Ready")


def proposal_declined_mail(
    to: str, partner: str, start: datetime, link: str, *, new_start: datetime | None
) -> Mail:
    """#54 (feedback of Lukas, 8.12.2026): the partner declined the student's proposal to move
    (``new_start``) or to cancel. Without it, the proposal was simply gone from the page. Nothing
    changed, which the mail says; wrapped at 72 like the other mails of #54."""
    partner = visible_name(partner)  # only visible characters (package H, #32)
    what = (
        f"to move your session on {_when(start)} (Zurich time) to {_when(new_start)}"
        if new_start is not None
        else f"to cancel your session on {_when(start)} (Zurich time)"
    )
    body = (
        _wrap(f"{partner} declined your proposal {what}. The session stays as it is:")
        + f"\n\n{link}\n"
    )
    subject = f"{partner} declined your proposal for your mock interview"
    return Mail(to=to, subject=subject, text=f"Hello,\n\n{body}\nSankt Ready")


_KINDS = {
    "call": "the video call in Sankt Ready",
    "link": "online, with a meeting link",
    "place": "in person",
}


def _kind(setup) -> str:
    return "call" if setup.online and setup.video_call else "link" if setup.online else "place"


def setup_changes(old, new) -> list[str]:
    """A12 (review of #62 by CS 2): what a change to the frozen setup changes, for its mail, from
    the agreed setup to the proposed one (both with the fields of BookingSetup). Nothing the
    partner wrote is in it, only what changed: nobody is sent a link the other has not seen and
    accepted, as in FR-9's reminder, and focus and preparation may hold one, which the mail of the
    app would show as a link of its own ("the call is broken, join me here instead", re-review of
    #62 by CS 2). The session page shows the change, as text."""
    out = []
    before, after = _kind(old), _kind(new)
    if before != after:
        where = f"Where: {_KINDS[after]} instead of {_KINDS[before]}."
        if after != "call":
            where += f" The new {'link' if after == 'link' else 'place'} is on the session page."
        out.append(_wrap(where))
    elif after != "call" and old.location != new.location:
        what = "meeting link" if after == "link" else "place"
        out.append(_wrap(f"Where: a new {what}, on the session page."))
    for label, key in (("Focus", "focus"), ("Preparation", "preparation")):
        text = getattr(new, key)
        if getattr(old, key) == text:
            continue
        if visible_text(" ".join(text.split())):
            out.append(f"{label}: changed, on the session page.")
        else:
            out.append(f"{label}: none any more.")
    return out


def setup_proposal_mail(
    to: str,
    partner: str,
    start: datetime,
    link: str,
    changes: Sequence[str] = (),
    *,
    replaces: bool = False,
) -> Mail:
    """A12: the setup both agreed to is frozen (less than 24 h before the start), so the partner's
    change waits for the student; the agreed setup applies until they accept it, at the latest
    until the start. ``changes``: what it changes (setup_changes), so the student can decide from
    the mail (review of #62 by CS 2). ``replaces``: it replaces the student's own open change,
    which they would otherwise not learn (re-review of #62 by CS 2). Wrapped at 72 like the other
    setup mails since #47."""
    partner = visible_name(partner)  # only visible characters (package H, #32)
    replaced = " It replaces the change you proposed, which is no longer open." if replaces else ""
    body = (
        _wrap(
            f"{partner} proposes a change to the setup of your session on {_when(start)} "
            f"(Zurich time).{replaced} The setup you both agreed on applies until you accept it; "
            "the change is open until the start."
        )
        + "\n"
    )
    if changes:
        body += "\nWhat changes:\n" + "\n".join(changes) + "\n"
    body += f"\nAccept or decline it here:\n\n{link}\n"  # not wrapped: a link stays in one piece
    return Mail(
        to=to,
        subject=f"{partner} proposes a change to the setup of your mock interview",
        text=f"Hello,\n\n{body}\nSankt Ready",
    )


def setup_accepted_mail(
    to: str,
    partner: str,
    start: datetime,
    link: str,
    by_me: bool,
    calendar: CalendarPart | None,
) -> Mail:
    """A12, FR-37: a change to the frozen setup was accepted; it applies now, agreed by both, and
    both get the updated calendar entry. ``by_me``: the one who accepted it, only for the entry.
    Like setup_changed_mail since #47: wrapped at 72, and the update says that no answer is
    needed."""
    partner = visible_name(partner)  # only visible characters (package H, #32)
    if by_me:
        # Says what happened: the mail may come without a calendar entry (review of #62 by CS 2)
        subject = "You accepted the change to the setup"
        body = (
            _wrap(
                f"you accepted {partner}'s change to the setup of your session on "
                f"{_when(start)} (Zurich time). It applies now."
            )
            + "\n"
        )
    else:
        subject = f"{partner} accepted your change to the setup"
        body = _wrap(
            f"{partner} accepted your change to the setup of your session on "
            f"{_when(start)} (Zurich time). It applies now:"
        )
        body += f"\n\n{link}\n"  # not wrapped: a link must stay in one piece
    if calendar:  # the update is an invitation again, with Accept and Decline (#47)
        body += "\n" + _wrap(f"Your calendar entry is updated. {NO_ANSWER}") + "\n"
    return Mail(to=to, subject=subject, calendar=calendar, text=f"Hello,\n\n{body}\nSankt Ready")


# #54: a moved session keeps a Teams meeting at the old time (Sankt Ready cannot change it either)
TEAMS_MEETING_MOVES = (
    "The Teams meeting for this session stays at the old time. If you created it, move it to the "
    "new time in Teams, so it moves for both of you; its link stays the same."
)
# A12: an open change to the frozen setup lapses with a move (review of #62 by CS 2)
SETUP_CHANGE_LAPSED = (
    "The open change to the setup lapsed with the move: the setup you both agreed on applies. "
    "Propose the change again on the session page if it is still needed."
)


def session_moved_mail(
    to: str,
    partner: str,
    old_start: datetime,
    new_start: datetime,
    link: str,
    by_me: bool,
    calendar: CalendarPart | None,
    *,
    teams: bool = False,
    change_lapsed: bool = False,
) -> Mail:
    """#54, FR-37: a proposed new time was accepted; both get the updated calendar entry. The
    one who proposed it learns that it was accepted. Like setup_changed_mail since #47: wrapped
    at 72, and the update says that no answer is needed. ``teams``: the setup is a Teams meeting,
    which stays at the old time (review of #61 by CS 2), as a cancellation says too.
    ``change_lapsed``: an open change to the frozen setup lapsed with the move (A12)."""
    partner = visible_name(partner)  # only visible characters (package H, #32)
    if by_me:
        subject = "Your mock interview was moved"
        body = (
            _wrap(
                f"you accepted the new time of your session with {partner}: it now starts on "
                f"{_when(new_start)} instead of {_when(old_start)} (Zurich time)."
            )
            + "\n"
        )
    else:
        subject = f"{partner} accepted the new time"
        body = _wrap(
            f"{partner} accepted your proposal: your session now starts on "
            f"{_when(new_start)} instead of {_when(old_start)} (Zurich time)."
        )
        body += f"\n\n{link}\n"  # not wrapped: a link must stay in one piece
    if calendar:  # the update is an invitation again, with Accept and Decline (#47)
        body += "\n" + _wrap(f"Your calendar entry is updated. {NO_ANSWER}") + "\n"
    if teams:
        body += "\n" + _wrap(TEAMS_MEETING_MOVES) + "\n"
    if change_lapsed:
        body += "\n" + _wrap(SETUP_CHANGE_LAPSED) + "\n"
    return Mail(to=to, subject=subject, calendar=calendar, text=f"Hello,\n\n{body}\nSankt Ready")


def cancel_agreed_mail(
    to: str,
    partner: str,
    start: datetime,
    by_me: bool,
    calendar: CalendarPart | None,
    *,
    slot_open: bool = False,
    teams: bool = False,
    points: int = 0,
) -> Mail:
    """#54, FR-10, FR-37: both agreed to cancel the session. ``by_me``: the mail to the one who
    agreed last, only to remove their entry; the other one proposed it. ``points``: what the one
    who proposed it gets (BWL 2's rule, 0 so far). ``slot_open``: the mail goes to the owner of
    the slot, which can be booked again. ``teams``: as in booking_cancelled_mail. Wrapped at 72
    (review of #61 by CS 2: a fixed line break before "(Zurich time)" did not fit every name)."""
    partner = visible_name(partner)  # only visible characters (package H, #32)
    if by_me:
        subject = "You cancelled your mock interview"
        done = f"you agreed to cancel your session with {partner} on {_when(start)} (Zurich time)."
        outcome = (
            f"{_points(points, partner + ' gets')}, as the one who proposed it." if points else ""
        )
    else:
        subject = "Your mock interview was cancelled"
        done = f"{partner} agreed to cancel your session on {_when(start)} (Zurich time)."
        outcome = f"{_points(points, 'You get')}, as the one who proposed it." if points else ""
    lines = [f"{done} {outcome or 'Nobody gets points for this.'}"]
    if calendar:
        lines.append("The entry is removed from your calendar.")
    lines.append(
        "Your slot is open again, so someone else can book it."
        if slot_open
        else "You can book another slot at any time."
    )
    if teams:
        lines.append(TEAMS_MEETING_STAYS.strip())
    body = "".join(_wrap(line) + "\n" for line in lines)
    return Mail(to=to, subject=subject, calendar=calendar, text=f"Hello,\n\n{body}\nSankt Ready")


@dataclass(frozen=True)
class FailingCalendar:
    """One calendar in calendar_failing_mail."""

    name: str  # as the student named it, or the host of its link (busy.label); never the link
    since: datetime  # its last successful read
    reason: str  # of its last failure: the app's own message (busy.SourceError)


def calendar_failing_mail(to: str, calendars: list[FailingCalendar], link: str) -> Mail:
    """Package H (idea of CS 2 for #24): connected calendars have not been read for 24 h, once
    per failure. ``reason`` is the app's own message (busy.SourceError), never calendar data.
    ``name``: which of the student's calendars (#50), as they named it or the host of its link;
    their own text, so quoted. All of a student's failing calendars in one mail (review of #60
    by CS 2), in the order of the calendar page; also those that fail for less than a day yet
    (re-review of #60), so each says since when."""
    several = len(calendars) > 1
    told = [
        f"{quoted(c.name, one_line=True)}\n\n"
        + _wrap(f"Not read since {_when(c.since)} (Zurich time). The last reason was:")
        + f"\n\n{quoted(c.reason, one_line=True)}"
        for c in calendars
    ]
    s = "s" if several else ""
    which = "these connected calendars" if several else "this connected calendar"
    they, their = ("they work", "their") if several else ("it works", "its")
    return Mail(
        to=to,
        subject=f"Your calendar{s} could not be read",
        text=(
            "Hello,\n\n"
            + _wrap(f"Sankt Ready cannot read {which} at the moment:")
            + "\n\n"
            + "\n\n".join(told)
            + "\n\n"
            + _wrap(
                f"Until {they} again, Sankt Ready uses the busy times of {their} last successful "
                "read: new appointments are missing, so proposed slots and the note when someone "
                "books you can be wrong."
            )
            + "\n\n"
            + _wrap(
                f"Check the link{s} on your calendar page, or remove a calendar you no longer use:"
            )
            + f"\n\n{link}\n\n"
            + _wrap(
                "You get this e-mail once; the next one only if a calendar stops working again."
            )
            + "\n\nSankt Ready"
        ),
    )


def entry_declined_mail(
    to: str, partner: str, start: datetime, link: str, *, free_until: datetime, now: datetime
) -> Mail:
    """#66: the student declined the invitation in their calendar. Outlook then removes the entry
    and its reminder, but a click in the calendar is no cancellation under FR-10: the session takes
    place, and the partner is not told. Once per entry the student got (app/services/replies.py);
    the session page offers to send it again."""
    partner = visible_name(partner)  # only visible characters (package H, #32)
    # not at hyphens or inside words, like booked_mail (review of #33)
    wrap = partial(textwrap.fill, width=72, break_on_hyphens=False, break_long_words=False)
    paragraphs = [
        f"you declined the calendar invitation for your session with {partner} on "
        f"{_when(start)} (Zurich time). The session still takes place: declining it in your "
        f"calendar does not cancel it, and {partner} still expects you.",
        f"If you cannot come, cancel it on the session page, so that {partner} knows. "
        f"{_cancel_cost(free_until, now)} To get the entry back into your calendar, choose "
        '"Add it to my calendar again" there:',
    ]
    return Mail(
        to=to,
        subject=f"Your mock interview with {partner} still takes place",
        text=(
            "Hello,\n\n"
            + "\n\n".join(map(wrap, paragraphs))
            + f"\n\n{link}\n\n"  # not wrapped: a link must stay in one piece
            + "Sankt Ready"
        ),
    )


def entry_again_mail(to: str, partner: str, start: datetime, calendar: CalendarPart) -> Mail:
    """#66: the entry again, which the student declined in their calendar and asked for on the
    session page."""
    partner = visible_name(partner)  # only visible characters (package H, #32)
    wrap = partial(textwrap.fill, width=72, break_on_hyphens=False, break_long_words=False)
    return Mail(
        to=to,
        subject=f"In your calendar again: mock interview with {partner}",
        calendar=calendar,
        text=(
            "Hello,\n\n"
            + wrap(
                "as you asked on Sankt Ready, this is the calendar entry for your session with "
                f"{partner} on {_when(start)} (Zurich time) again."
            )
            + "\n\nSankt Ready"
        ),
    )


if __name__ == "__main__":
    import sys

    logging.basicConfig(level=logging.INFO)
    if len(sys.argv) != 2:
        sys.exit("usage: uv run python -m app.services.email <recipient>")
    settings = get_settings()
    make_sender(settings).send(
        Mail(
            to=sys.argv[1],
            subject="Sankt Ready test e-mail",
            text=(
                "This is a test e-mail from Sankt Ready.\n\n"
                f"Backend: {settings.mail_backend}, sender: {settings.mail_from}\n"
            ),
        )
    )
    print(f"Sent with {settings.mail_backend} to {sys.argv[1]}.")
