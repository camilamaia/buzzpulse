"""Mastodon mention collector, through public hashtag timelines (no key).

Mastodon has no global text search without login, so coverage comes from the
hashtags, queried on several instances (each one only knows what it federated).

Usage:
    uv run -m buzzpulse.collectors.mastodon                      # last 7 days, table
    uv run -m buzzpulse.collectors.mastodon --since 2026-12-06   # from a date
    uv run -m buzzpulse.collectors.mastodon --json out.json      # also write JSON
"""

from __future__ import annotations

import re
import sys
import urllib.parse
from collections.abc import Sequence
from datetime import datetime

from buzzpulse.collectors import cli
from buzzpulse.collectors.http import get_json
from buzzpulse.collectors.text import one_line, strip_html, visible
from buzzpulse.env import env_list
from buzzpulse.errors import FetchError

__all__ = [
    "DEFAULT_INSTANCES",
    "TABLE",
    "fetch",
    "get",
    "instances",
    "main",
    "normalize",
    "status_text",
    "tag_timeline",
]

# MASTODON_INSTANCES overrides. Some instances (infosec.exchange, mstdn.social, hachyderm.io) require
# login on the hashtag timeline (422); their posts arrive federated through the others.
DEFAULT_INSTANCES = ("mastodon.social", "fosstodon.org", "mastodon.online")


def instances() -> tuple[str, ...]:
    """Read the instances of MASTODON_INSTANCES."""
    return env_list("MASTODON_INSTANCES", DEFAULT_INSTANCES)


def get(instance: str, path: str, **params) -> list | dict:
    """GET an API path on an instance and return its JSON."""
    return get_json(
        f"https://{instance}{path}" + (f"?{urllib.parse.urlencode(params)}" if params else "")
    )


def tag_timeline(instance: str, tag: str, since: datetime) -> list[dict]:
    """Statuses for a hashtag on one instance, paging backwards until `since`.

    An instance that is down does not take the others with it: the error goes to
    stderr and the function returns what it got.
    """
    out, max_id = [], None
    while True:
        try:
            page = get(
                instance,
                f"/api/v1/timelines/tag/{tag}",
                limit=40,
                **({"max_id": max_id} if max_id else {}),
            )
        except FetchError as e:
            print(f"{instance} #{tag}: {e}", file=sys.stderr)
            return out
        if not page:
            return out
        for s in page:
            if datetime.fromisoformat(s["created_at"].replace("Z", "+00:00")) < since:
                return out
            out.append(s)
        max_id = page[-1]["id"]


def status_text(content: str) -> str:
    """Convert the status HTML into text, keeping paragraphs and line breaks."""
    s = re.sub(r"</p>\s*<p>", "\n\n", content or "")
    s = re.sub(r"<br\s*/?>", "\n", s)
    return visible(strip_html(s))


def normalize(s: dict) -> dict:
    """Convert an API status into the collectors' normalized record."""
    acct = s["account"]
    handle = (
        acct["acct"]
        if "@" in acct["acct"]
        else f"{acct['acct']}@{urllib.parse.urlparse(acct['url']).netloc}"
    )
    return {
        "source": "mastodon",
        "url": s.get("url") or s.get("uri"),
        "author": acct.get("display_name") or acct["username"],
        "handle": f"@{handle}",
        "author_followers": acct.get("followers_count", 0),
        "text": status_text(s.get("content")),
        "posted_at": s["created_at"],
        "likes": s.get("favourites_count", 0),
        "reposts": s.get("reblogs_count", 0),
        "comments": s.get("replies_count", 0),
        "views": None,
        "extra": {
            "tags": [t["name"] for t in s.get("tags", [])],
            "language": s.get("language"),
            "is_reply": bool(s.get("in_reply_to_id")),
        },
    }


def fetch(since: datetime, tags: Sequence[str], pattern: re.Pattern) -> list[dict]:
    """Mentions since `since` across all instances and hashtags, deduplicated: text matches `pattern` or carries a tag."""
    seen: dict[str, dict] = {}
    for instance in instances():
        for tag in tags:
            for s in tag_timeline(instance, tag, since):
                m = normalize(s)
                if pattern.search(m["text"]) or any(t in tags for t in m["extra"]["tags"]):
                    seen.setdefault(m["url"], m)
    return list(seen.values())


TABLE = cli.Table(
    noun="posts",
    columns=("Author", "Followers", "Likes", "Reposts", "Replies", "Date", "Text", "Link"),
    cells=lambda m: (
        m["handle"],
        m["author_followers"],
        m["likes"],
        m["reposts"],
        m["comments"],
        m["posted_at"][:10],
        one_line(m["text"], 90),
        m["url"],
    ),
    sort_key=lambda m: (m["author_followers"], m["likes"]),
)


def main() -> None:
    """Command line: print the table and, with --json, write the records."""
    cli.run(__doc__, lambda topic, since, _args: fetch(since, topic.mastodon, topic.pattern), TABLE)


if __name__ == "__main__":
    main()
