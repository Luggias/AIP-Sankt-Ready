"""The language list of the server equals the one the form offers (review of PR #19 by CS 1)."""

import re
from pathlib import Path

from domain import languages

FRONTEND = Path(__file__).parents[2] / "frontend" / "src" / "lib" / "languages.ts"


def _codes(name: str) -> list[str]:
    source = FRONTEND.read_text()
    block = re.search(rf"{name} = \[(.*?)\]", source, re.S)
    assert block, f"{name} not found in {FRONTEND.name}"
    return re.findall(r'"([a-z]{2})"', block.group(1))


def test_server_and_form_offer_the_same_languages():
    assert list(languages.COMMON) == _codes("COMMON_LANGUAGES")
    assert list(languages.OTHER) == _codes("OTHER_CODES")


def test_codes_are_unique_iso_639_1():
    codes = languages.COMMON + languages.OTHER
    assert len(codes) == len(set(codes)) == 63
    assert all(re.fullmatch(r"[a-z]{2}", code) for code in codes)
