"""News collector through the Bing News search RSS (no key).

Complements Google News: it indexes different outlets and returns the article's
real URL (Google only gives a redirect). No engagement; reach comes from the outlet.

Usage:
    uv run -m buzzpulse.collectors.bingnews                      # last 7 days, table
    uv run -m buzzpulse.collectors.bingnews --since 2026-12-06   # from a date
    uv run -m buzzpulse.collectors.bingnews --json out.json      # also write JSON
"""

from __future__ import annotations

import re
import urllib.parse
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

from buzzpulse.collectors import cli
from buzzpulse.collectors.rss import fetch_items
from buzzpulse.collectors.text import one_line, visible
from buzzpulse.env import env_list

__all__ = [
    "DEFAULT_MARKETS",
    "RSS",
    "TABLE",
    "feed",
    "fetch",
    "main",
    "markets",
    "normalize",
    "real_url",
    "source_of",
]

RSS = "https://www.bing.com/news/search"
DEFAULT_MARKETS = ("en-US",)  # BING_NEWS_MARKETS overrides


def markets() -> tuple[str, ...]:
    """Read the markets of BING_NEWS_MARKETS."""
    return env_list("BING_NEWS_MARKETS", DEFAULT_MARKETS)


def feed(query: str, mkt: str) -> list[ET.Element]:
    """Items of the search RSS for one query in one market."""
    return fetch_items(f"{RSS}?{urllib.parse.urlencode({'q': query, 'format': 'rss', 'mkt': mkt})}")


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
    title = visible(item.findtext("title"))
    published = parsedate_to_datetime(item.findtext("pubDate")).astimezone(UTC)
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


def fetch(
    since: datetime, queries: Sequence[str], relevant: re.Pattern, pattern: re.Pattern
) -> list[dict]:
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


TABLE = cli.Table(
    noun="articles",
    columns=("Outlet", "Domain", "Date", "Title", "Link"),
    cells=lambda m: (
        m["author"],
        m["handle"],
        m["posted_at"][:10],
        one_line(m["text"], 100),
        m["url"],
    ),
    sort_key=lambda m: m["posted_at"],
)


def main() -> None:
    """Command line: print the table and, with --json, write the records."""
    cli.run(
        __doc__,
        lambda topic, since, _args: fetch(since, topic.news, topic.headline, topic.pattern),
        TABLE,
    )


if __name__ == "__main__":
    main()
