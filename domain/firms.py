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
