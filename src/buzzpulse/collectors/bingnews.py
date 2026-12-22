"""News collector through the Bing News search RSS (no key).

Complements Google News: it indexes different outlets and returns the article's
real URL (Google only gives a redirect). No engagement; reach comes from the outlet.

Usage:
    python3 collectors/bingnews.py                      # last 7 days, table
    python3 collectors/bingnews.py --since 2026-12-06   # from a date
    python3 collectors/bingnews.py --json out.json      # also write JSON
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

RSS = "https://www.bing.com/news/search"
USER_AGENT = "buzzpulse/0.1"
MAX_FEED_BYTES = 5_000_000  # a search feed is tens of KB; anything above this is an anomaly
DEFAULT_MARKETS = ("en-US",)  # BING_NEWS_MARKETS overrides


def env_list(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    """Read a comma-separated variable as a tuple, blanks dropped; `default` when unset or empty."""
    items = tuple(s.strip() for s in os.environ.get(name, "").split(",") if s.strip())
    return items or default


def markets() -> tuple[str, ...]:
    """Read the markets of BING_NEWS_MARKETS."""
    return env_list("BING_NEWS_MARKETS", DEFAULT_MARKETS)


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


def feed(query: str, mkt: str) -> list[ET.Element]:
    """Items of the search RSS for one query in one market."""
    url = f"{RSS}?{urllib.parse.urlencode({'q': query, 'format': 'rss', 'mkt': mkt})}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            root = parse_xml(resp.read(MAX_FEED_BYTES))
    except urllib.error.HTTPError as e:
        raise FetchError(f"HTTP {e.code} at {url}: {e.read()[:300]!r}") from e
    return root.findall("./channel/item")


def real_url(link: str) -> str:
    """Bing wraps the article in apiclick.aspx?url=<real>."""
    qs = urllib.parse.parse_qs(urllib.parse.urlparse(link).query)
    return qs.get("url", [link])[0]


def source_of(item: ET.Element) -> str:
    """Outlet name, from the item's News:Source element."""
    for child in item:
        if child.tag.endswith("}Source"):
            return child.text or ""
    return ""


def normalize(item: ET.Element, mkt: str, pattern: re.Pattern) -> dict:
    """Convert an RSS item into the collectors' normalized record."""
    url = real_url(item.findtext("link") or "")
    title = item.findtext("title") or ""
    published = parsedate_to_datetime(item.findtext("pubDate")).astimezone(timezone.utc)
    return {
        "source": "bingnews",
        "url": url,
        "author": source_of(item),
        "handle": urllib.parse.urlparse(url).netloc.removeprefix("www."),
        "author_followers": None,
        "text": title,
        "posted_at": published.isoformat(),
        "likes": 0,
        "reposts": 0,
        "comments": 0,
        "views": None,
        "extra": {
            "market": mkt,
            "snippet": item.findtext("description") or "",
            "topic_in_title": bool(pattern.search(title)),
        },
    }


def fetch(since: datetime, queries: Sequence[str], relevant: re.Pattern, pattern: re.Pattern) -> list[dict]:
    """Articles since `since` across all markets, deduplicated: headline matches `relevant` or the snippet names `pattern`."""
    seen: dict[str, dict] = {}
    for q in queries:
        for mkt in markets():
            for item in feed(q, mkt):
                m = normalize(item, mkt, pattern)
                if datetime.fromisoformat(m["posted_at"]) < since:
                    continue
                if not relevant.search(m["text"]) and not pattern.search(m["extra"]["snippet"]):
                    continue
                seen.setdefault(m["url"], m)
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
