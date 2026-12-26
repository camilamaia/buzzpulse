"""News collector through the Google News search RSS (no key).

There is no engagement or follower count; reach comes from the outlet. The record
carries the outlet name in author and its domain in handle, to weight later. Google
links through a redirect, not to the article: resolve_url() turns one into the
other, which the Slack sink does when a mention is sent.

Usage:
    uv run -m buzzpulse.collectors.googlenews                      # last 7 days, table
    uv run -m buzzpulse.collectors.googlenews --since 2026-12-06   # from a date
    uv run -m buzzpulse.collectors.googlenews --json out.json      # also write JSON
"""

from __future__ import annotations

import base64
import json
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

from buzzpulse.collectors import cli
from buzzpulse.collectors.http import TIMEOUT
from buzzpulse.collectors.rss import fetch_items
from buzzpulse.collectors.text import one_line, visible
from buzzpulse.env import env_list

__all__ = [
    "DEFAULT_EDITIONS",
    "RSS",
    "TABLE",
    "editions",
    "feed",
    "fetch",
    "main",
    "normalize",
    "resolve_url",
]

RSS = "https://news.google.com/rss/search"
# Google News editions, from GOOGLE_NEWS_EDITIONS: each one indexes different outlets.
# An entry is hl (en-US: gl US, ceid US:en) or hl/gl/ceid when the derived values are not right.
DEFAULT_EDITIONS = ("en-US",)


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


def feed(query: str, hl: str, gl: str, ceid: str) -> list[ET.Element]:
    """Items of the search RSS for one query in one edition."""
    return fetch_items(
        f"{RSS}?{urllib.parse.urlencode({'q': query, 'hl': hl, 'gl': gl, 'ceid': ceid})}"
    )


def normalize(item: ET.Element, edition: str, pattern: re.Pattern) -> dict:
    """Convert an RSS item into the collectors' normalized record."""
    title = visible(item.findtext("title"))
    source = item.find("source")
    source_name = source.text if source is not None else ""
    source_url = source.get("url", "") if source is not None else ""
    domain = urllib.parse.urlparse(source_url).netloc.removeprefix("www.")
    # Google appends " - Outlet" to the title; drop it so author is not duplicated.
    if source_name and title.endswith(f" - {source_name}"):
        title = title[: -len(source_name) - 3]
    published = parsedate_to_datetime(item.findtext("pubDate")).astimezone(UTC)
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
        "extra": {
            "edition": edition,
            "guid": item.findtext("guid"),
            "topic_in_title": bool(pattern.search(title)),
        },
    }


def fetch(
    since: datetime, queries: Sequence[str], relevant: re.Pattern, pattern: re.Pattern
) -> list[dict]:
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


# ---------- from the redirect link to the article link ----------

REDIRECT = re.compile(r"https?://news\.google\.com/rss/articles/([^/?#]+)")
RESOLVED: dict[str, str] = {}  # redirect link -> direct link, for this process
BROWSER_UA = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 Chrome/120 Safari/537.36"
}


def _http(url: str, data: bytes | None = None, headers: dict | None = None) -> str:
    req = urllib.request.Request(url, data=data, headers={**BROWSER_UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return resp.read().decode("utf-8", "replace")


def _from_b64(gn_id: str) -> str | None:
    """Old ids carry the URL in base64; new ones do not."""
    try:
        raw = base64.urlsafe_b64decode(gn_id + "=" * (-len(gn_id) % 4))
    except ValueError:  # binascii.Error is a ValueError
        return None
    m = re.search(
        rb"(https?://[!#-~]+)", raw
    )  # printable ASCII only: the id puts protobuf bytes right after the URL
    return m.group(1).decode() if m else None


def _from_batch(gn_id: str) -> str | None:
    """Make the same call the Google News page makes to redirect (batchexecute)."""
    page = _http(f"https://news.google.com/rss/articles/{gn_id}?oc=5")
    sg = re.search(r'data-n-a-sg="([^"]+)"', page)
    ts = re.search(r'data-n-a-ts="([^"]+)"', page)
    if not (sg and ts):
        return None
    inner = json.dumps(
        [
            "garturlreq",
            [
                [
                    "en-US",
                    "US",
                    ["FINANCE_TOP_INDICES", "WEB_TEST_1_0_0"],
                    None,
                    None,
                    1,
                    1,
                    "US:en",
                    None,
                    180,
                    None,
                    None,
                    None,
                    None,
                    None,
                    0,
                    None,
                    None,
                    [1608992183, 723341000],
                ],
                "en-US",
                "US",
                1,
                [2, 3, 4, 8],
                1,
                0,
                "655000234",
                0,
                0,
                None,
                0,
            ],
            gn_id,
            int(ts.group(1)),
            sg.group(1),
        ]
    )
    body = urllib.parse.urlencode(
        {"f.req": json.dumps([[["Fbv4je", inner, None, "generic"]]])}
    ).encode()
    resp = _http(
        "https://news.google.com/_/DotsSplashUi/data/batchexecute",
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"},
    )
    m = re.search(r'garturlres\\?",\\?"(https?://[^"\\]+)', resp)
    return m.group(1) if m else None


def resolve_url(url: str) -> str:
    """Replace a Google News redirect link with the direct link, cached in RESOLVED; any other link comes back as is."""
    m = REDIRECT.match(url)
    if not m:
        return url
    if url not in RESOLVED:
        gn_id = m.group(1)
        direct = _from_b64(gn_id)
        if not direct:
            try:
                direct = _from_batch(gn_id)
            except (
                OSError,
                ValueError,
            ) as e:  # network (HTTPError, URLError, timeout) or unexpected response
                print(f"google news: could not resolve {gn_id[:24]}…: {e}", file=sys.stderr)
        RESOLVED[url] = direct or url  # unresolved keeps the redirect; retried next time
        if not direct:
            return url
    return RESOLVED[url]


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
