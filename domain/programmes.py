"""Degree programmes suggested for the profile field ``programme`` (owner: CS 1). Any other
programme can be typed (#120; the rule for its text is app/services/names.is_a_programme).

The profile stores the ``label``. Students find a programme by its name, its abbreviation or
an alias (e.g. "MBF", "banking", "BBWL"). Sources:

- HSG: unisg.ch programme overviews, read on 22.11.2026. Bachelor abbreviations are not shown
  there and come from the page URLs or common use at HSG.
- ETH and UZH (#120): ethz.ch, oec.uzh.ch and ius.uzh.ch, read on 28.12.2026. Only programmes
  whose students are likely to interview for our tracks (decision CS 1), so no architecture or
  social sciences. A programme both offer under the same name stands here once.
"""

from dataclasses import dataclass
from enum import Enum


class Level(Enum):  # #120
    BACHELOR = "bachelor"
    MASTER = "master"
    PHD = "phd"
    OTHER = "other"


@dataclass(frozen=True)
class Programme:
    label: str  # stored in the profile and shown everywhere
    abbreviation: str  # "" if none is in use
    aliases: tuple[str, ...] = ()
    universities: tuple[str, ...] = ("unisg.ch",)  # keys of domain/universities.py

    @property
    def level(self) -> Level:
        """From the label: every one names its level, only the Assessment Year does not."""
        return Level.MASTER if "Master" in self.label else Level.BACHELOR

    def matches(self, query: str) -> bool:
        """Case-insensitive search in label, abbreviation and aliases."""
        q = query.casefold().strip()
        return any(q in text.casefold() for text in (self.label, self.abbreviation, *self.aliases))


_HSG: tuple[Programme, ...] = (
    # Bachelor
    Programme("Assessment Year", "Assessment", ("Assessmentjahr", "first year")),
    Programme(
        "Bachelor in Business Administration (BWL)", "BWL", ("BBWL", "Betriebswirtschaftslehre")
    ),
    Programme("Bachelor in Economics (VWL)", "VWL", ("BVWL", "Volkswirtschaftslehre")),
    Programme("Bachelor in International Affairs (BIA)", "BIA"),
    Programme("Bachelor in Law (BLaw)", "BLaw", ("Rechtswissenschaft",)),
    Programme("Bachelor in Law and Economics (BLE)", "BLE"),
    Programme("Bachelor in Computer Science (BCS)", "BCS", ("Informatik",)),
    # Master
    Programme("Master in Strategy and International Management (SIM)", "SIM"),
    Programme("Master in Banking and Finance (MBF)", "MBF"),
    Programme("Master in Business Innovation (MBI)", "MBI"),
    Programme("Master in General Management (MGM)", "MGM"),
    Programme("Master in Marketing Management (MiMM)", "MiMM"),
    Programme("Master in Accounting and Corporate Finance (MACFin)", "MACFin", ("MAccFin",)),
    Programme("Master in International Affairs and Governance (MIA)", "MIA"),
    Programme("Master in Economics (MEcon)", "MEcon"),
    Programme("Master in Quantitative Economics and Finance (MiQE/F)", "MiQE/F", ("MiQEF",)),
    Programme("Master in Computer Science (MCS)", "MCS", ("Informatik",)),
    Programme(
        "Master in Management, Organization Studies and Cultural Theory (MOK)",
        "MOK",
        ("Organisation", "Kultur"),
    ),
    Programme("Master in International Law (MIL)", "MIL"),
    Programme("Master in Law (MLaw)", "MLaw", ("Rechtswissenschaft",)),
    Programme("Master in Law and Economics (MLE)", "MLE"),
    Programme("Joint Medical Master (JMM)", "JMM", ("Medicine", "Medizin")),
    Programme("CEMS Master in International Management (CEMS MIM)", "CEMS MIM", ("MIM",)),
)

_ETH, _UZH = ("ethz.ch",), ("uzh.ch",)

_ETH_AND_UZH: tuple[Programme, ...] = (
    # Bachelor
    Programme("Bachelor in Business Administration", "", ("Betriebswirtschaftslehre",), _UZH),
    Programme("Bachelor in Computational Science and Engineering", "CSE", ("RW",), _ETH),
    Programme("Bachelor in Computer Science", "", ("Informatik",), _ETH),
    Programme("Bachelor in Economics", "", ("Volkswirtschaftslehre",), _UZH),
    Programme(
        "Bachelor in Electrical Engineering and Information Technology",
        "ITET",
        ("Elektrotechnik",),
        _ETH,
    ),
    Programme("Bachelor in Finance", "", ("Banking and Finance",), _UZH),
    Programme("Bachelor in Informatics and Sciences", "", ("Informatik",), _UZH),
    Programme("Bachelor in Information Systems", "", ("Wirtschaftsinformatik",), _UZH),
    Programme("Bachelor in Law", "", ("Rechtswissenschaft",), _UZH),
    Programme("Bachelor in Mathematics", "", ("Mathematik",), _ETH),
    Programme("Bachelor in Mechanical Engineering", "", ("Maschinenbau",), _ETH),
    Programme("Bachelor in Physics", "", ("Physik",), _ETH),
    Programme("Bachelor in Software Systems", "", ("Informatik",), _UZH),
    # Master
    Programme("Master in Applied Mathematics", "", ("Angewandte Mathematik",), _ETH),
    Programme("Master in Artificial Intelligence", "", ("AI",), _UZH),
    Programme("Master in Business Administration", "", ("Betriebswirtschaftslehre",), _UZH),
    Programme("Master in Computational Science and Engineering", "CSE", ("RW",), _ETH),
    Programme("Master in Computer Science", "", ("Informatik",), _ETH),
    Programme("Master in Data Science", "", (), _ETH + _UZH),
    Programme("Master in Economics", "", ("Volkswirtschaftslehre",), _UZH),
    Programme(
        "Master in Electrical Engineering and Information Technology",
        "ITET",
        ("Elektrotechnik",),
        _ETH,
    ),
    Programme("Master in Energy Science and Technology", "", (), _ETH),
    Programme("Master in Finance", "", ("Banking and Finance",), _UZH),
    Programme("Master in Information Systems", "", ("Wirtschaftsinformatik",), _UZH),
    Programme("Master in Law", "", ("Rechtswissenschaft",), _UZH),
    Programme("Master in Management and Economics", "", (), _UZH),
    Programme("Master in Management, Technology and Economics (MTEC)", "MTEC", (), _ETH),
    Programme("Master in Mathematics", "", ("Mathematik",), _ETH),
    Programme("Master in Mechanical Engineering", "", ("Maschinenbau",), _ETH),
    Programme("Master in Physics", "", ("Physik",), _ETH),
    Programme("Master in Quantitative Finance", "", (), _ETH + _UZH),  # a joint degree
    Programme("Master in Robotics, Systems and Control", "", ("Robotik",), _ETH),
    Programme("Master in Software Systems", "", ("Informatik",), _UZH),
    Programme("Master in Statistics", "", ("Statistik",), _ETH),
)

PROGRAMMES = _HSG + _ETH_AND_UZH
LABELS = frozenset(p.label for p in PROGRAMMES)
HSG_LABELS = frozenset(p.label for p in _HSG)
_LEVELS = {p.label: p.level for p in PROGRAMMES}


def level_of(label: str) -> Level | None:
    """The level of a suggested programme; None for a typed one."""
    return _LEVELS.get(label)


def search(query: str) -> list[Programme]:
    return [p for p in PROGRAMMES if p.matches(query)]


def search_hsg(query: str) -> list[Programme]:
    """For the CV step, which only knows HSG programmes so far (#120, third PR)."""
    return [p for p in _HSG if p.matches(query)]
