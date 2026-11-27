"""Degree programmes at HSG (owner: CS 1), for the profile field ``programme``.

The profile stores the ``label``. Students find a programme by its name, its abbreviation or
an alias (e.g. "MBF", "banking", "BBWL"). Source: unisg.ch programme overviews, read on
22.11.2026. Bachelor abbreviations are not shown there and come from the page URLs or common
use at HSG: check them before the presentation.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Programme:
    label: str  # stored in the profile and shown everywhere
    abbreviation: str
    aliases: tuple[str, ...] = ()

    def matches(self, query: str) -> bool:
        """Case-insensitive search in label, abbreviation and aliases."""
        q = query.casefold().strip()
        return any(q in text.casefold() for text in (self.label, self.abbreviation, *self.aliases))


PROGRAMMES: tuple[Programme, ...] = (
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

LABELS = frozenset(p.label for p in PROGRAMMES)


def search(query: str) -> list[Programme]:
    return [p for p in PROGRAMMES if p.matches(query)]
