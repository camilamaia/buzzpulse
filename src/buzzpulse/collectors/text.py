"""External text made safe for a table or a record: no control characters, no tags."""

from __future__ import annotations

import html
import re

__all__ = ["one_line", "strip_html"]


def one_line(text: str, limit: int) -> str:
    """Text for the table: no control characters (newlines included) and no pipes."""
    return re.sub(r"[\x00-\x1f\x7f]+", " ", text).replace("|", "\\|")[:limit]


def strip_html(s: str, sep: str = "") -> str:
    """Remove the tags, each replaced by `sep`, and unescape the HTML entities."""
    return html.unescape(re.sub(r"<[^>]+>", sep, s or "")).strip()
