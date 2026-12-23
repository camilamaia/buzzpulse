"""The rows of a topic's tab: the columns, a mention as a row and a row as a record, and the score.

Row 1 is the caption, row 2 the header, and from FIRST_ROW one row per mention.
Columns A:M are for the readers; N holds the key the monitor identifies the mention by
(the link the source gave) and O when it was sent to Slack (empty: still to send).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import UTC, datetime

from buzzpulse.clock import local_time, now_iso, with_tz

__all__ = [
    "AUTHOR",
    "FIRST_ROW",
    "FOLLOWERS",
    "FOUND",
    "HANDLE",
    "HEADER",
    "KEY",
    "LAST_COL",
    "LIKES",
    "NEWS_SOURCES",
    "POSTED",
    "REPLIES",
    "REPOSTS",
    "SCORE",
    "SENT",
    "SOURCE",
    "TEXT",
    "URL",
    "VIEWS",
    "handle_formula",
    "header",
    "metric_cells",
    "num",
    "pad",
    "profile_url",
    "row_record",
    "score",
    "score_formula",
    "to_row",
]

FIRST_ROW = 3  # row 1 caption, row 2 header
HEADER = [  # {tz} is the label of TIMEZONE
    "Found at ({tz})",
    "Posted at ({tz})",
    "Source",
    "Author",
    "Handle",
    "Followers",
    "Likes",
    "Reposts",
    "Replies",
    "Views",
    "Score",
    "Text",
    "URL",
    "Key",
    "Slack sent ({tz})",
]
(
    FOUND,
    POSTED,
    SOURCE,
    AUTHOR,
    HANDLE,
    FOLLOWERS,
    LIKES,
    REPOSTS,
    REPLIES,
    VIEWS,
    SCORE,
    TEXT,
    URL,
    KEY,
    SENT,
) = range(15)
LAST_COL = "O"
NEWS_SOURCES = {"googlenews", "bingnews"}


def score_formula(sep: str = ",", dec: str = ".") -> str:
    """Build the score() formula for K3, computed by the spreadsheet for the whole column with NOW() instead of 'today'.

    `sep` and `dec` are the argument and decimal separators of the spreadsheet's
    locale (Sheets.formula_separators()): "," and "." in en_US, ";" and "," in pt_BR.
    """
    return (
        f'=ARRAYFORMULA(IF(B3:B="";"";ROUND(LOG10(N(F3:F)+1)*1{dec}5'
        "+LOG10(N(G3:G)+2*N(I3:I)+3*N(H3:H)+N(J3:J)/100+1)"
        "-(NOW()-DATEVALUE(LEFT(B3:B;10)))/7;2)))"
    ).replace(";", sep)


def header() -> list[str]:
    """Row 2 of a data tab."""
    return with_tz(HEADER)


def score(m: dict) -> float:
    """log10(followers+1)*1.5 + log10(engagement+1) - days/7; the spreadsheet computes the same in column K."""
    followers = m.get("author_followers") or 0
    engagement = (
        (m.get("likes") or 0)
        + 2 * (m.get("comments") or 0)
        + 3 * (m.get("reposts") or 0)
        + (m.get("views") or 0) / 100
    )
    posted = datetime.fromisoformat(m["posted_at"].replace("Z", "+00:00"))
    days = max((datetime.now(UTC) - posted).total_seconds() / 86400, 0)
    return round(math.log10(followers + 1) * 1.5 + math.log10(engagement + 1) - days / 7, 2)


def profile_url(m: dict) -> str:
    """Where the handle points: the author's profile, or the outlet's site for news; "" when unknown."""
    handle = (m.get("handle") or "").strip()
    if not handle:
        return ""
    bare = handle.lstrip("@")
    source = m["source"]
    if source == "x":
        return f"https://x.com/{bare}"
    if source == "bluesky":
        return f"https://bsky.app/profile/{bare}"
    if source == "hackernews":
        return f"https://news.ycombinator.com/user?id={bare}"
    if source == "mastodon" and "@" in bare:
        user, instance = bare.split("@", 1)
        return f"https://{instance}/@{user}"
    if source == "discourse" and "@" in bare:
        user, forum = bare.split("@", 1)
        return f"https://{forum}/u/{user}"
    if source in NEWS_SOURCES:
        return f"https://{bare}"
    return ""


def _quoted(s: str) -> str:
    """Escape a string for a formula argument."""
    return s.replace('"', '""')


def handle_formula(m: dict, sep: str = ",") -> str:
    """Write the handle as a HYPERLINK formula to profile_url(); the plain handle when there is no link. `sep` separates the arguments."""
    handle = m.get("handle") or ""
    url = profile_url(m)
    if not url:
        return handle
    return f'=HYPERLINK("{_quoted(url)}"{sep}"{_quoted(handle)}")'


def num(v: object) -> object:
    """Turn a metric into a cell: None becomes an empty cell."""
    return "" if v is None else v


def metric_cells(m: dict) -> list:
    """Columns F:L of a mention: followers, likes, reposts, replies, views, K left to the formula (None is not written), text."""
    return [
        num(m.get("author_followers")),
        num(m.get("likes")),
        num(m.get("reposts")),
        num(m.get("comments")),
        num(m.get("views")),
        None,
        (m.get("text") or "")[:300],
    ]


def to_row(m: dict) -> list:
    """Spreadsheet row A:O of a new mention, as it reads back: the handle as text (the link formula goes separately), O empty (not sent)."""
    return [
        local_time((m.get("extra") or {}).get("found_at") or now_iso()),
        local_time(m["posted_at"]),
        m["source"],
        m.get("author") or "",
        m.get("handle") or "",
        *metric_cells(m),
        m["url"],
        m["url"],
        "",
    ]


def row_record(row: list) -> dict:
    """Turn a tab row back into the collectors' record, the one the Slack messages are built from."""
    return {
        "source": str(row[SOURCE]),
        "url": str(row[URL] or row[KEY]),
        "author": str(row[AUTHOR] or ""),
        "handle": str(row[HANDLE] or ""),
        "author_followers": row[FOLLOWERS],
        "text": str(row[TEXT] or ""),
        "posted_at": str(row[POSTED] or ""),
        "likes": row[LIKES],
        "reposts": row[REPOSTS],
        "comments": row[REPLIES],
        "views": row[VIEWS],
    }


def pad(row: Sequence) -> list:
    """Fill a row read from the tab to A:O."""
    return (list(row) + [""] * len(HEADER))[: len(HEADER)]
