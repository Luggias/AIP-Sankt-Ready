"""What a student's name may contain (#32, from the review of package H, part 2; review of PR #35
by CS 2). A name shows in mails to others, also in their subject, and in calendar entries, so it
must not read like a message of the app ("Verify at sankt-ready.evil.ch") or hide anything.

Letters of any script with their accents, spaces and ' ’ - ‐, and:

- "." only at the end of a word ("J. Doe", "J.-P. Sartre"): no domain fits a name;
- "·" only in Catalan "l·l" ("Gal·la"), and the zero-width non-joiner of Persian only between
  two letters;
- nothing that NFKC changes (full-width letters like "ｈｔｔｐｓ", ligatures), nothing invisible
  (Default_Ignorable: the grapheme joiner, variation selectors, the Hangul filler), no letter
  that looks like a punctuation mark (_LOOKALIKES), at most two accents in a row (no text that
  spills over its neighbours).

The profile refuses other names (schemas.ProfileIn, the same rule in frontend/src/lib/profile.ts);
mails show an older name that breaks the rule as "your partner" (email.visible_name).
"""

import unicodedata

_SIGNS = set(" '’-‐")
_HYPHENS = set("-‐")
_MIDDLE_DOT = "·"
_ZWNJ = "‌"
# Letters and marks that are Default_Ignorable_Code_Point (Unicode DerivedCoreProperties): they
# show nothing. The other ignorable code points are no letters, so not allowed anyway.
_INVISIBLE = {0x034F, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x180B, 0x180C, 0x180D, 0x180F, 0x3164}
_INVISIBLE |= {*range(0xFE00, 0xFE10), *range(0xE0100, 0xE01F0), 0xFFA0}
# Letters that look like . : / | ! = or a line, so with them a name could still read like a link.
_LOOKALIKES = {
    *range(0x01C0, 0x01C4),  # ǀ ǁ ǂ ǃ (click letters)
    0x02D0,  # ː (triangular colon)
    0x02D1,  # ˑ
    0x0640,  # ـ (Arabic tatweel, a line)
    0x07FA,  # ߺ (NKo lajanyalan, a line)
    *range(0x141E, 0x142A),  # ᐞ ᐟ ᐠ … ᐧ ᐨ ᐩ (Canadian syllabics finals: / \\ · - +)
    0x2E2F,  # ⸯ
    *range(0x3031, 0x3036),  # 〱 〲 〳 〴 〵 (vertical kana repeat marks, a slash)
    *range(0xA4F8, 0xA4FE),  # ꓸ ꓹ ꓺ ꓻ ꓼ ꓽ (Lisu tone letters: . , .. ., ; :)
    0xA60C,  # ꘌ
}


def is_a_name(name: str) -> bool:
    """True if ``name`` (in NFC, spaces collapsed) keeps to the rules at the top."""
    if unicodedata.normalize("NFKC", name) != name or _too_many_accents(name):
        return False
    for i, c in enumerate(name):
        before = name[i - 1] if i else ""
        after = name[i + 1] if i + 1 < len(name) else ""
        if ord(c) in _INVISIBLE or ord(c) in _LOOKALIKES:
            return False
        if unicodedata.category(c)[0] in "LM" or c in _SIGNS:
            continue
        if c == "." and after in ("", " ", *_HYPHENS):
            continue
        if c == _MIDDLE_DOT and before.lower() == "l" and after.lower() == "l":
            continue
        if c == _ZWNJ and before.isalpha() and after.isalpha():
            continue
        return False
    return True


def _too_many_accents(name: str) -> bool:
    """More than two combining marks in a row, counted on the letters taken apart (NFD): "ú"
    with two more accents are three, as they show."""
    marks = 0
    for c in unicodedata.normalize("NFD", name):
        marks = marks + 1 if unicodedata.category(c)[0] == "M" else 0
        if marks > 2:
            return True
    return False


# The text a student gives to the track "Other" (#51), e.g. "Marketing", "M&A", "Tech/Product",
# "Web3". Shown to others next to the track, so the rule of a name holds, with digits, "&" and
# "/" on top: none of them makes a link, since a dot still only ends a word ("evil.ch" fails).
_TRACK_SIGNS = set("0123456789&/")
# Enough digits for a phone number or a code are no part of a track ("Web3", "M&A 2027" are):
# others see the text on the card (review CS 1 of #68). Counted in the whole text, not in a row,
# so "079 123 45 67" does not get through in groups.
MAX_TRACK_DIGITS = 4


def is_a_track_name(text: str) -> bool:
    """True if ``text`` (in NFC, spaces collapsed) keeps to the rule of a name, with digits, "&"
    and "/" allowed as well: at most MAX_TRACK_DIGITS digits, and at least one letter."""
    if unicodedata.normalize("NFKC", text) != text:  # before the signs are replaced below
        return False
    digits = sum(c in "0123456789" for c in text)
    if digits > MAX_TRACK_DIGITS or not any(c.isalpha() for c in text):
        return False
    return is_a_name("".join("a" if c in _TRACK_SIGNS else c for c in text))


# A programme the student types (#120), e.g. "MSc Finance, Minor in Law" or "Economics (MEcon)":
# the rule of the track above, with "," and brackets as well, so every label of
# domain/programmes.py keeps to it. Still no ":" and no dot within a word: no link, no address.
_PROGRAMME_SIGNS = set("(),")


def is_a_programme(text: str) -> bool:
    """True if ``text`` (in NFC, spaces collapsed) keeps to the rule of a track name, with ","
    and brackets allowed as well."""
    if unicodedata.normalize("NFKC", text) != text:  # before the signs are taken out below
        return False
    # taken out, not made a space: "evil(.)ch" is refused like "evil.ch"
    return is_a_track_name("".join(c for c in text if c not in _PROGRAMME_SIGNS))
