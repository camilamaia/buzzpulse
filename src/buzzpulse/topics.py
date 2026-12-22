"""The topics the monitor follows, read from the environment (or the .env at the repo root).

A topic is a named set of search terms with its filters and destinations: a brand, a
product, a competitor, a person, an event. Nothing about a topic lives in the code.

One topic needs no name: its variables are unprefixed.

  TERMS            required: comma-separated search terms, used by every source. Quote a
                   term to search it as a phrase: "acme cloud"
  PATTERN          regex a hit must match to count as a mention (title, text or link;
                   case-insensitive). Default: the terms, escaped
  HEADLINE         regex a news headline must match. Default: the pattern
  EXCLUDE          regex that drops a hit: other things with the same name. Default: none
  HASHTAGS         Mastodon hashtags, without the #. Default: the terms reduced to letters,
                   digits and underscores
  DOMAIN           Bluesky also returns posts that link to this domain, even without naming
                   the topic. Default: none
  X_QUERY          X recent search query. Default: the terms joined with OR, retweets excluded
  X_START_TIME     where the first X scan starts (ISO 8601 UTC, within the last 7 days).
                   Default: now
  SHEET_TAB        spreadsheet tab. Default: "Mentions"
  SLACK_CHANNEL_ID, SLACK_WEBHOOK_URL, SLACK_CHANNEL_NAME
                   where the new mentions go, and the channel's name for the readers' note
  BLUESKY_TERMS, HACKERNEWS_TERMS, NEWS_TERMS, DISCOURSE_TERMS
                   terms for one source only. Default: TERMS

Several topics: TOPICS lists their names, and each one reads the same variables with the
prefix TOPIC_<NAME>_ (the name in upper case, anything that is not a letter or a digit
replaced by an underscore). The unprefixed X_START_TIME, SLACK_CHANNEL_ID,
SLACK_WEBHOOK_URL and SLACK_CHANNEL_NAME are the defaults shared by every topic; the
default tab is "<Name> mentions".

Each topic has its own tab in the spreadsheet (SPREADSHEET_ID, see sheets.py), which
holds its mentions, what was sent to Slack and the X cursor; the unnamed topic is called
"mentions". Several topics may share one Slack channel.
"""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAME = re.compile(r"[a-z0-9][a-z0-9_-]*\Z")  # a topic name: the base of its variables and the label in the log
UNNAMED = "mentions"  # the name of the single topic read from the unprefixed variables


class ConfigError(Exception):
    """A variable is missing or does not parse."""


def load_dotenv(path: Path = ROOT / ".env") -> None:
    """Load the .env into the environment without overriding variables already set."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"" and value[0] not in value[1:-1]:
            value = value[1:-1]  # one quoted value; a list of quoted terms keeps every quote
        os.environ.setdefault(key.strip(), value)


def env_list(name: str, default: tuple[str, ...] = ()) -> tuple[str, ...]:
    """Read a comma-separated variable as a tuple, blanks dropped; `default` when unset or empty."""
    raw = os.environ.get(name, "")
    items = tuple(s.strip() for s in raw.split(",") if s.strip())
    return items or default


def _regex(raw: str | None) -> re.Pattern | None:
    """Compile a case-insensitive pattern from a variable; None when unset."""
    if not raw:
        return None
    try:
        return re.compile(raw, re.I)
    except re.error as e:
        raise ConfigError(f"bad regex {raw!r}: {e}") from e


def _bare(term: str) -> str:
    """Strip the quotes that make a term a phrase."""
    return term.strip().strip("\"'").strip()


def _x_term(term: str) -> str:
    """Write a term as the X query syntax wants it: quoted when it is not a single word."""
    return term if re.fullmatch(r"[\w@#]+", term) else f'"{term}"'


@dataclass(frozen=True)
class Topic:
    """One topic: the search terms per source, what a hit must name, and where the results go."""

    name: str  # label in the output and in the log
    tab: str  # spreadsheet tab with the data
    terms: tuple[str, ...]  # the search terms, as given
    pattern: re.Pattern  # a hit must name the topic (Hacker News, Mastodon, Discourse, news snippets)
    headline: re.Pattern  # a news headline must match this (Google and Bing also match looser words)
    exclude: re.Pattern | None  # drop hits whose text matches: another thing with the same name
    bluesky: tuple[str, ...]  # searchPosts queries
    bluesky_domain: str | None  # posts linking to this domain, even without naming the topic
    hackernews: tuple[str, ...]
    news: tuple[str, ...]  # Google News and Bing News
    mastodon: tuple[str, ...]  # hashtags, without the #
    discourse: tuple[str, ...]
    x: str  # X recent search query
    x_start: str | None  # where the first X scan starts (ISO, within the last 7 days); None: from now
    slack_channel_id: str | None  # chat.postMessage target
    slack_webhook: str | None  # incoming webhook, the alternative to the channel id
    slack_channel: str | None  # the channel's name, for the readers; None when unknown

    @property
    def slack(self) -> bool:
        """Whether the topic has somewhere to post in Slack."""
        return bool(self.slack_channel_id or self.slack_webhook)

    @classmethod
    def from_env(cls, name: str, prefix: str) -> Topic:
        """Read the topic's variables (`prefix` + the names above); ConfigError when the terms are missing or a regex is bad."""

        def get(key: str) -> str | None:
            return os.environ.get(prefix + key) or None

        terms = env_list(prefix + "TERMS")
        if not terms:
            what = f"the search terms of topic {name!r}" if prefix else "the search terms (or TOPICS, for several topics)"
            raise ConfigError(f"{prefix}TERMS is not set: {what}")
        bare = [_bare(t) for t in terms]
        try:
            pattern = _regex(get("PATTERN")) or re.compile("|".join(re.escape(b) for b in bare), re.I)
            headline = _regex(get("HEADLINE")) or pattern
            exclude = _regex(get("EXCLUDE"))
        except ConfigError as e:
            raise ConfigError(f"topic {name!r}: {e}") from e
        hashtags = env_list(prefix + "HASHTAGS") or tuple(
            dict.fromkeys(tag for tag in (re.sub(r"[^0-9a-z_]", "", b.lower()) for b in bare) if tag)
        )
        return cls(
            name=name,
            tab=get("SHEET_TAB") or (f"{name[:1].upper()}{name[1:]} mentions" if prefix else "Mentions"),
            terms=terms,
            pattern=pattern,
            headline=headline,
            exclude=exclude,
            bluesky=env_list(prefix + "BLUESKY_TERMS", terms),
            bluesky_domain=get("DOMAIN"),
            hackernews=env_list(prefix + "HACKERNEWS_TERMS", terms),
            news=env_list(prefix + "NEWS_TERMS", terms),
            mastodon=hashtags,
            discourse=env_list(prefix + "DISCOURSE_TERMS", terms),
            x=get("X_QUERY") or "(" + " OR ".join(_x_term(b) for b in bare) + ") -is:retweet",
            x_start=get("X_START_TIME") or os.environ.get("X_START_TIME") or None,
            slack_channel_id=get("SLACK_CHANNEL_ID") or os.environ.get("SLACK_CHANNEL_ID") or None,
            slack_webhook=get("SLACK_WEBHOOK_URL") or os.environ.get("SLACK_WEBHOOK_URL") or None,
            slack_channel=get("SLACK_CHANNEL_NAME") or os.environ.get("SLACK_CHANNEL_NAME") or None,
        )


def prefix_of(name: str) -> str:
    """TOPIC_<NAME>_ for a topic name."""
    return "TOPIC_" + re.sub(r"[^A-Z0-9]", "_", name.upper()) + "_"


def load_topics() -> tuple[Topic, ...]:
    """Read the topics of TOPICS in order, or the one topic of the unprefixed variables. The environment must be loaded already (load_dotenv)."""
    names = env_list("TOPICS")
    if not names:
        return (Topic.from_env(UNNAMED, ""),)
    if len(set(names)) != len(names):
        raise ConfigError(f"TOPICS repeats a name: {', '.join(names)}")
    for name in names:
        if not NAME.match(name):
            raise ConfigError(f"topic name {name!r}: use lower-case letters, digits, - and _")
    return tuple(Topic.from_env(name, prefix_of(name)) for name in names)


def cli_topic(name: str | None) -> Topic:
    """For the command lines: load the .env and return the topic named, or the first one; exit on a bad configuration."""
    load_dotenv()
    try:
        topics = load_topics()
    except ConfigError as e:
        sys.exit(f"configuration: {e}")
    if name is None:
        return topics[0]
    for topic in topics:
        if topic.name == name:
            return topic
    sys.exit(f"no topic {name!r} in TOPICS ({', '.join(t.name for t in topics)})")
