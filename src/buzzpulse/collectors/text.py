"""External text made safe for a table or a record: no control characters, no tags."""

from __future__ import annotations

import html
import re

__all__ = ["one_line", "strip_html", "visible"]

# Characters that take no space and split a word: the soft hyphen, the Mongolian vowel
# separator, the zero-width space, the word joiner and the byte order mark. Not the
# zero-width joiner and non-joiner, which shape emoji sequences and some scripts.
INVISIBLE = re.compile("[\u00ad\u180e\u200b\u2060\ufeff]")


def one_line(text: str, limit: int) -> str:
    """Text for the table: no control characters (newlines included) and no pipes."""
    return re.sub(r"[\x00-\x1f\x7f]+", " ", text).replace("|", "\\|")[:limit]


def visible(text: str) -> str:
    """Text without the invisible characters that split a word.

    A zero-width space inside a domain (acme.<U+200B>io) keeps a network from
    linking it, and would keep the topic's patterns from matching it: the regex
    whitespace class does not match it, and a word boundary falls on each side of it.
    """
    return INVISIBLE.sub("", text or "")


def strip_html(s: str, sep: str = "") -> str:
    """Remove the tags, each replaced by `sep`, and unescape the HTML entities."""
    return html.unescape(re.sub(r"<[^>]+>", sep, s or "")).strip()
