"""Mastodon mention collector, through public hashtag timelines (no key).

Mastodon has no global text search without login, so coverage comes from the
hashtags, queried on several instances (each one only knows what it federated).

Usage:
    python3 collectors/mastodon.py                      # last 7 days, table
    python3 collectors/mastodon.py --since 2026-12-06   # from a date
    python3 collectors/mastodon.py --json out.json      # also write JSON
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
# MASTODON_INSTANCES overrides. Some instances (infosec.exchange, mstdn.social, hachyderm.io) require
# login on the hashtag timeline (422); their posts arrive federated through the others.
DEFAULT_INSTANCES = ("mastodon.social", "fosstodon.org", "mastodon.online")


def env_list(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    """Read a comma-separated variable as a tuple, blanks dropped; `default` when unset or empty."""
    items = tuple(s.strip() for s in os.environ.get(name, "").split(",") if s.strip())
    return items or default


def instances() -> tuple[str, ...]:
    """Read the instances of MASTODON_INSTANCES."""
    return env_list("MASTODON_INSTANCES", DEFAULT_INSTANCES)


def get(instance: str, path: str, **params) -> list | dict:
    """GET an API path on an instance and return its JSON."""
    url = f"https://{instance}{path}" + (f"?{urllib.parse.urlencode(params)}" if params else "")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def tag_timeline(instance: str, tag: str, since: datetime) -> list[dict]:
    """Statuses for a hashtag on one instance, paging backwards until `since`.

    An instance that is down does not take the others with it: the error goes to
    stderr and the function returns what it got.
    """
    out, max_id = [], None
    while True:
        try:
            page = get(instance, f"/api/v1/timelines/tag/{tag}", limit=40, **({"max_id": max_id} if max_id else {}))
        except (OSError, ValueError) as e:  # HTTPError, URLError and timeout are OSError; bad JSON is ValueError
            print(f"{instance} #{tag}: {e}", file=sys.stderr)
            return out
        if not page:
            return out
        for s in page:
            if datetime.fromisoformat(s["created_at"].replace("Z", "+00:00")) < since:
                return out
            out.append(s)
        max_id = page[-1]["id"]


def strip_html(s: str) -> str:
    """Convert the status HTML into text, keeping paragraphs and line breaks."""
    s = re.sub(r"</p>\s*<p>", "\n\n", s or "")
    s = re.sub(r"<br\s*/?>", "\n", s)
    return html.unescape(re.sub(r"<[^>]+>", "", s)).strip()


def normalize(s: dict) -> dict:
    """Convert an API status into the collectors' normalized record."""
    acct = s["account"]
    handle = acct["acct"] if "@" in acct["acct"] else f"{acct['acct']}@{urllib.parse.urlparse(acct['url']).netloc}"
    return {
        "source": "mastodon",
        "url": s.get("url") or s.get("uri"),
        "author": acct.get("display_name") or acct["username"],
        "handle": f"@{handle}",
        "author_followers": acct.get("followers_count", 0),
        "text": strip_html(s.get("content")),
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
    mentions = fetch(since, topic.mastodon, topic.pattern)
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
    except KeyboardInterrupt:
        sys.exit(130)
