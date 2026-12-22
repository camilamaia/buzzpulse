"""Hacker News mention collector, through the Algolia API (no key).

Searches stories and comments, and brings the author's karma as a reach proxy.

Usage:
    python3 collectors/hackernews.py                      # last 7 days, table
    python3 collectors/hackernews.py --since 2026-12-06   # from a date
    python3 collectors/hackernews.py --json out.json      # also write JSON
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path

API = "https://hn.algolia.com/api/v1"
USER_AGENT = "buzzpulse/0.1"
# Algolia also matches loose words; fetch() keeps only what matches the topic's pattern (topics.py).


class FetchError(Exception):
    """The API returned an error."""


def get(path: str, **params) -> dict:
    """GET an API path and return its JSON."""
    url = f"{API}/{path}" + (f"?{urllib.parse.urlencode(params)}" if params else "")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        raise FetchError(f"HTTP {e.code} at {url}: {e.read()[:300]!r}") from e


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


def strip_html(s: str) -> str:
    """Remove tags and unescape HTML entities."""
    return html.unescape(re.sub(r"<[^>]+>", " ", s or "")).strip()


def normalize(h: dict, karma: dict[str, int]) -> dict:
    """Convert an Algolia hit into the collectors' normalized record."""
    is_story = "story" in h.get("_tags", [])
    text = h.get("title") or ""
    body = strip_html(h.get("story_text") or h.get("comment_text") or "")
    if body:
        text = (text + "\n\n" + body).strip() if text else body
    return {
        "source": "hackernews",
        "url": f"https://news.ycombinator.com/item?id={h['objectID']}",
        "author": h.get("author") or "",
        "handle": h.get("author") or "",
        "author_followers": karma.get(h.get("author"), 0),
        "text": text[:600],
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
            haystack = " ".join(filter(None, [h.get("title"), h.get("story_text"), h.get("comment_text"), h.get("url")]))
            if pattern.search(haystack):
                seen.setdefault(h["objectID"], h)
    karma: dict[str, int] = {}
    for author in sorted({h.get("author") for h in seen.values() if h.get("author")}):
        try:
            karma[author] = get(f"users/{author}").get("karma", 0)
        except FetchError:
            karma[author] = 0  # deleted or unavailable profile: keep the hit without karma
    return [normalize(h, karma) for h in seen.values()]


def one_line(text: str, limit: int) -> str:
    """Text for the table: no control characters (newlines included) and no pipes."""
    return re.sub(r"[\x00-\x1f\x7f]+", " ", text).replace("|", "\\|")[:limit]


def main() -> None:
    """Command line: print the table and, with --json, write the records."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from topics import cli_topic  # noqa: E402  (the terms come from the environment; see topics.py)

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--since", help="earliest date, YYYY-MM-DD (default: 7 days ago)")
    ap.add_argument("--topic", help="topic of TOPICS whose terms to search (default: the first)")
    ap.add_argument("--json", help="write the normalized records to this file")
    args = ap.parse_args()
    topic = cli_topic(args.topic)

    since = (
        datetime.fromisoformat(args.since).replace(tzinfo=timezone.utc)
        if args.since
        else datetime.now(timezone.utc) - timedelta(days=7)
    )
    mentions = fetch(since, topic.hackernews, topic.pattern)
    mentions.sort(key=lambda m: (m["comments"], m["author_followers"]), reverse=True)

    if args.json:
        Path(args.json).write_text(json.dumps(mentions, ensure_ascii=False, indent=2))

    print(f"{len(mentions)} items since {since.date()}\n")
    print("| Kind | Author | Followers | Replies | Date | Text | Link |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for m in mentions:
        print(
            f"| {m['extra']['kind']} | {m['handle']} | {m['author_followers']} | {m['comments']} | "
            f"{m['posted_at'][:10]} | {one_line(m['text'], 90)} | {m['url']} |"
        )


if __name__ == "__main__":
    try:
        main()
    except FetchError as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        sys.exit(130)
