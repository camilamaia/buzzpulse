"""The Slack messages for new mentions: what each one says, in the format its destination renders.

The monitor decides what is new (the spreadsheet says what was already sent) and
calls build_messages(). Accounts with `highlight` followers or more (1000 in the
monitor) get a standalone message, so they can have a thread; the rest goes grouped
into one message per run. Google News redirect links are replaced by the article's
direct link when the record is normalized. Two formats: mrkdwn, for the incoming
webhook and the API, and plain text, for Workflow Builder webhooks, which show the
text literally: there an emoji per source opens each mention and a megaphone marks
the accounts with `highlight` followers or more, since there is no bold. When two
topics share a channel every message starts with the topic's name (`label`).
"""

from __future__ import annotations

import re
import urllib.parse
from datetime import UTC, datetime

from buzzpulse.collectors.googlenews import resolve_url

__all__ = [
    "DIGEST_SIZE",
    "EXCERPT",
    "EXCERPT_DIGEST",
    "FORMATS",
    "HIGHLIGHT_EMOJI",
    "MAX_CHARS",
    "SOURCE_BY_HOST",
    "SOURCE_EMOJI",
    "SOURCE_LABELS",
    "TRIGGER_WEBHOOK",
    "Formatter",
    "build_messages",
    "format_for",
    "highlighted",
    "normalize",
    "num",
    "safe_url",
    "source_of",
]

DIGEST_SIZE = 15  # items per grouped message, at most
MAX_CHARS = 4500  # maximum size of a grouped message
EXCERPT = 220  # text characters in a standalone message
EXCERPT_DIGEST = 140  # text characters in a grouped message
FORMATS = ("mrkdwn", "plain")
TRIGGER_WEBHOOK = "hooks.slack.com/triggers/"  # a Workflow Builder webhook; the others are hooks.slack.com/services/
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
SOURCE_EMOJI = {  # plain text has no bold: the emoji is what the eye catches first
    "X": "🐦",
    "Bluesky": "🦋",
    "Outlet": "📰",
    "Hacker News": "🟠",
    "Mastodon": "🐘",
    "Discourse": "💬",
    "LinkedIn": "💼",
    "Telegram": "✈️",
}
OTHER_EMOJI = "📌"  # a source not in SOURCE_EMOJI
HIGHLIGHT_EMOJI = "📣"  # an account with `highlight` followers or more, in plain text


def format_for(webhook: str | None) -> str:
    """Pick the message format a destination renders: plain text for a Workflow Builder webhook, mrkdwn otherwise."""
    return "plain" if webhook and TRIGGER_WEBHOOK in webhook else "mrkdwn"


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


def normalize(item: dict) -> dict:
    """Accept both the X collector's record and the other collectors' normalized record."""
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


def safe_url(url: str) -> str:
    """Percent-encode the format delimiters of a URL (it is external text)."""
    return urllib.parse.quote(url, safe=":/?#[]@!$&'()*+,;=%")  # encodes space, <, >, |, quotes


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


def highlighted(it: dict, highlight: int) -> bool:
    """Whether the author has `highlight` followers or more."""
    return int(it["followers"] or 0) >= highlight


class Formatter:
    """The pieces of a message in one format: mrkdwn, or plain text for the webhooks that show the text literally."""

    def __init__(self, fmt: str = "mrkdwn") -> None:
        """Pick the format: mrkdwn, or plain."""
        if fmt not in FORMATS:
            raise ValueError(f"unknown message format {fmt!r}; one of {', '.join(FORMATS)}")
        self.plain = fmt == "plain"

    def esc(self, s: str) -> str:
        """Escape text for the format; plain text needs none."""
        if self.plain:
            return s
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def bold(self, s: str) -> str:
        """Bold in the format; plain text has none."""
        return s if self.plain else f"*{s}*"

    def link(self, url: str, label: str) -> str:
        """Write a link. In plain text only the label: the URL goes on its own line (bare_url), where Slack links it."""
        return label if self.plain else f"<{safe_url(url)}|{label}>"

    def bare_url(self, url: str, indent: str = "") -> str:
        """Put the post's URL on a line of its own in plain text; nothing in mrkdwn, where the author is the link."""
        return f"\n{indent}{safe_url(url)}" if self.plain else ""

    def excerpt(self, text: str, limit: int) -> str:
        """One-line excerpt, with an ellipsis past `limit`."""
        t = re.sub(r"\s+", " ", text).strip()
        return self.esc(t if len(t) <= limit else t[: limit - 1].rstrip() + "…")

    def metrics(self, it: dict, highlight: int) -> str:
        """Followers and engagement as text; followers in bold from `highlight` up."""
        parts = []
        f = it["followers"]
        if f not in (None, ""):
            f = int(f)
            label = f"{num(f)} followers"
            parts.append(self.bold(label) if f >= highlight else label)
        for key, one, many in (
            ("likes", "like", "likes"),
            ("reposts", "repost", "reposts"),
            ("replies", "reply", "replies"),
            ("views", "view", "views"),
        ):
            if it[key]:
                parts.append(f"{num(it[key])} {one if int(it[key]) == 1 else many}")
        return " · ".join(parts)

    def who(self, it: dict) -> str:
        """Render the author as a link to the post, with the name in parentheses when it differs from the handle."""
        label = self.esc(it["handle"] or it["author"] or it["url"])
        if not self.plain:
            label = label.replace("|", "/")
        name = (
            f" ({self.esc(it['author'])})"
            if it["author"] and it["handle"] and it["author"] != it["handle"].lstrip("@")
            else ""
        )
        return f"{self.link(it['url'], label)}{name}"

    def plain_head(self, it: dict, highlight: int, label: str | None, source_name: bool) -> str:
        """First line of a mention in plain text: the megaphone for a big account, the source's emoji, its name when asked, the author."""
        head = SOURCE_EMOJI.get(it["source"], OTHER_EMOJI)
        if highlighted(it, highlight):
            head = HIGHLIGHT_EMOJI + head
        if source_name and it["source"] != "Outlet":  # for news the author is the outlet already
            head += f" {it['source']} ·"
        head += f" {self.who(it)}"
        return f"{label} · {head}" if label else head

    def single(self, it: dict, highlight: int, label: str | None = None) -> str:
        """Standalone message for one mention, after the topic's `label` when given."""
        if self.plain:
            lines = [self.plain_head(it, highlight, label, source_name=True)]
            if m := self.metrics(it, highlight):
                lines.append(m)
            lines += ["", self.excerpt(it["text"], EXCERPT), safe_url(it["url"])]
            return "\n".join(lines)
        head = f"{self.bold(it['source'])} · {self.who(it)}"
        if label:
            head = f"{self.bold(label)} · {head}"
        m = self.metrics(it, highlight)
        if m:
            head += f" · {m}"
        quote = "" if self.plain else "> "
        return f"{head}\n{quote}{self.excerpt(it['text'], EXCERPT)}{self.bare_url(it['url'])}"

    def digest(
        self,
        items: list[dict],
        highlight: int,
        when: str,
        part: tuple[int, int] | None = None,
        label: str | None = None,
    ) -> str:
        """Build the grouped message with several mentions, titled with the topic's `label` when given."""
        title = f"{len(items)} new mention{'s' if len(items) != 1 else ''}"
        if label:
            title = f"{label}: {title}"
        if part and part[1] > 1:
            title += f", part {part[0]}/{part[1]}"
        if self.plain:
            lines = [f"{title} · {when} UTC", ""]
            for it in items:
                m = self.metrics(it, highlight)
                lines.append(
                    "• "
                    + self.plain_head(it, highlight, None, source_name=False)
                    + (f" · {m}" if m else "")
                    + f"\n   {self.excerpt(it['text'], EXCERPT_DIGEST)}\n   {safe_url(it['url'])}"
                )
            return "\n".join(lines)
        lines = [f"{self.bold(title)} ({when} UTC)"]
        for it in items:
            m = self.metrics(it, highlight)
            lines.append(
                f"• {self.bold(it['source'])} {self.who(it)}"
                + (f" · {m}" if m else "")
                + f"\n   {self.excerpt(it['text'], EXCERPT_DIGEST)}{self.bare_url(it['url'], '   ')}"
            )
        return "\n".join(lines)

    def chunk(
        self, items: list[dict], highlight: int, when: str, label: str | None = None
    ) -> list[list[dict]]:
        """Split into digests of at most DIGEST_SIZE items and MAX_CHARS characters."""
        chunks: list[list[dict]] = []
        cur: list[dict] = []
        for it in items:
            if cur and (
                len(cur) >= DIGEST_SIZE
                or len(self.digest(cur + [it], highlight, when, label=label)) > MAX_CHARS
            ):
                chunks.append(cur)
                cur = []
            cur.append(it)
        if cur:
            chunks.append(cur)
        return chunks


def build_messages(
    new: list[dict], highlight: int, fmt: str = "mrkdwn", label: str | None = None
) -> list[tuple[str, bool, list[dict]]]:
    """Messages (text, unfurl, mentions) to send in format `fmt`: standalone for accounts with `highlight` followers, the rest grouped.

    `label` (the topic's name) opens every message, for channels shared by topics.
    """
    f = Formatter(fmt)
    new = sorted(
        new, key=lambda it: (int(it["followers"] or 0), int(it["likes"] or 0)), reverse=True
    )
    singles = [it for it in new if int(it["followers"] or 0) >= highlight]
    rest = [it for it in new if it not in singles]
    messages: list[tuple[str, bool, list[dict]]] = [
        (f.single(it, highlight, label), True, [it]) for it in singles
    ]
    when = datetime.now(UTC).strftime("%d/%m %H:%M")
    chunks = f.chunk(rest, highlight, when, label)
    for i, chunk in enumerate(chunks, 1):
        messages.append((f.digest(chunk, highlight, when, (i, len(chunks)), label), False, chunk))
    return messages
