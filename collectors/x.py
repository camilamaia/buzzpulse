#!/usr/bin/env python3
"""Mentions on X, recent search, pay-per-use.

monitor.py calls scan() every --x-interval seconds and keeps the since_id in the
spreadsheet. On its own, the command line only counts:

  python3 collectors/x.py count                   # how many posts the topic's query has per day (US$ 0.005 per call)
  python3 collectors/x.py --topic other count     # same, for another topic of TOPICS

X_BEARER_TOKEN comes from the environment or from the .env at the repo root. Stdlib only.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

API = "https://api.x.com/2"
ROOT = Path(__file__).resolve().parent.parent
RECENT = timedelta(days=7) - timedelta(minutes=5)  # the recent search and counts reach back 7 days at most


class FetchError(Exception):
    """No token, or the API returned an error and the retries ran out."""


def token() -> str:
    """App bearer token, from the environment (monitor.py and the command lines load the .env)."""
    t = os.environ.get("X_BEARER_TOKEN")
    if not t:
        raise FetchError("set X_BEARER_TOKEN (Keys and tokens of the app, in the X developer console)")
    return t


def get(path: str, params: dict) -> dict:
    """Authenticated GET on the v2 API; waits out the rate limit and retries on 5xx."""
    url = f"{API}{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token()}"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            if e.code == 429:
                wait = int(e.headers.get("x-rate-limit-reset", time.time() + 60)) - time.time()
                print(f"rate limit, waiting {max(wait, 5):.0f}s", file=sys.stderr)
                time.sleep(max(wait, 5))
                continue
            if e.code >= 500:
                time.sleep(10 * (attempt + 1))
                continue
            raise FetchError(f"HTTP {e.code} at {path}: {body[:300]}") from e
    raise FetchError(f"gave up on {path} after 3 attempts")


def cmd_count(args: argparse.Namespace) -> None:
    """How many posts the topic's query has per day since its X start time (default: the last 7 days), and the cost estimate."""
    start = args.topic.x_start or utc_iso(datetime.now(timezone.utc) - RECENT)
    data = get("/tweets/counts/recent", {"query": args.topic.x, "granularity": "day", "start_time": start})
    total = 0
    for row in data.get("data", []):
        print(f"{row['start'][:10]}  {row['tweet_count']:>6}")
        total += row["tweet_count"]
    print(f"total       {total:>6}   (~US$ {total * 0.005:.2f} in posts, plus profiles)")


def utc_iso(dt: datetime) -> str:
    """Format a datetime as the API wants it: YYYY-MM-DDTHH:MM:SSZ."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def scan(query: str, since_id: str | None, start_time: str | None = None) -> tuple[list[dict], str | None]:
    """One scan of `query`: page until exhausted and return (new posts, newest id).

    With a since_id it continues from there; without one it starts at `start_time`
    (within the last 7 days), else 10 minutes ago. The newest id is the next since_id;
    None when nothing came.
    """
    params = {
        "query": query,
        "max_results": 100,
        "tweet.fields": "created_at,public_metrics,author_id,lang,conversation_id,entities",
        "expansions": "author_id",
        "user.fields": "username,name,public_metrics,verified,description",
        "sort_order": "recency",
    }
    if since_id:
        params["since_id"] = since_id
    else:
        params["start_time"] = start_time or utc_iso(datetime.now(timezone.utc) - timedelta(minutes=10))

    new, users, newest = [], {}, None
    seen: set[str] = set()
    while True:
        data = get("/tweets/search/recent", params)
        for u in data.get("includes", {}).get("users", []):
            users[u["id"]] = u
        for t in data.get("data", []):
            if t["id"] in seen:
                continue
            seen.add(t["id"])
            u = users.get(t["author_id"], {})
            new.append(
                {
                    "id": t["id"],
                    "url": f"https://x.com/{u.get('username', 'i')}/status/{t['id']}",
                    "posted_at": t["created_at"],
                    "found_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "author": u.get("name"),
                    "handle": u.get("username"),
                    "verified": u.get("verified"),
                    "followers": u.get("public_metrics", {}).get("followers_count"),
                    "text": t["text"],
                    "lang": t.get("lang"),
                    "likes": t["public_metrics"].get("like_count"),
                    "reposts": t["public_metrics"].get("retweet_count"),
                    "quotes": t["public_metrics"].get("quote_count"),
                    "replies": t["public_metrics"].get("reply_count"),
                    "views": t["public_metrics"].get("impression_count"),
                    "is_reply": t.get("conversation_id") != t["id"],
                }
            )
        meta = data.get("meta", {})
        if meta.get("newest_id") and (newest is None or int(meta["newest_id"]) > int(newest)):
            newest = meta["newest_id"]
        if not meta.get("next_token"):
            break
        params["next_token"] = meta["next_token"]

    return new, newest


def main() -> None:
    """Command line: count, for one topic of TOPICS."""
    sys.path.insert(0, str(ROOT))
    from topics import cli_topic  # noqa: E402  (only the command line needs it; monitor.py passes the topic itself)

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--topic", help="whose query and files (default: the first topic of TOPICS)")
    ap.add_argument("cmd", choices=["count"])
    args = ap.parse_args()
    args.topic = cli_topic(args.topic)
    cmd_count(args)


if __name__ == "__main__":
    try:
        main()
    except FetchError as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        sys.exit(130)
