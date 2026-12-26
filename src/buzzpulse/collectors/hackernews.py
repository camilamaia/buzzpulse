"""Hacker News mention collector, through the Algolia API (no key).

Searches stories and comments, and brings the author's karma as a reach proxy.

Usage:
    uv run -m buzzpulse.collectors.hackernews                      # last 7 days, table
    uv run -m buzzpulse.collectors.hackernews --since 2026-12-06   # from a date
    uv run -m buzzpulse.collectors.hackernews --json out.json      # also write JSON
"""

from __future__ import annotations

import re
import urllib.parse
from collections.abc import Sequence
from datetime import datetime

from buzzpulse.collectors import cli
from buzzpulse.collectors.http import get_json
from buzzpulse.collectors.text import one_line, strip_html, visible
from buzzpulse.errors import FetchError

__all__ = ["API", "TABLE", "fetch", "get", "main", "normalize", "search"]

API = "https://hn.algolia.com/api/v1"
# Algolia also matches loose words; fetch() keeps only what matches the topic's pattern (topics.py).


def get(path: str, **params) -> dict:
    """GET an API path and return its JSON."""
    return get_json(f"{API}/{path}" + (f"?{urllib.parse.urlencode(params)}" if params else ""))


def search(query: str, since: datetime) -> list[dict]:
    """Page through search_by_date (stories and comments) since `since`."""
    hits, page = [], 0
    while True:
        data = get(
            "search_by_date",
            query=query,
            tags="(story,comment)",
            numericFilters=f"created_at_i>{int(since.timestamp())}",
            hitsPerPage=100,
            page=page,
        )
        hits.extend(data.get("hits", []))
        page += 1
        if page >= data.get("nbPages", 0):
            return hits


def normalize(h: dict, karma: dict[str, int]) -> dict:
    """Convert an Algolia hit into the collectors' normalized record."""
    is_story = "story" in h.get("_tags", [])
    text = h.get("title") or ""
    body = strip_html(h.get("story_text") or h.get("comment_text") or "", sep=" ")
    if body:
        text = (text + "\n\n" + body).strip() if text else body
    return {
        "source": "hackernews",
        "url": f"https://news.ycombinator.com/item?id={h['objectID']}",
        "author": h.get("author") or "",
        "handle": h.get("author") or "",
        "author_followers": karma.get(h.get("author"), 0),
        "text": visible(text)[:600],
        "posted_at": h.get("created_at"),
        "likes": h.get("points") or 0,
        "reposts": 0,
        "comments": h.get("num_comments") or 0,
        "views": None,
        "extra": {
            "kind": "story" if is_story else "comment",
            "story_id": h.get("story_id"),
            "story_title": h.get("story_title") or h.get("title"),
            "link_url": h.get("url"),
        },
    }


def fetch(since: datetime, queries: Sequence[str], pattern: re.Pattern) -> list[dict]:
    """Mentions since `since` that match `pattern`, with each author's karma."""
    seen: dict[str, dict] = {}
    for q in queries:
        for h in search(q, since):
            haystack = " ".join(
                filter(
                    None, [h.get("title"), h.get("story_text"), h.get("comment_text"), h.get("url")]
                )
            )
            if pattern.search(haystack):
                seen.setdefault(h["objectID"], h)
    karma: dict[str, int] = {}
    for author in sorted({h.get("author") for h in seen.values() if h.get("author")}):
        try:
            karma[author] = get(f"users/{author}").get("karma", 0)
        except FetchError:
            karma[author] = 0  # deleted or unavailable profile: keep the hit without karma
    return [normalize(h, karma) for h in seen.values()]


TABLE = cli.Table(
    noun="items",
    columns=("Kind", "Author", "Followers", "Replies", "Date", "Text", "Link"),
    cells=lambda m: (
        m["extra"]["kind"],
        m["handle"],
        m["author_followers"],
        m["comments"],
        m["posted_at"][:10],
        one_line(m["text"], 90),
        m["url"],
    ),
    sort_key=lambda m: (m["comments"], m["author_followers"]),
)


def main() -> None:
    """Command line: print the table and, with --json, write the records."""
    cli.run(
        __doc__, lambda topic, since, _args: fetch(since, topic.hackernews, topic.pattern), TABLE
    )


if __name__ == "__main__":
    main()
