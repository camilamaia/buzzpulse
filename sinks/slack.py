#!/usr/bin/env python3
"""Slack delivery: the messages for new mentions and the sending, through a webhook or a token.

monitor.py decides what is new (the spreadsheet says what was already sent), builds
the messages with build_messages() and sends them with Slack. Google News redirect
links are replaced by the article's direct link (resolve_url). Accounts with
`highlight` followers or more (1000 in the monitor) get a standalone message, so they
can have a thread; the rest goes grouped into one message per run. With several
topics every message starts with the topic's name (`label`), since topics may share
a channel.

Credentials in the .env at the repo root, one of two options:
  SLACK_WEBHOOK_URL   incoming webhook of the app, or a Workflow Builder webhook
                      (the workflow needs a variable named "text"; it shows the text
                      literally, so the messages go as plain text with bare URLs)
  SLACK_BOT_TOKEN (xoxb-...) or SLACK_USER_TOKEN (xoxp-..., posts as you) + SLACK_CHANNEL_ID
                      chat.postMessage
A topic can have its own channel or webhook (TOPIC_<NAME>_SLACK_CHANNEL_ID,
TOPIC_<NAME>_SLACK_WEBHOOK_URL, see topics.py); the token is the same. Stdlib only.
"""

from __future__ import annotations

import base64
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime

DIGEST_SIZE = 15  # items per grouped message, at most
MAX_CHARS = 4500  # maximum size of a grouped message
EXCERPT = 220  # text characters in a standalone message
EXCERPT_DIGEST = 140  # text characters in a grouped message
FORMAT = "mrkdwn"  # mrkdwn: incoming webhook and API. plain: Workflow Builder webhooks, which show the text literally
TRIGGER_WEBHOOK = "hooks.slack.com/triggers/"  # a Workflow Builder webhook; the others are hooks.slack.com/services/
RESOLVED: dict[str, str] = {}  # Google News redirect link -> direct link, for this process
GNEWS = re.compile(r"https?://news\.google\.com/rss/articles/([^/?#]+)")
SOURCE_LABELS = {
    "x": "X",
    "bluesky": "Bluesky",
    "mastodon": "Mastodon",
    "hackernews": "Hacker News",
    "googlenews": "Outlet",
    "bingnews": "Outlet",
    "outlet": "Outlet",
    "linkedin": "LinkedIn",
    "telegram": "Telegram",
}

SOURCE_BY_HOST = {
    "x.com": "X",
    "twitter.com": "X",
    "bsky.app": "Bluesky",
    "t.me": "Telegram",
    "news.ycombinator.com": "Hacker News",
    "linkedin.com": "LinkedIn",
    "lowendtalk.com": "LowEndTalk",
}


class SlackError(Exception):
    """Missing credential, or Slack refused the message."""


def source_of(item: dict) -> str:
    """Readable source label, from the source field or the URL host."""
    s = (item.get("source") or "").strip()
    if s.lower() == "manual":  # added by hand: the platform, or the URL host below
        s = (item.get("extra") or {}).get("platform", "")
    if s.lower() in SOURCE_LABELS:
        return SOURCE_LABELS[s.lower()]
    if s and s.lower() not in ("discourse", "forum"):  # already readable (Telegram, LowEndTalk...)
        return s.title() if s.islower() else s
    host = urllib.parse.urlparse(item.get("url", "")).netloc.lower().removeprefix("www.")
    for h, name in SOURCE_BY_HOST.items():
        if host == h or host.endswith("." + h):
            return name
    return host or "?"


# ---------- Google News: from the redirect link to the article link ----------

GNEWS_UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 Chrome/120 Safari/537.36"}


def _http(url: str, data: bytes | None = None, headers: dict | None = None) -> str:
    req = urllib.request.Request(url, data=data, headers={**GNEWS_UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", "replace")


def _gnews_b64(gn_id: str) -> str | None:
    """Old ids carry the URL in base64; new ones do not."""
    try:
        raw = base64.urlsafe_b64decode(gn_id + "=" * (-len(gn_id) % 4))
    except ValueError:  # binascii.Error is a ValueError
        return None
    m = re.search(rb'(https?://[^\x00-\x1f\x7f"\s]+)', raw)
    return m.group(1).decode() if m else None


def _gnews_batch(gn_id: str) -> str | None:
    """The same call the Google News page makes to redirect (batchexecute)."""
    page = _http(f"https://news.google.com/rss/articles/{gn_id}?oc=5")
    sg = re.search(r'data-n-a-sg="([^"]+)"', page)
    ts = re.search(r'data-n-a-ts="([^"]+)"', page)
    if not (sg and ts):
        return None
    inner = json.dumps([
        "garturlreq",
        [["en-US", "US", ["FINANCE_TOP_INDICES", "WEB_TEST_1_0_0"], None, None, 1, 1, "US:en", None, 180,
          None, None, None, None, None, 0, None, None, [1608992183, 723341000]],
         "en-US", "US", 1, [2, 3, 4, 8], 1, 0, "655000234", 0, 0, None, 0],
        gn_id, int(ts.group(1)), sg.group(1),
    ])
    body = urllib.parse.urlencode({"f.req": json.dumps([[["Fbv4je", inner, None, "generic"]]])}).encode()
    resp = _http("https://news.google.com/_/DotsSplashUi/data/batchexecute", data=body,
                 headers={"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"})
    m = re.search(r'garturlres\\?",\\?"(https?://[^"\\]+)', resp)
    return m.group(1) if m else None


def resolve_url(url: str) -> str:
    """Replace a Google News redirect link with the direct link, cached in RESOLVED."""
    m = GNEWS.match(url)
    if not m:
        return url
    if url not in RESOLVED:
        gn_id = m.group(1)
        direct = _gnews_b64(gn_id)
        if not direct:
            try:
                direct = _gnews_batch(gn_id)
            except (OSError, ValueError) as e:  # network (HTTPError, URLError, timeout) or unexpected response
                print(f"google news: could not resolve {gn_id[:24]}…: {e}", file=sys.stderr)
        RESOLVED[url] = direct or url  # unresolved keeps the redirect; retried next time
        if not direct:
            return url
    return RESOLVED[url]


def normalize(item: dict) -> dict:
    """Accept both the collectors/x.py record and the other collectors' normalized record."""
    source = source_of(item)
    handle = item.get("handle") or ""
    if handle and not handle.startswith(("@", "u/")):
        handle = "@" + handle.split("@")[0]  # discourse sends user@host
    if source == "Outlet":
        handle = ""  # the outlet (author) is the label; the domain would only repeat it
    return {
        "source": source,
        "url": resolve_url(item.get("url", "")),
        "author": item.get("author") or "",
        "handle": handle,
        "followers": item.get("followers", item.get("author_followers")),
        "text": item.get("text") or "",
        "posted_at": item.get("posted_at") or "",
        "likes": item.get("likes"),
        "reposts": item.get("reposts"),
        "replies": item.get("replies", item.get("comments")),
        "views": item.get("views"),
        "verified": item.get("verified"),
        "extra": item.get("extra") or {},
    }


# ---------- formatting ----------


def format_for(webhook: str | None) -> str:
    """Pick the message format a destination renders: plain text for a Workflow Builder webhook, mrkdwn otherwise."""
    return "plain" if webhook and TRIGGER_WEBHOOK in webhook else "mrkdwn"


def esc(s: str) -> str:
    """Escape text for the message format; plain text needs none."""
    if FORMAT == "plain":
        return s
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def bold(s: str) -> str:
    """Bold in the message format; plain text has none."""
    if FORMAT == "plain":
        return s
    return f"*{s}*"


def safe_url(url: str) -> str:
    """Percent-encode the format delimiters of a URL (it is external text)."""
    return urllib.parse.quote(url, safe=":/?#[]@!$&'()*+,;=%")  # encodes space, <, >, |, quotes


def link(url: str, label: str) -> str:
    """Link in the message format. In plain text only the label: the URL goes on its own line (bare_url), where Slack links it."""
    if FORMAT == "plain":
        return label
    return f"<{safe_url(url)}|{label}>"


def bare_url(url: str, indent: str = "") -> str:
    """Put the post's URL on a line of its own in plain text; nothing in the formats where the author is the link."""
    return f"\n{indent}{safe_url(url)}" if FORMAT == "plain" else ""


def num(n: object) -> str:
    """Short number: 1.2k, 3M."""
    if n is None or n == "":
        return ""
    n = int(n)
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M".replace(".0M", "M")
    if n >= 1_000:
        return f"{n / 1_000:.1f}k".replace(".0k", "k")
    return str(n)


def excerpt(text: str, limit: int) -> str:
    """One-line excerpt, with an ellipsis past `limit`."""
    t = re.sub(r"\s+", " ", text).strip()
    return esc(t if len(t) <= limit else t[: limit - 1].rstrip() + "…")


def metrics(it: dict, highlight: int) -> str:
    """Followers and engagement as text; followers in bold from `highlight` up."""
    parts = []
    f = it["followers"]
    if f not in (None, ""):
        f = int(f)
        label = f"{num(f)} followers"
        parts.append(bold(label) if f >= highlight else label)
    for key, one, many in (("likes", "like", "likes"), ("reposts", "repost", "reposts"),
                           ("replies", "reply", "replies"), ("views", "view", "views")):
        if it[key]:
            parts.append(f"{num(it[key])} {one if int(it[key]) == 1 else many}")
    return " · ".join(parts)


def who(it: dict) -> str:
    """Author as a link to the post, with the name in parentheses when it differs from the handle."""
    label = esc(it["handle"] or it["author"] or it["url"])
    if FORMAT == "mrkdwn":
        label = label.replace("|", "/")
    name = f" ({esc(it['author'])})" if it["author"] and it["handle"] and it["author"] != it["handle"].lstrip("@") else ""
    return f"{link(it['url'], label)}{name}"


def fmt_single(it: dict, highlight: int, label: str | None = None) -> str:
    """Build the standalone message of one mention, after the topic's `label` when given."""
    head = f"{bold(it['source'])} · {who(it)}"
    if label:
        head = f"{bold(label)} · {head}"
    m = metrics(it, highlight)
    if m:
        head += f" · {m}"
    quote = "" if FORMAT == "plain" else "> "
    return f"{head}\n{quote}{excerpt(it['text'], EXCERPT)}{bare_url(it['url'])}"


def fmt_digest(items: list[dict], highlight: int, when: str, part: tuple[int, int] | None = None, label: str | None = None) -> str:
    """Build the grouped message of several mentions, titled with the topic's `label` when given."""
    title = f"{len(items)} new mention{'s' if len(items) != 1 else ''}"
    if label:
        title = f"{label}: {title}"
    if part and part[1] > 1:
        title += f", part {part[0]}/{part[1]}"
    lines = [f"{bold(title)} ({when} UTC)"]
    for it in items:
        m = metrics(it, highlight)
        lines.append(f"• {bold(it['source'])} {who(it)}" + (f" · {m}" if m else "")
                     + f"\n   {excerpt(it['text'], EXCERPT_DIGEST)}{bare_url(it['url'], '   ')}")
    return "\n".join(lines)


def chunk_digest(items: list[dict], highlight: int, when: str, label: str | None = None) -> list[list[dict]]:
    """Split into messages of at most DIGEST_SIZE items and MAX_CHARS characters."""
    chunks: list[list[dict]] = []
    cur: list[dict] = []
    for it in items:
        if cur and (len(cur) >= DIGEST_SIZE or len(fmt_digest(cur + [it], highlight, when, label=label)) > MAX_CHARS):
            chunks.append(cur)
            cur = []
        cur.append(it)
    if cur:
        chunks.append(cur)
    return chunks


# ---------- sending ----------


class Slack:
    """Send messages to one channel: through its incoming webhook, or chat.postMessage with the token of the environment.

    The token is SLACK_BOT_TOKEN, or SLACK_USER_TOKEN (a user token posts as the person).
    """

    def __init__(self, channel: str | None, webhook: str | None) -> None:
        self.token = os.environ.get("SLACK_BOT_TOKEN") or os.environ.get("SLACK_USER_TOKEN")
        self.channel = channel
        self.webhook = webhook
        self.format = "mrkdwn" if self.token else format_for(webhook)  # what the destination renders
        if not (webhook or (self.token and channel)):
            raise SlackError(
                "set SLACK_WEBHOOK_URL, or SLACK_BOT_TOKEN (or SLACK_USER_TOKEN) and SLACK_CHANNEL_ID, "
                "in the .env (or the topic's own, see .env.example)"
            )

    def post(self, text: str, unfurl: bool) -> None:
        """Send one message; waits out Retry-After on 429."""
        if self.token:
            url = "https://slack.com/api/chat.postMessage"
            payload = {"channel": self.channel, "text": text, "unfurl_links": unfurl, "unfurl_media": unfurl}
            headers = {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json; charset=utf-8"}
        else:
            url = self.webhook
            payload = {"text": text, "unfurl_links": unfurl, "unfurl_media": unfurl}
            headers = {"Content-Type": "application/json; charset=utf-8"}
        body = json.dumps(payload).encode()
        for attempt in range(4):
            req = urllib.request.Request(url, data=body, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    out = resp.read().decode()
                if self.token:
                    data = json.loads(out)
                    if not data.get("ok"):
                        raise SlackError(f"Slack refused: {data.get('error')}")
                return
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt < 3:
                    time.sleep(int(e.headers.get("Retry-After", "5")))
                    continue
                raise SlackError(f"HTTP {e.code} from Slack: {e.read()[:300]!r}") from e
        raise SlackError("gave up sending after 4 attempts")


# ---------- run ----------


def build_messages(new: list[dict], highlight: int, fmt: str = "mrkdwn", label: str | None = None) -> list[tuple[str, bool, list[dict]]]:
    """Messages (text, unfurl, mentions) to send in format `fmt`: standalone for accounts with `highlight` followers, the rest grouped.

    `label` (the topic's name) opens every message, for channels shared by topics.
    """
    global FORMAT
    FORMAT = fmt
    new = sorted(new, key=lambda it: (int(it["followers"] or 0), int(it["likes"] or 0)), reverse=True)
    singles = [it for it in new if int(it["followers"] or 0) >= highlight]
    rest = [it for it in new if it not in singles]
    messages: list[tuple[str, bool, list[dict]]] = [(fmt_single(it, highlight, label), True, [it]) for it in singles]
    when = datetime.now(UTC).strftime("%d/%m %H:%M")
    chunks = chunk_digest(rest, highlight, when, label)
    for i, chunk in enumerate(chunks, 1):
        messages.append((fmt_digest(chunk, highlight, when, (i, len(chunks)), label), False, chunk))
    return messages
