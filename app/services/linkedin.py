"""The LinkedIn link of a profile (#51). Others see it on the card in the search and open it, so
only a link to a LinkedIn profile is kept, in one form: ``https://www.linkedin.com/in/<name>``.

Accepted as typed or pasted: with or without ``https://``, ``www.`` or a country prefix
(``ch.``, ``de.``, ``uk.``, …), with a trailing slash, a query (``?utm_source=…``) or a
fragment, which are dropped. Not accepted: other hosts (also ``linkedin.com.evil.ch`` or
``evil.ch/linkedin.com``), a user, password or port in the link, other paths (``/company/``,
``/posts/``), and names with characters LinkedIn does not use. Non-Latin names are stored
percent-encoded, as LinkedIn shows them in the address bar; pasted as letters ("jürg-müller"),
only those letters are encoded. "/IN/" counts as "/in/".
"""

import re
from urllib.parse import quote, urlsplit

MAX_LENGTH = 300  # of what is typed; the stored link is at most about 330 characters
_HOST = re.compile(r"(?:[a-z]{2,3}\.)?linkedin\.com")
# LinkedIn's custom names: 3 to 100 letters, digits and hyphens; older ones have "_" too.
_NAME = re.compile(r"(?:[A-Za-z0-9_-]|%[0-9A-Fa-f]{2}){3,100}")
_PATH = re.compile(r"/in/([^/]+)/?", re.IGNORECASE)
_SCHEME = re.compile(r"[a-z][a-z0-9+.-]*://", re.IGNORECASE)  # only at the start, not in the query


def normalize(typed: str) -> str | None:
    """The link in its one form, or None if it is no link to a LinkedIn profile."""
    text = typed.strip()
    if not text or len(text) > MAX_LENGTH or any(c.isspace() for c in text):
        return None
    if not _SCHEME.match(text):
        text = "https://" + text
    try:
        parts = urlsplit(text)
        port = parts.port
    except ValueError:  # a port that is no number
        return None
    if parts.scheme.lower() not in ("http", "https") or port is not None:
        return None
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        return None
    if not _HOST.fullmatch(parts.netloc.lower()):
        return None
    path = _PATH.fullmatch(parts.path)
    if path is None:
        return None
    # letters beyond ASCII as LinkedIn writes them (UTF-8, %XX); everything else stays as typed
    name = "".join(quote(c) if ord(c) > 127 else c for c in path[1])
    if not _NAME.fullmatch(name):
        return None
    return f"https://www.linkedin.com/in/{name}"
