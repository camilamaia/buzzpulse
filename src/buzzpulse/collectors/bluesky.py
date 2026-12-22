"""Bluesky mention collector.

Uses the public API (no key) at api.bsky.app: app.bsky.feed.searchPosts for the
posts and app.bsky.actor.getProfiles for the author's follower count. Returns the
same normalized record as the other collectors.

Usage:
    python3 collectors/bluesky.py                      # last 7 days, table
    python3 collectors/bluesky.py --since 2026-12-06   # from a date
    python3 collectors/bluesky.py --json out.json      # also write JSON
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path

API = "https://api.bsky.app/xrpc"
USER_AGENT = "buzzpulse/0.1"
# searchPosts takes one query at a time; one per term, deduplicated by uri. The terms
# and the optional link domain are the topic's (topics.py).
EMBED_KEYS = ("uri", "title", "description", "alt")  # what the search matches on besides the text


class FetchError(Exception):
    """The API returned an error or the retries ran out."""


def get(method: str, **params) -> dict:
    """Call an XRPC method and return its JSON; retry on 429."""
    url = f"{API}/{method}?{urllib.parse.urlencode(params, doseq=True)}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 2:
                time.sleep(5)
                continue
            raise FetchError(f"HTTP {e.code} at {url}: {e.read()[:300]!r}") from e
    raise FetchError(f"failed after 3 attempts: {url}")


def search(since: datetime, **filters) -> list[dict]:
    """Page through searchPosts since `since` and return every raw post (or the newest ones, when paging is refused)."""
    posts, cursor = [], None
    while True:
        try:
            page = get(
                "app.bsky.feed.searchPosts",
                sort="latest",
                limit=100,
                since=since.strftime("%Y-%m-%dT%H:%M:%SZ"),
                **filters,
                **({"cursor": cursor} if cursor else {}),
            )
        except FetchError as e:
            if not cursor:
                raise
            # The public search refuses to page some queries (HTTP 403 "forbidden by
            # administrative rules"). Keep the newest posts: a run every few minutes
            # never needs more than the first page.
            print(f"bluesky {filters.get('q')}: kept the newest {len(posts)}, next page refused: {str(e)[:80]}", file=sys.stderr)
            return posts
        posts.extend(page.get("posts", []))
        cursor = page.get("cursor")
        if not cursor or not page.get("posts"):
            return posts


def followers_by_did(dids: Sequence[str]) -> dict[str, int]:
    """Follower count per author, in batches of 25 (the getProfiles limit)."""
    out: dict[str, int] = {}
    for i in range(0, len(dids), 25):
        batch = dids[i : i + 25]
        for p in get("app.bsky.actor.getProfiles", actors=batch).get("profiles", []):
            out[p["did"]] = p.get("followersCount", 0)
    return out


def embed_text(record: dict) -> str:
    """What the post carries besides its text: link URLs, the link card's title and description, the images' alt texts.

    The search matches on these too, so a post can come back without naming the topic
    in its text; the topic's exclude pattern (topics.py) is checked on them as well.
    """
    found: list[str] = []

    def walk(node: object) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                if k in EMBED_KEYS and isinstance(v, str):
                    found.append(v)
                else:
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(record.get("embed"))
    walk(record.get("facets"))
    return " ".join(found)


def normalize(p: dict, followers: dict[str, int]) -> dict:
    """Convert a raw API post into the collectors' normalized record."""
    author = p["author"]
    rkey = p["uri"].rsplit("/", 1)[-1]
    record = p.get("record", {})
    return {
        "source": "bluesky",
        "url": f"https://bsky.app/profile/{author['handle']}/post/{rkey}",
        "author": author.get("displayName") or author["handle"],
        "handle": f"@{author['handle']}",
        "author_followers": followers.get(author["did"], 0),
        "text": record.get("text", ""),
        "posted_at": record.get("createdAt") or p.get("indexedAt"),
        "likes": p.get("likeCount", 0),
        "reposts": p.get("repostCount", 0) + p.get("quoteCount", 0),
        "comments": p.get("replyCount", 0),
        "views": None,
        "extra": {
            "did": author["did"],
            "uri": p["uri"],
            "is_reply": "reply" in record,
            "langs": record.get("langs"),
            "embed_text": embed_text(record),
        },
    }


def fetch(since: datetime, queries: Sequence[str], domain: str | None = None) -> list[dict]:
    """Mentions since `since` for the `queries` (and posts linking to `domain`), deduplicated, with each author's follower count."""
    seen: dict[str, dict] = {}
    for q in queries:
        for p in search(since, q=q):
            seen.setdefault(p["uri"], p)
    if domain:
        for p in search(since, q=domain, domain=domain):
            seen.setdefault(p["uri"], p)
    followers = followers_by_did(sorted({p["author"]["did"] for p in seen.values()}))
    return [normalize(p, followers) for p in seen.values()]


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
    mentions = fetch(since, topic.bluesky, topic.bluesky_domain)
    mentions.sort(key=lambda m: (m["author_followers"], m["likes"]), reverse=True)

    if args.json:
        Path(args.json).write_text(json.dumps(mentions, ensure_ascii=False, indent=2))

    print(f"{len(mentions)} posts since {since.date()}\n")
    print("| Author | Followers | Likes | Reposts | Replies | Date | Text | Link |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for m in mentions:
        print(
            f"| {m['handle']} | {m['author_followers']} | {m['likes']} | {m['reposts']} | {m['comments']} | "
            f"{m['posted_at'][:10]} | {one_line(m['text'], 90)} | {m['url']} |"
        )


if __name__ == "__main__":
    try:
        main()
    except FetchError as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        sys.exit(130)
