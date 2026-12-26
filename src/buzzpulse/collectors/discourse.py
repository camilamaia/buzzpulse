"""Mention collector for Discourse forums (no key).

Any Discourse forum answers /search.json. The forums come from DISCOURSE_FORUMS;
pass --forum to add others for one run.

Usage:
    uv run -m buzzpulse.collectors.discourse                        # last 7 days, table
    uv run -m buzzpulse.collectors.discourse --since 2026-12-06     # from a date
    uv run -m buzzpulse.collectors.discourse --forum meta.discourse.org
    uv run -m buzzpulse.collectors.discourse --json out.json        # also write JSON
"""

from __future__ import annotations

import argparse
import re
import sys
import urllib.parse
from collections.abc import Sequence
from datetime import datetime, timedelta

from buzzpulse.collectors import cli
from buzzpulse.collectors.http import get_json
from buzzpulse.collectors.text import one_line, strip_html, visible
from buzzpulse.env import env_list
from buzzpulse.errors import FetchError
from buzzpulse.topics import Topic

__all__ = ["TABLE", "fetch", "forums", "get", "main", "normalize", "search"]


def forums() -> tuple[str, ...]:
    """Read the forums of DISCOURSE_FORUMS; empty when unset (the collector then has nothing to search)."""
    return env_list("DISCOURSE_FORUMS", ())


def get(forum: str, path: str, **params) -> dict:
    """GET a JSON path on the forum and return the result."""
    url = f"https://{forum}{path}" + (f"?{urllib.parse.urlencode(params)}" if params else "")
    return get_json(url, headers={"Accept": "application/json"})


def search(forum: str, query: str, since: datetime) -> list[dict]:
    """Search posts, each with its topic (and views) attached.

    A forum that is down does not take the others with it: the error goes to stderr
    and the function returns empty. If the topic cannot be fetched, the post is kept
    without views.
    """
    try:
        data = get(
            forum,
            "/search.json",
            q=f"{query} after:{since.date() - timedelta(days=1)} order:latest",
        )
    except FetchError as e:
        print(f"{forum}: {e}", file=sys.stderr)
        return []
    topics = {t["id"]: t for t in data.get("topics", [])}
    out = []
    for p in data.get("posts", []):
        topic = topics.get(p["topic_id"], {})
        if "views" not in topic:
            try:
                full = get(forum, f"/t/{p['topic_id']}.json")
                topic = {
                    **topic,
                    "views": full.get("views"),
                    "posts_count": full.get("posts_count"),
                    "like_count": full.get("like_count"),
                    "slug": full.get("slug"),
                    "title": full.get("title"),
                }
                topics[p["topic_id"]] = topic
            except FetchError as e:
                print(f"{forum} topic {p['topic_id']}: {e}", file=sys.stderr)
        out.append({"forum": forum, "post": p, "topic": topic})
    return out


def normalize(r: dict) -> dict:
    """Convert a post (with forum and topic) into the collectors' normalized record."""
    p, t, forum = r["post"], r["topic"], r["forum"]
    return {
        "source": "discourse",
        "url": f"https://{forum}/t/{t.get('slug', 'topic')}/{p['topic_id']}/{p['post_number']}",
        "author": p.get("name") or p["username"],
        "handle": f"{p['username']}@{forum}",
        "author_followers": None,
        "text": visible(strip_html(p.get("blurb"))),
        "posted_at": p["created_at"],
        "likes": p.get("like_count", 0),
        "reposts": 0,
        "comments": max((t.get("posts_count") or 1) - 1, 0),
        "views": t.get("views"),
        "extra": {
            "forum": forum,
            "topic_title": t.get("title"),
            "topic_id": p["topic_id"],
            "post_number": p["post_number"],
            "is_topic_start": p["post_number"] == 1,
        },
    }


def fetch(
    since: datetime, queries: Sequence[str], pattern: re.Pattern, hosts: Sequence[str] | None = None
) -> list[dict]:
    """Mentions since `since` across the forums (`hosts`, default DISCOURSE_FORUMS), deduplicated, only those whose post or topic title matches `pattern`."""
    seen: dict[str, dict] = {}
    for forum in forums() if hosts is None else hosts:
        for q in queries:
            for r in search(forum, q, since):
                m = normalize(r)
                if datetime.fromisoformat(m["posted_at"].replace("Z", "+00:00")) < since:
                    continue
                if not pattern.search(m["text"] + " " + (m["extra"]["topic_title"] or "")):
                    continue
                seen.setdefault(m["url"], m)
    return list(seen.values())


TABLE = cli.Table(
    noun="posts",
    columns=("Forum", "Author", "Views", "Likes", "Replies", "Date", "Topic", "Link"),
    cells=lambda m: (
        m["extra"]["forum"],
        m["handle"].split("@")[0],
        m["views"] or "?",
        m["likes"],
        m["comments"],
        m["posted_at"][:10],
        one_line(m["extra"]["topic_title"] or "", 80),
        m["url"],
    ),
    sort_key=lambda m: (m["views"] or 0, m["likes"]),
)


def _forum_argument(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--forum", action="append", help="extra Discourse forum (repeatable)")


def _fetch_for(topic: Topic, since: datetime, args: argparse.Namespace) -> list[dict]:
    return fetch(since, topic.discourse, topic.pattern, [*forums(), *(args.forum or [])])


def main() -> None:
    """Command line: print the table and, with --json, write the records."""
    cli.run(__doc__, _fetch_for, TABLE, _forum_argument)


if __name__ == "__main__":
    main()
