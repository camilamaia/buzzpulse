"""Mentions on X, recent search, pay-per-use.

The monitor calls scan() every --x-interval seconds and keeps the since_id in the
spreadsheet. On its own, the command line only counts:

  uv run -m buzzpulse.collectors.x count                   # how many posts the topic's query has per day (US$ 0.005 per call)
  uv run -m buzzpulse.collectors.x --topic other count     # same, for another topic of TOPICS

X_BEARER_TOKEN comes from the environment or from the .env in the current directory.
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
from datetime import UTC, datetime, timedelta

from buzzpulse.collectors.http import TIMEOUT
from buzzpulse.collectors.text import visible
from buzzpulse.errors import FetchError
from buzzpulse.topics import cli_topic

__all__ = [
    "API",
    "RECENT",
    "article",
    "cmd_count",
    "expand",
    "get",
    "main",
    "referenced",
    "scan",
    "token",
    "utc_iso",
]

API = "https://api.x.com/2"
RECENT = timedelta(days=7) - timedelta(
    minutes=5
)  # the recent search and counts reach back 7 days at most


def token() -> str:
    """App bearer token, from the environment (the monitor and the command lines load the .env)."""
    t = os.environ.get("X_BEARER_TOKEN")
    if not t:
        raise FetchError(
            "set X_BEARER_TOKEN (Keys and tokens of the app, in the X developer console)"
        )
    return t


def get(path: str, params: dict) -> dict:
    """GET `path` on the v2 API, authenticated; wait out the rate limit and retry on 5xx."""
    url = f"{API}{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token()}"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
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


def utc_iso(dt: datetime) -> str:
    """Format a datetime as the API wants it: YYYY-MM-DDTHH:MM:SSZ."""
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def expand(text: str, entities: dict | None) -> str:
    """Put the links back in a post's text, each t.co link replaced by where it goes, or by pic.x.com/… for a photo or video, and take out the invisible characters."""
    for u in (entities or {}).get("urls") or []:
        short = u.get("url")
        long = u.get("display_url") if u.get("media_key") else u.get("expanded_url")
        if short and long:
            text = text.replace(short, long)
    return visible(text)


def article(t: dict) -> dict | None:
    """Give the long-form Article a post is, when it is one: its title and its text (the full text, else the preview). None otherwise.

    X indexes the Article's body in the search, so such a post can match on words
    that are not in its own text, which is only the link to the Article.
    """
    a = t.get("article")
    if not a:
        return None
    return {
        "title": visible(a.get("title")).strip(),
        "text": visible(a.get("plain_text") or a.get("preview_text")).strip(),
    }


def referenced(t: dict, kind: str, tweets: dict, users: dict) -> dict | None:
    """Find the post `t` answers, `kind` being replied_to or quoted: its author's handle and its text. None when there is none, or the API left it out (deleted, protected)."""
    for ref in t.get("referenced_tweets") or []:
        r = tweets.get(ref.get("id"))
        if ref.get("type") == kind and r is not None:
            u = users.get(r.get("author_id"), {})
            return {
                "handle": u.get("username"),
                "text": expand(r.get("text", ""), r.get("entities")),
            }
    return None


def scan(
    query: str, since_id: str | None, start_time: str | None = None
) -> tuple[list[dict], str | None]:
    """One scan of `query`: page until exhausted and return (new posts, newest id).

    With a since_id it continues from there; without one it starts at `start_time`
    (within the last 7 days), else 10 minutes ago. The newest id is the next since_id;
    None when nothing came. A reply or a quote comes with the post it answers
    (`reply_to`, `quote_of`), which X counts as a post read too. A post that is a
    long-form Article comes with its title and text (`article`).
    """
    params = {
        "query": query,
        "max_results": 100,
        "tweet.fields": "created_at,public_metrics,author_id,lang,conversation_id,entities,referenced_tweets,article",
        "expansions": "author_id,referenced_tweets.id,referenced_tweets.id.author_id",
        "user.fields": "username,name,public_metrics,verified,description",
        "sort_order": "recency",
    }
    if since_id:
        params["since_id"] = since_id
    else:
        params["start_time"] = start_time or utc_iso(datetime.now(UTC) - timedelta(minutes=10))

    new, users, tweets, newest = [], {}, {}, None
    seen: set[str] = set()
    while True:
        data = get("/tweets/search/recent", params)
        for u in data.get("includes", {}).get("users", []):
            users[u["id"]] = u
        for r in data.get("includes", {}).get("tweets", []):
            tweets[r["id"]] = r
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
                    "found_at": datetime.now(UTC).isoformat(timespec="seconds"),
                    "author": u.get("name"),
                    "handle": u.get("username"),
                    "verified": u.get("verified"),
                    "followers": u.get("public_metrics", {}).get("followers_count"),
                    "text": expand(t["text"], t.get("entities")),
                    "lang": t.get("lang"),
                    "likes": t["public_metrics"].get("like_count"),
                    "reposts": t["public_metrics"].get("retweet_count"),
                    "quotes": t["public_metrics"].get("quote_count"),
                    "replies": t["public_metrics"].get("reply_count"),
                    "views": t["public_metrics"].get("impression_count"),
                    "is_reply": t.get("conversation_id") != t["id"],
                    "reply_to": referenced(t, "replied_to", tweets, users),
                    "quote_of": referenced(t, "quoted", tweets, users),
                    "article": article(t),
                }
            )
        meta = data.get("meta", {})
        if meta.get("newest_id") and (newest is None or int(meta["newest_id"]) > int(newest)):
            newest = meta["newest_id"]
        if not meta.get("next_token"):
            break
        params["next_token"] = meta["next_token"]

    return new, newest


def cmd_count(args: argparse.Namespace) -> None:
    """How many posts the topic's query has per day since its X start time (default: the last 7 days), and the cost estimate."""
    start = args.topic.x_start or utc_iso(datetime.now(UTC) - RECENT)
    data = get(
        "/tweets/counts/recent", {"query": args.topic.x, "granularity": "day", "start_time": start}
    )
    total = 0
    for row in data.get("data", []):
        print(f"{row['start'][:10]}  {row['tweet_count']:>6}")
        total += row["tweet_count"]
    print(f"total       {total:>6}   (~US$ {total * 0.005:.2f} in posts, plus profiles)")


def main() -> None:
    """Command line: count, for one topic of TOPICS."""
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--topic", help="whose query and files (default: the first topic of TOPICS)")
    ap.add_argument("cmd", choices=["count"])
    args = ap.parse_args()
    args.topic = cli_topic(args.topic)
    try:
        cmd_count(args)
    except FetchError as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
