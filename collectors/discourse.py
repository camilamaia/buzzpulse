"""Mention collector for Discourse forums (no key).

Any Discourse forum answers /search.json. The forums come from DISCOURSE_FORUMS;
pass --forum to add others for one run.

Usage:
    python3 collectors/discourse.py                        # last 7 days, table
    python3 collectors/discourse.py --since 2026-12-06     # from a date
    python3 collectors/discourse.py --forum meta.discourse.org
    python3 collectors/discourse.py --json out.json        # also write JSON
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path

USER_AGENT = "buzzpulse/0.1"
def env_list(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    """Read a comma-separated variable as a tuple, blanks dropped; `default` when unset or empty."""
    items = tuple(s.strip() for s in os.environ.get(name, "").split(",") if s.strip())
    return items or default


def forums() -> tuple[str, ...]:
    """Read the forums of DISCOURSE_FORUMS; empty when unset (the collector then has nothing to search)."""
    return env_list("DISCOURSE_FORUMS", ())


def get(forum: str, path: str, **params) -> dict:
    """GET a JSON path on the forum and return the result."""
    url = f"https://{forum}{path}" + (f"?{urllib.parse.urlencode(params)}" if params else "")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def strip_html(s: str) -> str:
    """Remove tags and unescape HTML entities."""
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


def search(forum: str, query: str, since: datetime) -> list[dict]:
    """Search posts, each with its topic (and views) attached.

    A forum that is down does not take the others with it: the error goes to stderr
    and the function returns empty. If the topic cannot be fetched, the post is kept
    without views.
    """
    try:
        data = get(forum, "/search.json", q=f"{query} after:{since.date() - timedelta(days=1)} order:latest")
    except (OSError, ValueError) as e:  # HTTPError, URLError and timeout are OSError; bad JSON is ValueError
        print(f"{forum}: {e}", file=sys.stderr)
        return []
    topics = {t["id"]: t for t in data.get("topics", [])}
    out = []
    for p in data.get("posts", []):
        topic = topics.get(p["topic_id"], {})
        if "views" not in topic:
            try:
                full = get(forum, f"/t/{p['topic_id']}.json")
                topic = {**topic, "views": full.get("views"), "posts_count": full.get("posts_count"),
                         "like_count": full.get("like_count"), "slug": full.get("slug"), "title": full.get("title")}
                topics[p["topic_id"]] = topic
            except (OSError, ValueError) as e:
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
        "text": strip_html(p.get("blurb")),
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


def fetch(since: datetime, queries: Sequence[str], pattern: re.Pattern, hosts: Sequence[str] | None = None) -> list[dict]:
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
    ap.add_argument("--forum", action="append", help="extra Discourse forum (repeatable)")
    ap.add_argument("--json", help="write the normalized records to this file")
    args = ap.parse_args()
    topic = cli_topic(args.topic)

    since = (
        datetime.fromisoformat(args.since).replace(tzinfo=timezone.utc)
        if args.since
        else datetime.now(timezone.utc) - timedelta(days=7)
    )
    mentions = fetch(since, topic.discourse, topic.pattern, [*forums(), *(args.forum or [])])
    mentions.sort(key=lambda m: (m["views"] or 0, m["likes"]), reverse=True)

    if args.json:
        Path(args.json).write_text(json.dumps(mentions, ensure_ascii=False, indent=2))

    print(f"{len(mentions)} posts since {since.date()}\n")
    print("| Forum | Author | Views | Likes | Replies | Date | Topic | Link |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for m in mentions:
        print(
            f"| {m['extra']['forum']} | {m['handle'].split('@')[0]} | {m['views'] or '?'} | {m['likes']} | {m['comments']} | "
            f"{m['posted_at'][:10]} | {one_line(m['extra']['topic_title'] or '', 80)} | {m['url']} |"
        )


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
