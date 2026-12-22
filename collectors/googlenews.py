"""News collector through the Google News search RSS (no key).

There is no engagement or follower count; reach comes from the outlet. The record
carries the outlet name in author and its domain in handle, to weight later.

Usage:
    python3 collectors/googlenews.py                      # last 7 days, table
    python3 collectors/googlenews.py --since 2026-12-06   # from a date
    python3 collectors/googlenews.py --json out.json      # also write JSON
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from xml.parsers import expat as pyexpat

RSS = "https://news.google.com/rss/search"
USER_AGENT = "buzzpulse/0.1"
MAX_FEED_BYTES = 5_000_000  # a search feed is tens of KB; anything above this is an anomaly
# Google News editions, from GOOGLE_NEWS_EDITIONS: each one indexes different outlets.
# An entry is hl (en-US: gl US, ceid US:en) or hl/gl/ceid when the derived values are not right.
DEFAULT_EDITIONS = ("en-US",)


def env_list(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    """Read a comma-separated variable as a tuple, blanks dropped; `default` when unset or empty."""
    items = tuple(s.strip() for s in os.environ.get(name, "").split(",") if s.strip())
    return items or default


def editions() -> tuple[tuple[str, str, str], ...]:
    """Read GOOGLE_NEWS_EDITIONS as (hl, gl, ceid) per edition."""
    out = []
    for entry in env_list("GOOGLE_NEWS_EDITIONS", DEFAULT_EDITIONS):
        parts = entry.split("/")
        if len(parts) == 3:
            out.append((parts[0], parts[1], parts[2]))
        else:
            lang, _, region = entry.partition("-")
            region = region or lang.upper()
            out.append((entry, region, f"{region}:{lang}"))
    return tuple(out)


class FetchError(Exception):
    """The feed returned an error or was malformed."""


def parse_xml(data: bytes) -> ET.Element:
    """Parse the feed while refusing DOCTYPE and entity declarations.

    The expat shipped with the macOS Python (2.2.8) predates 2.4.1 and blows up on
    nested entities ("billion laughs"). Legitimate RSS declares none, so an expat
    pass that aborts at the DOCTYPE guarantees the real parse never sees an entity.
    """

    def forbid(*_args: object) -> None:
        raise FetchError("feed with a DOCTYPE or entity declaration, refused")

    check = pyexpat.ParserCreate()
    check.StartDoctypeDeclHandler = forbid
    check.EntityDeclHandler = forbid
    try:
        check.Parse(data, True)
        return ET.fromstring(data)
    except (pyexpat.ExpatError, ET.ParseError) as e:
        raise FetchError(f"invalid XML: {e}") from e


def feed(query: str, hl: str, gl: str, ceid: str) -> list[ET.Element]:
    """Items of the search RSS for one query in one edition."""
    url = f"{RSS}?{urllib.parse.urlencode({'q': query, 'hl': hl, 'gl': gl, 'ceid': ceid})}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            root = parse_xml(resp.read(MAX_FEED_BYTES))
    except urllib.error.HTTPError as e:
        raise FetchError(f"HTTP {e.code} at {url}: {e.read()[:300]!r}") from e
    return root.findall("./channel/item")


def normalize(item: ET.Element, edition: str, pattern: re.Pattern) -> dict:
    """Convert an RSS item into the collectors' normalized record."""
    title = item.findtext("title") or ""
    source = item.find("source")
    source_name = source.text if source is not None else ""
    source_url = source.get("url", "") if source is not None else ""
    domain = urllib.parse.urlparse(source_url).netloc.removeprefix("www.")
    # Google appends " - Outlet" to the title; drop it so author is not duplicated.
    if source_name and title.endswith(f" - {source_name}"):
        title = title[: -len(source_name) - 3]
    published = parsedate_to_datetime(item.findtext("pubDate")).astimezone(timezone.utc)
    return {
        "source": "googlenews",
        "url": item.findtext("link") or "",
        "author": source_name,
        "handle": domain,
        "author_followers": None,
        "text": title,
        "posted_at": published.isoformat(),
        "likes": 0,
        "reposts": 0,
        "comments": 0,
        "views": None,
        "extra": {"edition": edition, "guid": item.findtext("guid"), "topic_in_title": bool(pattern.search(title))},
    }


def fetch(since: datetime, queries: Sequence[str], relevant: re.Pattern, pattern: re.Pattern) -> list[dict]:
    """Articles since `since` across all editions, deduplicated, only those whose headline matches `relevant`.

    Google also matches loose words, so `relevant` (the topic's headline pattern) decides;
    `pattern` only records whether the title names the topic exactly.
    """
    seen: dict[str, dict] = {}
    for q in queries:
        for hl, gl, ceid in editions():
            for item in feed(q, hl, gl, ceid):
                m = normalize(item, ceid, pattern)
                if datetime.fromisoformat(m["posted_at"]) < since or not relevant.search(m["text"]):
                    continue
                seen.setdefault(m["extra"]["guid"] or m["url"], m)
    return list(seen.values())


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
    mentions = fetch(since, topic.news, topic.headline, topic.pattern)
    mentions.sort(key=lambda m: m["posted_at"], reverse=True)

    if args.json:
        Path(args.json).write_text(json.dumps(mentions, ensure_ascii=False, indent=2))

    print(f"{len(mentions)} articles since {since.date()}\n")
    print("| Outlet | Domain | Date | Title | Link |")
    print("| --- | --- | --- | --- | --- |")
    for m in mentions:
        print(f"| {m['author']} | {m['handle']} | {m['posted_at'][:10]} | {one_line(m['text'], 100)} | {m['url']} |")


if __name__ == "__main__":
    try:
        main()
    except FetchError as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        sys.exit(130)
