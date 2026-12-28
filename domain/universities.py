"""The universities whose students and staff may register (#120, owner: CS 1).

An address counts if its domain is one of those below, exactly. Not every subdomain: the student
associations of ETH (``vseth.ethz.ch``) hand out addresses themselves, the UNIL has a mail server
for every subdomain, and alumni have some of their own (``alumni.unisg.ch``, ``a3.epfl.ch``); each
would let one person make any number of accounts, also after a suspension (FR-29), or let in
people who have left (review of #120, decision CS 1, 28.12.2026). Nor is "student" in the domain
enough: anyone can set up ``student.example.com``. Other universities, and domains of institutes,
are added here on request.

Sources for the domains of students: search results from the websites of the universities on
28.12.2026 and a mail server in the DNS for each; ETH from its IT brochure for new students.

The profile stores the ``key``; the name is looked up, so it can change without a migration.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class University:
    key: str  # its main domain, stored in the profile
    name: str  # shown to everyone
    short: str  # next to a suggested programme
    more: tuple[str, ...] = ()  # further domains, e.g. of the students

    @property
    def domains(self) -> tuple[str, ...]:
        return (self.key, *self.more)


UNIVERSITIES: tuple[University, ...] = (
    University("unisg.ch", "University of St. Gallen (HSG)", "HSG", ("student.unisg.ch",)),
    University("ethz.ch", "ETH Zurich", "ETH", ("student.ethz.ch",)),
    University("uzh.ch", "University of Zurich (UZH)", "UZH"),
    University("epfl.ch", "EPFL", "EPFL"),
    University("unibas.ch", "University of Basel", "Basel", ("stud.unibas.ch",)),
    University("unibe.ch", "University of Bern", "Bern", ("students.unibe.ch",)),
    University("unifr.ch", "University of Fribourg", "Fribourg"),
    University("unige.ch", "University of Geneva", "Geneva", ("etu.unige.ch",)),
    University("unil.ch", "University of Lausanne (UNIL)", "UNIL"),
    University("unilu.ch", "University of Lucerne", "Lucerne", ("stud.unilu.ch",)),
    University("unine.ch", "University of Neuchâtel", "Neuchâtel"),
    University("usi.ch", "Università della Svizzera italiana (USI)", "USI"),
)
_BY_KEY = {u.key: u for u in UNIVERSITIES}
_BY_DOMAIN = {domain: u for u in UNIVERSITIES for domain in u.domains}


def of_email(email: str) -> University | None:
    """The university an address belongs to, or None."""
    _, at, domain = email.strip().lower().rpartition("@")
    return _BY_DOMAIN.get(domain) if at else None


def name_of(key: str) -> str:
    """The name to show; a university no longer on the list keeps its domain as name."""
    return _BY_KEY[key].name if key in _BY_KEY else key


def short_name_of(key: str) -> str:
    return _BY_KEY[key].short if key in _BY_KEY else key


# ETH gives students <user name>@student.ethz.ch, and one ETH user name is one person: the same
# name at ethz.ch is not a second student. [assumption] from the IT brochure for new students
# (ethz.ch, read on 28.12.2026): the address is @student.ethz.ch, the login to the same mailbox
# <user name>@ethz.ch. Whether mail to the second form arrives is not tested. The database keeps
# the same rule for accounts (uq_users_mailbox in app/models/account.py): change both together.
_ONE_MAILBOX = {"student.ethz.ch": "ethz.ch"}


def mailbox(email: str) -> str:
    """The address in the one form that stands for its person, only to compare: mails always go
    to the address as typed."""
    local, _, domain = email.strip().lower().rpartition("@")
    return f"{local}@{_ONE_MAILBOX.get(domain, domain)}"


def same_mailbox(email: str) -> tuple[str, ...]:
    """Every address that stands for the same person as ``email``, itself included."""
    one = mailbox(email)
    local, _, domain = one.rpartition("@")
    return (one, *(f"{local}@{d}" for d, main in _ONE_MAILBOX.items() if main == domain))
