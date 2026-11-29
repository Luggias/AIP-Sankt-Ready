"""Languages a student can interview in (owner: CS 2), for the profile field ``languages``.

ISO 639-1 codes, the same list as the form offers (``frontend/src/lib/languages.ts``; a test keeps
both equal). The server accepts only these, in the profile, the search and the CV suggestions
(review of PR #19 by CS 1): a code like "xx", asked for by hidden text in a CV, used to pass the
format check ``^[a-z]{2}$``.
"""

COMMON = ("de", "en", "fr", "it", "es")  # shown as pills in the form
OTHER = (
    "af", "ar", "bg", "bn", "bs", "ca", "cs", "cy", "da", "el", "et", "eu", "fa", "fi", "ga", "gl",
    "he", "hi", "hr", "hu", "hy", "id", "is", "ja", "ka", "kk", "ko", "ku", "lb", "lt", "lv", "mk",
    "mn", "ms", "mt", "nl", "no", "pa", "pl", "pt", "rm", "ro", "ru", "sk", "sl", "sq", "sr", "sv",
    "sw", "ta", "th", "tl", "tr", "uk", "ur", "uz", "vi", "zh",
)  # fmt: skip
CODES = frozenset(COMMON + OTHER)
