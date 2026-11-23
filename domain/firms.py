"""Target firms: what a student is preparing for (owner: CS 1).

Students type firm names freely ("McK", "McKinsey & Company", "mckinsey"). To filter reliably,
every name is stored normalised: known firms get their canonical spelling, unknown names keep
the student's spelling with tidied whitespace. Two names mean the same firm if their
``firm_key`` is equal.

    normalize_firm("  mckinsey & company ")  -> "McKinsey"
    normalize_firm("Start-up XY AG")         -> "Start-up XY AG"
    firm_key("Start-up XY")                  == firm_key("start-up xy ag")
"""

import re
import unicodedata

# Canonical name -> aliases (in any spelling; they are compared by firm_key).
KNOWN_FIRMS: dict[str, tuple[str, ...]] = {
    # Consulting
    "McKinsey": ("McKinsey & Company", "McK", "MCK"),
    "BCG": ("Boston Consulting Group", "The Boston Consulting Group"),
    "Bain": ("Bain & Company", "Bain and Company"),
    "Roland Berger": (),
    "Oliver Wyman": (),
    "Kearney": ("A.T. Kearney", "AT Kearney"),
    "Simon-Kucher": ("Simon Kucher", "Simon-Kucher & Partners"),
    "Deloitte": (),
    "PwC": ("PricewaterhouseCoopers", "Strategy&"),
    "EY": ("Ernst & Young", "EY-Parthenon", "EY Parthenon"),
    "KPMG": (),
    "Accenture": (),
    # Investment banking
    "Goldman Sachs": ("GS", "Goldman"),
    "Morgan Stanley": ("MS",),
    "J.P. Morgan": ("JPMorgan", "JP Morgan", "JPM", "JPMorgan Chase"),
    "UBS": (),
    "Lazard": (),
    "Rothschild & Co": ("Rothschild",),
    "Evercore": (),
    "Centerview Partners": ("Centerview",),
    "PJT Partners": ("PJT",),
    "Moelis": ("Moelis & Company",),
    "Perella Weinberg": ("Perella Weinberg Partners", "PWP"),
    "Bank of America": ("BofA", "BofA Securities"),
    "Citi": ("Citigroup", "Citibank"),
    "Deutsche Bank": ("DB",),
    "Barclays": (),
    "Julius Bär": ("Julius Baer", "Julius Bar"),
    # Private equity
    "Partners Group": (),
    "Blackstone": (),
    "KKR": ("Kohlberg Kravis Roberts",),
    "EQT": (),
    "CVC": ("CVC Capital Partners",),
    "Carlyle": ("The Carlyle Group", "Carlyle Group"),
    "Advent International": ("Advent",),
    "Permira": (),
    # Law
    "Lenz & Staehelin": ("Lenz und Staehelin",),
    "Bär & Karrer": ("Baer & Karrer", "Bar & Karrer"),
    "Homburger": (),
    "Niederer Kraft Frey": ("NKF",),
    "Walder Wyss": (),
    "Pestalozzi": (),
}

# FR-3b [assumption, to be confirmed with BWL 1]: the internship tier of each known firm.
# Tier 1: top strategy consultancies, bulge-bracket and elite-boutique banks, leading PE funds
# and law firms. Tier 2: other established firms. Every firm not listed here counts as tier 3
# (corporates, start-ups, ...).
TIER_1 = {
    "McKinsey", "BCG", "Bain",
    "Goldman Sachs", "Morgan Stanley", "J.P. Morgan", "Bank of America", "Citi",
    "Lazard", "Rothschild & Co", "Evercore", "Centerview Partners", "PJT Partners", "Moelis",
    "Perella Weinberg",
    "Blackstone", "KKR", "EQT", "CVC", "Carlyle", "Advent International", "Permira",
    "Partners Group",
    "Lenz & Staehelin", "Bär & Karrer", "Homburger", "Niederer Kraft Frey",
}  # fmt: skip
TIER_2 = {
    "Roland Berger", "Oliver Wyman", "Kearney", "Simon-Kucher", "Accenture",
    "Deloitte", "PwC", "EY", "KPMG",
    "UBS", "Deutsche Bank", "Barclays", "Julius Bär",
    "Walder Wyss", "Pestalozzi",
}  # fmt: skip

# Legal forms and fillers that do not change which firm is meant.
_SUFFIXES = {"ag", "gmbh", "sa", "llp", "llc", "inc", "ltd", "plc", "co", "company", "and", "und"}


def firm_key(name: str) -> str:
    """Comparison key: case, accents, punctuation and legal form are ignored."""
    text = unicodedata.normalize("NFKD", name.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    words = re.findall(r"[a-z0-9]+", text.replace("&", " and "))
    while len(words) > 1 and words[-1] in _SUFFIXES:
        words.pop()
    return "".join(words)


_CANONICAL: dict[str, str] = {
    firm_key(alias): canonical
    for canonical, aliases in KNOWN_FIRMS.items()
    for alias in (canonical, *aliases)
}


def normalize_firm(name: str) -> str:
    """Canonical spelling for known firms, otherwise the name with tidied whitespace."""
    tidy = " ".join(name.split())
    return _CANONICAL.get(firm_key(tidy), tidy)


def normalize_firms(names: list[str]) -> list[str]:
    """Normalise a list, drop empty entries and duplicates (first spelling wins), keep the order."""
    result: list[str] = []
    seen: set[str] = set()
    for name in names:
        firm = normalize_firm(name)
        key = firm_key(firm)
        if key and key not in seen:
            seen.add(key)
            result.append(firm)
    return result


def tier_of(name: str) -> int:
    """FR-3b: tier 1 or 2 for known firms, otherwise 3."""
    firm = normalize_firm(name)
    if firm in TIER_1:
        return 1
    if firm in TIER_2:
        return 2
    return 3


def count_tiers(firms: list[str]) -> dict[int, int]:
    """Internships per tier, one per firm (duplicates count once): {1: n, 2: n, 3: n}."""
    counts = {1: 0, 2: 0, 3: 0}
    for firm in normalize_firms(firms):
        counts[tier_of(firm)] += 1
    return counts
