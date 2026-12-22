#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12"
# dependencies = ["truststore>=0.9", "cryptography>=42"]
# ///
"""Run every collector, keep the spreadsheet up to date and post the new mentions to Slack. One command.

The spreadsheet is the only store (SPREADSHEET_ID, written as a Google service account:
see sheets.py). Each topic (topics.py reads them from the environment or the .env: one
topic from TERMS and friends, or several named in TOPICS) has a tab: row 1 is the
caption with the time of the last run and the count per source, row 2 the header, and
from there one row per mention, new ones at the end, known ones with their metrics
refreshed in place. Columns A:M are for the readers; N holds the key the monitor
identifies the mention by and O when it was sent to Slack (empty: still to send). A
Log tab gets one row per topic per run, a State tab keeps the X cursor, and the
overview tab a note for the readers with how each source is read.

Each run, for each topic: fetch the mentions of the last --days days from every
collector (Bluesky, Hacker News, Google News, Bing News, Mastodon, Discourse) with the
topic's terms, plus the X recent search when it is on; read the tab; append what is
new and refresh what changed; then send to Slack the rows not sent yet and record the
time in O. A failing collector, topic or step does not stop the others, and the Log
tab records the error.

Each step turns itself on when its credential is in the .env, and --no-x and
--no-slack turn them off:
  X        X_BEARER_TOKEN. Paid per post read, every --x-interval seconds. Continues
           from the since_id in the State tab; without one it starts at the topic's X
           start time (X_START_TIME, or TOPIC_<NAME>_X_START_TIME), else at the last
           scan, else 10 minutes before now.
  Slack    SLACK_WEBHOOK_URL, or SLACK_USER_TOKEN (xoxp-, posts as you) or
           SLACK_BOT_TOKEN (xoxb-), + SLACK_CHANNEL_ID, shared by the topics unless one
           has its own (TOPIC_<NAME>_SLACK_CHANNEL_ID or _SLACK_WEBHOOK_URL). Accounts
           with 1000+ followers get a standalone message, the rest go grouped. With
           several topics every message starts with the topic's name.

SHEET_TAB or TOPIC_<NAME>_SHEET_TAB names each topic's tab (default "<Name> mentions"),
SHEET_OVERVIEW_TAB, SHEET_LOG_TAB and SHEET_STATE_TAB the other three (defaults
"Overview", "Log", "State") and TIMEZONE the zone of the times shown (default UTC).

Usage:
    uv run monitor.py --dry-run          # collect, show the new rows and the messages; write and send nothing
    uv run monitor.py --once             # one run and exit (cron, or a GitHub Actions workflow)
    uv run monitor.py                    # keep running, every 5 minutes
    uv run monitor.py --mark-slack-sent  # mark every row still to send as skipped, without sending, and exit
"""

from __future__ import annotations

import argparse
import math
import os
import re
import sys
import time
import traceback
from collections import Counter
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta, tzinfo
from functools import partial
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import truststore

truststore.inject_into_ssl()  # use the system certificates (corporate proxy included)

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from topics import Topic, ConfigError, load_topics, load_dotenv  # noqa: E402
from sheets import Sheets, SheetsError, a1  # noqa: E402
from collectors import bingnews, bluesky, discourse, googlenews, hackernews, mastodon  # noqa: E402
from collectors import x as xcol  # noqa: E402
from sinks import slack as slacksink  # noqa: E402

FIRST_ROW = 3  # row 1 caption, row 2 header
HEADER = [  # {tz} is the label of TIMEZONE
    "Found at ({tz})", "Posted at ({tz})", "Source", "Author", "Handle", "Followers",
    "Likes", "Reposts", "Replies", "Views", "Score", "Text", "URL", "Key", "Slack sent ({tz})",
]
FOUND, POSTED, SOURCE, AUTHOR, HANDLE, FOLLOWERS, LIKES, REPOSTS, REPLIES, VIEWS, SCORE, TEXT, URL, KEY, SENT = range(15)
LAST_COL = "O"
HIGHLIGHT = 1000  # followers from which a mention gets its own Slack message
SKIPPED = "skipped"  # in O: not sent, by --slack-since or --mark-slack-sent
LOG_HEADER = ["Run at ({tz})", "Topic", "Seconds", "Found", "New", "Refreshed", "Rows", "Slack sent", "Per source", "Errors"]
LOG_ROWS = 3000  # the Log tab keeps this many rows; the oldest go
STATE_HEADER = ["Key", "Value", "Updated at ({tz})"]
NOTES_LAST_COL = "G"
NOTES_ROWS = 100  # the overview tab is written this tall, so a shorter note clears what an older one left
TABS = {"overview": ("SHEET_OVERVIEW_TAB", "Overview"), "log": ("SHEET_LOG_TAB", "Log"), "state": ("SHEET_STATE_TAB", "State")}
NEWS_SOURCES = {"googlenews", "bingnews"}
TZ: tzinfo = UTC  # the spreadsheet shows times in TIMEZONE
TZ_NAME = "UTC"
TZ_LABEL = "UTC"


def configure_timezone() -> None:
    """Read TIMEZONE (IANA name, default UTC) and TIMEZONE_LABEL (default: the zone's abbreviation, else its name)."""
    global TZ, TZ_NAME, TZ_LABEL
    name = os.environ.get("TIMEZONE") or "UTC"
    try:
        TZ = ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        print(f"warning: unknown TIMEZONE {name!r}, showing times in UTC", file=sys.stderr)
        TZ, name = UTC, "UTC"
    TZ_NAME = name
    abbr = datetime.now(TZ).tzname() or name
    TZ_LABEL = os.environ.get("TIMEZONE_LABEL") or (abbr if abbr.isalpha() else name)


def with_tz(row: Sequence[str]) -> list[str]:
    """Fill the time zone label into a header row."""
    return [h.format(tz=TZ_LABEL) for h in row]


def header() -> list[str]:
    """Row 2 of a data tab."""
    return with_tz(HEADER)


def tab_name(kind: str) -> str:
    """Name the overview, log or state tab, from its variable or the default."""
    var, default = TABS[kind]
    return os.environ.get(var) or default


def _terms(*items: str) -> str:
    return ", ".join(items)


def notes(topics: Sequence[Topic]) -> list[list]:
    """Build the readers' note for the overview tab: what the spreadsheet is and how each source is read.

    The facts (terms, patterns, editions, markets, instances, forums, the X queries)
    come from the configuration, so they follow it. Written every run.
    """
    tabs = _terms(*(b.tab for b in topics))
    channels = sorted({b.slack_channel for b in topics if b.slack_channel})
    where = f"{_terms(*channels)} in Slack" if channels else "Slack"
    if len(topics) > 1:
        where += ", each message starting with the topic's name"
    window = "Last 7 days, every run"
    return [
        [f"How the {tabs} {'tabs are' if len(topics) > 1 else 'tab is'} built"],
        ["The monitor runs every few minutes. Each run reads every source below for each topic, adds the new mentions at the bottom "
         f"of the topic's tab, refreshes the metrics of the ones from the last 7 days and posts the new ones to {where} "
         "(accounts with 1000+ followers get their own message, the rest go grouped in one message per run). "
         "Posts about other things with the same name are left out of the tabs and of Slack, by the topic's exclusion pattern below."],
        [],
        ["Topics"],
        ["Topic", "Tab", "Search terms", "Mastodon hashtags", "Bluesky link domain", "X query", "Leaves out (regex)"],
        *[[b.name, b.tab, _terms(*b.terms), _terms(*("#" + t for t in b.mastodon)), b.bluesky_domain or "", b.x,
           b.exclude.pattern if b.exclude else ""] for b in topics],
        [],
        ["Sources"],
        ["Source", "Where it looks", "Search terms", "Keeps only", "Followers column", "Likes / Reposts / Replies / Views", "Window"],
        ["bluesky", "Public search API of Bluesky, no login", "The topic's terms, plus posts that link to its domain",
         "Everything the search returns (the terms are exact). It matches the text, the links, the link card and the image alt texts, "
         "and the exclusions are checked on all of them", "Author's followers", "Likes, reposts + quotes, replies. Bluesky has no views", window],
        ["hackernews", "Algolia search of Hacker News, stories and comments", "The topic's terms",
         "Title, text or link must match the topic's pattern (the search also matches looser words)", "Author's karma",
         "Points as Likes, comment count as Replies", window],
        ["googlenews", f"Google News search RSS, {_terms(*(e[0] for e in googlenews.editions()))} editions", "The topic's terms",
         "Headline must match the topic's headline pattern (Google also matches looser words)",
         "None (the outlet goes in Author, its domain in Handle)", "None", window],
        ["bingnews", f"Bing News search RSS, {_terms(*bingnews.markets())} markets", "The topic's terms",
         "Headline matches the topic's headline pattern, or the snippet names the topic. The same article on Google and Bing is merged into one row",
         "None", "None", window],
        ["mastodon", f"Public hashtag timelines of {_terms(*mastodon.instances())} (no text search without login)", "The topic's hashtags",
         "Post names the topic or carries one of the hashtags", "Author's followers", "Favourites, boosts, replies. No views", window],
        ["discourse", f"Forum search of {_terms(*discourse.forums()) or 'no forum (DISCOURSE_FORUMS is empty)'}", "The topic's terms",
         "Post or thread title matches the topic's pattern", "Views of the thread (forums have no followers)", "Likes, thread replies", window],
        ["x", "X API v2 recent search, paid per post read", "The topic's X query",
         "What the query returns. X also matches the body of long Articles, so an Article can match on text that is not in the post",
         "Author's followers", "Likes, retweets, replies, impressions as Views. X posts are read once, so their metrics are as of collection time",
         "Only posts newer than the last one read, every run"],
        ["manual (platform)", "Added by hand, with the platform in parentheses, for what the sources above miss (LinkedIn, Telegram, a forum)",
         "Whatever you found", "Chosen by hand", "What the platform shows, when available", "What the platform shows, when available",
         "Not refreshed and not sent to Slack: the monitor leaves rows without a Key alone"],
        [],
        ["Columns of the data tabs"],
        ["Column", "Meaning"],
        [f"Found at ({TZ_LABEL})", f"When the monitor first saw the mention, in {TZ_NAME}"],
        [f"Posted at ({TZ_LABEL})", f"When it was published, in {TZ_NAME}"],
        ["Source", "bluesky, hackernews, googlenews, bingnews, mastodon, discourse or x for the collectors. "
                   "manual (linkedin), manual (telegram), manual (x), manual (outlet) or manual (forum) for rows added by hand"],
        ["Author", "Display name, or the outlet for news"],
        ["Handle", "Link to the author's profile, or to the outlet's site"],
        ["Followers", "The author's reach on that source: followers, karma on Hacker News, thread views on Discourse. Empty for news"],
        ["Likes, Reposts, Replies, Views", "Engagement at the last refresh"],
        ["Score", "Reach and engagement in one number, decaying with age. Sort by it to find what matters first"],
        ["Text", "The post, or the headline for news"],
        ["URL", "Link to the post or article (for Google News, the article's own link once it was sent to Slack)"],
        ["Key", "How the monitor recognizes the mention across runs: the link the source gave. Hidden; do not edit"],
        [f"Slack sent ({TZ_LABEL})", "When the mention went to Slack. Empty: still to send, so clearing it sends the mention again. "
                                     f"'{SKIPPED}' when it was left out on purpose. Hidden"],
        [],
        ["Score"],
        ["Formula", "log10(followers + 1) x 1.5 + log10(likes + 2 x replies + 3 x reposts + views / 100 + 1) - days since posted / 7"],
        ["Reading it", "A 10k-follower account with no engagement scores about 6. Each 10x in followers adds 1.5, each 10x in engagement adds 1, "
                       "and a week of age takes 1 away"],
        ["Column K", "A single formula in K3 fills the whole column. Do not type in column K"],
        [],
        ["Rules"],
        ["Sorting and deleting", "Rows may be sorted, filtered or moved: the monitor reads the tab before writing and finds each mention by its Key. "
                                 "A deleted row comes back on the next run while its post is within the last 7 days"],
        ["What the monitor writes", f"Columns A:O of {tabs}, and the {tab_name('overview')}, {tab_name('log')} and {tab_name('state')} tabs. "
                                    "Anything you add in other columns or tabs is kept"],
        ["Row 1", "The time of the last run and the count per source for the last 7 days"],
        [f"{tab_name('log')} tab", "One row per topic per run: when, how long, what the sources returned, what was new, refreshed and sent to Slack, "
                                   f"and any error. The newest {LOG_ROWS} rows are kept"],
        ["Not covered", "Reddit (new API apps are blocked), LinkedIn and Telegram (no public search). Mentions there are added by hand as manual rows"],
    ]


# ---------------------------------------------------------------- collection

def collectors_for(topic: Topic) -> dict[str, Callable[[datetime], list[dict]]]:
    """Bind the keyless collectors to the topic's terms and pattern, by source name."""
    found: dict[str, Callable[[datetime], list[dict]]] = {
        "bluesky": partial(bluesky.fetch, queries=topic.bluesky, domain=topic.bluesky_domain),
        "hackernews": partial(hackernews.fetch, queries=topic.hackernews, pattern=topic.pattern),
        "googlenews": partial(googlenews.fetch, queries=topic.news, relevant=topic.headline, pattern=topic.pattern),
        "bingnews": partial(bingnews.fetch, queries=topic.news, relevant=topic.headline, pattern=topic.pattern),
        "mastodon": partial(mastodon.fetch, tags=topic.mastodon, pattern=topic.pattern),
    }
    if discourse.forums():  # DISCOURSE_FORUMS empty: nothing to search
        found["discourse"] = partial(discourse.fetch, queries=topic.discourse, pattern=topic.pattern)
    return found


def now_iso() -> str:
    """Now in UTC, ISO 8601 with seconds."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def x_record(p: dict) -> dict:
    """Turn a post from collectors/x.py into a collector record."""
    return {
        "source": "x",
        "url": p["url"],
        "author": p.get("author") or p.get("handle"),
        "handle": f"@{p['handle']}" if p.get("handle") else "",
        "author_followers": p.get("followers"),
        "text": p.get("text", ""),
        "posted_at": p["posted_at"],
        "likes": p.get("likes") or 0,
        "reposts": (p.get("reposts") or 0) + (p.get("quotes") or 0),
        "comments": p.get("replies") or 0,
        "views": p.get("views"),
        "extra": {"found_at": p.get("found_at")},
    }


def poll_x(topic: Topic, state: State) -> list[dict]:
    """Query the X recent search for the topic from where the State tab says, and move the cursor. Return the new posts."""
    since_id = state.get(f"x_since_id/{topic.name}")
    start = None
    if not since_id:
        # no cursor: the topic's X start time, else the last scan, else 10 minutes ago (re-reading the past is paid)
        start = topic.x_start or state.get(f"x_scanned_at/{topic.name}")
        if start:
            earliest = datetime.now(UTC) - xcol.RECENT
            try:
                if datetime.fromisoformat(start.replace("Z", "+00:00")) < earliest:
                    start = xcol.utc_iso(earliest)  # the recent search reaches 7 days back at most
            except ValueError:
                start = None
    posts, newest = xcol.scan(topic.x, since_id, start)
    state.set(f"x_scanned_at/{topic.name}", now_iso())
    if newest:
        state.set(f"x_since_id/{topic.name}", newest)
    return [x_record(p) for p in posts]


def excluded(topic: Topic, m: dict) -> bool:
    """Whether the mention is not the topic's: another thing with the name, by the topic's exclude pattern.

    The pattern is matched on the text and, for Bluesky, on the link card and alt
    texts too (the search matches on those).
    """
    if topic.exclude is None:
        return False
    return bool(topic.exclude.search(f"{m.get('text') or ''} {(m.get('extra') or {}).get('embed_text') or ''}"))


def collect(topic: Topic, since: datetime, state: State | None) -> tuple[list[dict], list[str]]:
    """Run every collector for the topic, and the X scan when `state` is given. Return (mentions, errors); a failing collector does not end the run."""
    mentions, errors = [], []
    for name, fetch in collectors_for(topic).items():
        try:
            got = [m for m in fetch(since) if not excluded(topic, m)]
            print(f"  {name:<11} {len(got):>4}")
            mentions.extend(got)
        except Exception as e:  # noqa: BLE001  (any failure of one collector stays inside it)
            print(f"  {name:<11} error: {e}", file=sys.stderr)
            errors.append(f"{name}: {e}")
    if state is not None:
        try:
            got = [m for m in poll_x(topic, state) if not excluded(topic, m)]
            print(f"  {'x':<11} {len(got):>4}  new")
            mentions.extend(got)
        except Exception as e:  # noqa: BLE001
            print(f"  {'x':<11} error: {e}", file=sys.stderr)
            errors.append(f"x: {e}")
    return mentions, errors


# ---------------------------------------------------------------- rows

def score(m: dict) -> float:
    """log10(followers+1)*1.5 + log10(engagement+1) - days/7; the spreadsheet computes the same in column K."""
    followers = m.get("author_followers") or 0
    engagement = (m.get("likes") or 0) + 2 * (m.get("comments") or 0) + 3 * (m.get("reposts") or 0) + (m.get("views") or 0) / 100
    posted = datetime.fromisoformat(m["posted_at"].replace("Z", "+00:00"))
    days = max((datetime.now(UTC) - posted).total_seconds() / 86400, 0)
    return round(math.log10(followers + 1) * 1.5 + math.log10(engagement + 1) - days / 7, 2)


SCORE_ARRAY_FORMULA = (
    "=ARRAYFORMULA(IF(B3:B=\"\",\"\",ROUND(LOG10(N(F3:F)+1)*1.5"
    "+LOG10(N(G3:G)+2*N(I3:I)+3*N(H3:H)+N(J3:J)/100+1)"
    "-(NOW()-DATEVALUE(LEFT(B3:B,10)))/7,2)))"
)  # the score() formula, computed by the spreadsheet in K3 for the whole column, with NOW() instead of 'today'


def local_time(iso: str) -> str:
    """ISO timestamp (any offset, Z or naive UTC) as "YYYY-MM-DD HH:MM:SS" in TIMEZONE; unparseable stays as is."""
    if not iso:
        return ""
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return iso
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(TZ).strftime("%Y-%m-%d %H:%M:%S")


def stamp() -> str:
    """Now as the spreadsheet shows times."""
    return datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")


def cell_time(value: object) -> datetime | None:
    """Parse a Found at or Posted at cell: the text the monitor writes, or a date typed by hand (a serial number); None when neither."""
    if isinstance(value, bool) or value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return datetime(1899, 12, 30, tzinfo=TZ) + timedelta(days=float(value))
    text = str(value)
    try:
        return datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=TZ)
    except ValueError:
        pass
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=TZ)


def profile_url(m: dict) -> str:
    """Where the handle points: the author's profile, or the outlet's site for news; "" when unknown."""
    handle = (m.get("handle") or "").strip()
    if not handle:
        return ""
    bare = handle.lstrip("@")
    source = m["source"]
    if source == "x":
        return f"https://x.com/{bare}"
    if source == "bluesky":
        return f"https://bsky.app/profile/{bare}"
    if source == "hackernews":
        return f"https://news.ycombinator.com/user?id={bare}"
    if source == "mastodon" and "@" in bare:
        user, instance = bare.split("@", 1)
        return f"https://{instance}/@{user}"
    if source == "discourse" and "@" in bare:
        user, forum = bare.split("@", 1)
        return f"https://{forum}/u/{user}"
    if source in NEWS_SOURCES:
        return f"https://{bare}"
    return ""


def handle_formula(m: dict) -> str:
    """Write the handle as a HYPERLINK formula to profile_url(); the plain handle when there is no link."""
    handle = m.get("handle") or ""
    url = profile_url(m)
    if not url:
        return handle
    quote = lambda s: s.replace('"', '""')  # noqa: E731
    return f'=HYPERLINK("{quote(url)}","{quote(handle)}")'


def num(v: object) -> object:
    """Turn a metric into a cell: None becomes an empty cell."""
    return "" if v is None else v


def metric_cells(m: dict) -> list:
    """Columns F:L of a mention: followers, likes, reposts, replies, views, K left to the formula (None is not written), text."""
    return [num(m.get("author_followers")), num(m.get("likes")), num(m.get("reposts")), num(m.get("comments")), num(m.get("views")),
            None, (m.get("text") or "")[:300]]


def to_row(m: dict) -> list:
    """Spreadsheet row A:O of a new mention, as it reads back: the handle as text (the link formula goes separately), O empty (not sent)."""
    return [
        local_time((m.get("extra") or {}).get("found_at") or now_iso()),
        local_time(m["posted_at"]),
        m["source"],
        m.get("author") or "",
        m.get("handle") or "",
        *metric_cells(m),
        m["url"],
        m["url"],
        "",
    ]


def title_key(text: object) -> str:
    """Title comparison key: lowercase, letters and digits only."""
    return re.sub(r"\W+", " ", str(text or "").lower()).strip()


def norm(v: object) -> object:
    """Normalize a cell value for comparison: empty and None alike, numbers as floats, the rest as text."""
    if v is None or v == "":
        return ""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    return str(v)


def merge(rows: list[list], mentions: list[dict]) -> tuple[list[dict], dict[int, list]]:
    """Match the mentions against the tab's rows (rows[0] is row FIRST_ROW).

    Return the mentions not in the tab, in arrival order, and the metric cells (F:L)
    of the known ones whose metrics changed, by row number. X posts are read once, so
    they are never refreshed. The same news on Google and Bing is one row: the first
    to arrive stays.
    """
    by_key: dict[str, tuple[int, list]] = {}
    news_titles: set[str] = set()
    for i, row in enumerate(rows):
        if not row[KEY]:
            continue  # a row added by hand, or emptied: not the monitor's
        by_key[str(row[KEY])] = (FIRST_ROW + i, row)
        if row[SOURCE] in NEWS_SOURCES:
            news_titles.add(title_key(row[TEXT]))
    new: list[dict] = []
    updates: dict[int, list] = {}
    for m in mentions:
        hit = by_key.get(m["url"])
        if hit:
            n, row = hit
            if m["source"] == "x":
                continue
            fresh = metric_cells(m)
            current = row[FOLLOWERS:TEXT + 1]
            if any(norm(a) != norm(b) for i, (a, b) in enumerate(zip(current, fresh, strict=True)) if i != SCORE - FOLLOWERS):
                updates[n] = fresh
            continue
        if m["source"] in NEWS_SOURCES:
            key = title_key(m["text"])
            if key in news_titles:
                continue
            news_titles.add(key)
        by_key[m["url"]] = (0, [])  # the same post from two queries: once
        new.append(m)
    return new, updates


def per_source(rows: list[list], since: datetime) -> Counter:
    """How many rows per source were posted since `since`, for the caption and the log."""
    return Counter(str(row[SOURCE]) for row in rows if (t := cell_time(row[POSTED])) and t >= since)


def caption_for(counts: Counter, total: int, new: int) -> str:
    """Caption for row 1 of the tab: the time of the run in TIMEZONE and the count per source."""
    when = datetime.now(TZ).strftime("%Y-%m-%d %H:%M") + f" {TZ_LABEL}"
    listed = " · ".join(f"{k} {v}" for k, v in sorted(counts.items()))
    return f"Last run: {when} · {total} mentions ({new} new this run) · last 7 days per source: {listed}"


# ---------------------------------------------------------------- the spreadsheet

def pad(row: Sequence) -> list:
    """Fill a row read from the tab to A:O."""
    return (list(row) + [""] * len(HEADER))[:len(HEADER)]


def read_tab(sheet: Sheets | None, topic: Topic) -> tuple[bool, list[list]]:
    """Read the topic's tab: whether row 2 is the header, and the rows from row 3 on. Empty when there is no spreadsheet or tab yet."""
    if sheet is None or topic.tab not in sheet.tabs():
        return False, []
    values = sheet.read(a1(topic.tab, f"A2:{LAST_COL}"))
    head = pad(values[0]) if values else []
    return head == header(), [pad(r) for r in values[1:]]


def blocks(updates: dict[int, list]) -> list[tuple[int, list[list]]]:
    """Group the updates by row number into contiguous blocks: (first row, rows)."""
    out: list[tuple[int, list[list]]] = []
    for n in sorted(updates):
        if out and out[-1][0] + len(out[-1][1]) == n:
            out[-1][1].append(updates[n])
        else:
            out.append((n, [updates[n]]))
    return out


def write_tab(sheet: Sheets, topic: Topic, has_header: bool, caption: str, updates: dict[int, list], new: list[dict], first_new: int) -> None:
    """Write the run into the tab: the header when missing, the caption, the changed metrics and the new rows at the end, then the formulas."""
    if sheet.ensure_tab(topic.tab):
        sheet.hide_columns(topic.tab, KEY, SENT + 1)
    data: list[tuple[str, list[list]]] = [(a1(topic.tab, "A1"), [[caption]])]
    if not has_header:
        data.append((a1(topic.tab, f"A2:{LAST_COL}2"), [header()]))
    for start, rows in blocks(updates):
        data.append((a1(topic.tab, f"F{start}:L{start + len(rows) - 1}"), rows))
    if new:
        last = first_new + len(new) - 1
        sheet.ensure_rows(topic.tab, last)
        data.append((a1(topic.tab, f"A{first_new}:{LAST_COL}{last}"), [to_row(m) for m in new]))
    sheet.write_many(data)
    formulas = [(a1(topic.tab, "K3"), [[SCORE_ARRAY_FORMULA]])]  # every run: the score column dies if K3 is cleared
    if new:
        formulas.append((a1(topic.tab, f"E{first_new}:E{first_new + len(new) - 1}"), [[handle_formula(m)] for m in new]))
    sheet.write_many(formulas, formulas=True)


def write_notes(sheet: Sheets, topics: Sequence[Topic]) -> None:
    """Write the readers' note to the overview tab, NOTES_ROWS tall so an older, longer note is cleared."""
    tab = tab_name("overview")
    sheet.ensure_tab(tab)
    rows = notes(topics)
    width = max(len(row) for row in rows)
    height = max(len(rows), NOTES_ROWS)
    padded = [row + [""] * (width - len(row)) for row in rows] + [[""] * width] * (height - len(rows))
    sheet.ensure_rows(tab, height)
    sheet.write(a1(tab, f"A1:{NOTES_LAST_COL}{height}"), padded)


def log_run(sheet: Sheets, topic: Topic, log: dict) -> None:
    """Append the topic's run to the Log tab, dropping the oldest rows past LOG_ROWS."""
    tab = tab_name("log")
    count = 0 if sheet.ensure_tab(tab) else len(sheet.read(a1(tab, "A:A")))
    if count == 0:
        sheet.write(a1(tab, "A1:J1"), [with_tz(LOG_HEADER)])
        count = 1
    if count - 1 >= LOG_ROWS:
        drop = count - LOG_ROWS
        sheet.delete_rows(tab, 1, 1 + drop)
        count -= drop
    sheet.ensure_rows(tab, count + 1)
    row = [stamp(), topic.name, log["seconds"], log["found"], log["new"], log["refreshed"], log["rows"], log["sent"],
           log["per_source"], "; ".join(log["errors"])[:2000]]
    sheet.write(a1(tab, f"A{count + 1}:J{count + 1}"), [row])


class State:
    """The State tab: one key, value and time per row. Read once, written when flushed after a change."""

    def __init__(self, sheet: Sheets) -> None:
        """Bind to the spreadsheet; nothing is read until the first get()."""
        self.sheet = sheet
        self.tab = tab_name("state")
        self.values: dict[str, str] | None = None
        self.times: dict[str, str] = {}
        self.dirty = False

    def load(self) -> dict[str, str]:
        """Read the tab, creating it on the first run."""
        if self.values is None:
            self.values = {}
            if not self.sheet.ensure_tab(self.tab):
                for row in self.sheet.read(a1(self.tab, "A2:C")):
                    row = (list(row) + ["", "", ""])[:3]
                    if row[0]:
                        value = row[1]
                        if isinstance(value, float) and value.is_integer():
                            value = int(value)  # an id typed by hand came back as a number
                        self.values[str(row[0])] = str(value)
                        self.times[str(row[0])] = str(row[2])
        return self.values

    def get(self, key: str) -> str | None:
        """Return the value of a key, None when unset."""
        return self.load().get(key) or None

    def set(self, key: str, value: str) -> None:
        """Change a value in memory; flush() writes it."""
        if self.load().get(key) != value:
            self.values[key] = value  # type: ignore[index]
            self.times[key] = stamp()
            self.dirty = True

    def flush(self) -> None:
        """Write the whole table when something changed."""
        if not self.dirty or self.values is None:
            return
        rows = [[k, v, self.times.get(k, "")] for k, v in sorted(self.values.items())]
        self.sheet.ensure_rows(self.tab, len(rows) + 1)
        self.sheet.write(a1(self.tab, f"A1:C{len(rows) + 1}"), [with_tz(STATE_HEADER), *rows])
        self.dirty = False


# ---------------------------------------------------------------- slack

def row_record(row: list) -> dict:
    """Turn a tab row into the collector record sinks/slack.py normalizes."""
    return {
        "source": str(row[SOURCE]),
        "url": str(row[URL] or row[KEY]),
        "author": str(row[AUTHOR] or ""),
        "handle": str(row[HANDLE] or ""),
        "author_followers": row[FOLLOWERS],
        "text": str(row[TEXT] or ""),
        "posted_at": str(row[POSTED] or ""),
        "likes": row[LIKES],
        "reposts": row[REPOSTS],
        "comments": row[REPLIES],
        "views": row[VIEWS],
    }


def send_slack(sheet: Sheets | None, topic: Topic, slack: slacksink.Slack | None, rows: list[list], dry_run: bool,
               since: datetime | None, label: str | None) -> int:
    """Send the rows with a Key and no Slack sent time (or show them, in dry-run), then record the time in O. Return how many went.

    Every message starts with `label` (the topic's name, when there are several).
    Rows posted before `since` are marked skipped instead. A Google News link resolved
    for the message is written back to the row's URL. What was sent is recorded even
    when a later message fails.
    """
    pending = [(FIRST_ROW + i, row) for i, row in enumerate(rows) if row[KEY] and not row[SENT]]
    skipped = [n for n, row in pending if since and (t := cell_time(row[POSTED])) and t < since]
    items = [(n, row, slacksink.normalize(row_record(row))) for n, row in pending if n not in skipped]
    fmt = slack.format if slack else slacksink.format_for(topic.slack_webhook)
    messages = slacksink.build_messages([it for _, _, it in items], HIGHLIGHT, fmt, label)
    row_of = {id(it): n for n, _, it in items}
    url_of = {n: (row[URL], it["url"]) for n, row, it in items}
    sent: list[int] = []
    try:
        for text, unfurl, its in messages:
            if dry_run:
                print("  slack message:\n" + "\n".join("    " + line for line in text.splitlines()))
            else:
                slack.post(text, unfurl)  # type: ignore[union-attr]
            sent.extend(row_of[id(it)] for it in its)
    finally:
        if not dry_run and sheet is not None:
            when = stamp()
            data = [(a1(topic.tab, f"O{n}"), [[when]]) for n in sent] + [(a1(topic.tab, f"O{n}"), [[SKIPPED]]) for n in skipped]
            data += [(a1(topic.tab, f"M{n}"), [[url_of[n][1]]]) for n in sent if url_of[n][1] != url_of[n][0]]
            sheet.write_many(data)
    if skipped:
        print(f"  slack: {len(skipped)} older than --slack-since marked {SKIPPED}")
    print(f"  slack: {len(sent)} mentions in {len(messages)} messages" if sent else "  slack: nothing new")
    return len(sent)


def mark_slack_sent(sheet: Sheets, topics: Sequence[Topic]) -> None:
    """Mark every pending row of every topic as skipped, so the next run sends only what comes after."""
    for topic in topics:
        _, rows = read_tab(sheet, topic)
        pending = [FIRST_ROW + i for i, row in enumerate(rows) if row[KEY] and not row[SENT]]
        sheet.write_many([(a1(topic.tab, f"O{n}"), [[SKIPPED]]) for n in pending])
        print(f"{topic.name}: {len(pending)} rows marked {SKIPPED}")


# ---------------------------------------------------------------- main

def run_topic(topic: Topic, sheet: Sheets | None, slack: slacksink.Slack | None, state: State | None, since: datetime,
              dry_run: bool, slack_since: datetime | None, label: str | None) -> dict:
    """Collect, update the tab and send to Slack for one topic. Return the numbers for the log; an error ends up in them."""
    started = time.monotonic()
    log = {"found": 0, "new": 0, "refreshed": 0, "rows": 0, "sent": 0, "per_source": "", "errors": []}
    try:
        mentions, errors = collect(topic, since, state)
        log["found"], log["errors"] = len(mentions), errors
        has_header, rows = read_tab(sheet, topic)
        new, updates = merge(rows, mentions)
        all_rows = rows + [to_row(m) for m in new]
        counts = per_source(all_rows, since)
        log.update(new=len(new), refreshed=len(updates), rows=len(all_rows), per_source=" · ".join(f"{k} {v}" for k, v in sorted(counts.items())))
        print(f"  {len(new)} new, {len(updates)} refreshed, {len(all_rows)} rows in the tab")
        if dry_run:
            print(f"\n  {caption_for(counts, len(all_rows), len(new))}")
            for m in sorted(new, key=score, reverse=True)[:15]:
                cells = to_row(m)[:URL + 1]
                cells[SCORE] = score(m)  # in the tab the formula computes it
                print("  " + " | ".join(" ".join(str(c).split())[:60] for c in cells if c != ""))
            print()
        else:
            write_tab(sheet, topic, has_header, caption_for(counts, len(all_rows), len(new)), updates, new, FIRST_ROW + len(rows))  # type: ignore[arg-type]
            if state is not None:
                state.flush()  # the X cursor moves once the posts are in the tab
        if slack is not None or dry_run:
            log["sent"] = send_slack(sheet, topic, slack, all_rows, dry_run, slack_since, label)
    except Exception as e:  # noqa: BLE001  (one topic's failure stays in its log row)
        traceback.print_exc()
        log["errors"].append(f"{type(e).__name__}: {e}")
    log["seconds"] = round(time.monotonic() - started, 1)
    return log


def run_once(topics: Sequence[Topic], sheet: Sheets | None, slacks: dict[str, slacksink.Slack], days: int, with_x: bool,
             dry_run: bool, slack_since: datetime | None) -> None:
    """One run over every topic, then the readers' note."""
    since = datetime.now(UTC) - timedelta(days=days)
    print(f"{datetime.now().strftime('%H:%M:%S')} collecting since {since.date()}")
    state = State(sheet) if sheet is not None and with_x else None
    for topic in topics:
        print(f"{topic.name}:")
        label = topic.name if len(topics) > 1 else None  # topics may share a channel: say which one a message is about
        log = run_topic(topic, sheet, slacks.get(topic.name), state, since, dry_run, slack_since, label)
        if sheet is not None and not dry_run:
            try:
                log_run(sheet, topic, log)
            except SheetsError as e:
                print(f"  log: {e}", file=sys.stderr)
    if sheet is not None and not dry_run:
        try:
            write_notes(sheet, topics)
        except SheetsError as e:
            print(f"notes: {e}", file=sys.stderr)


def parse_since(raw: str | None) -> datetime | None:
    """--slack-since as a time in TIMEZONE (an offset in the value wins)."""
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        sys.exit(f"--slack-since: not an ISO date: {raw!r}")
    return dt if dt.tzinfo else dt.replace(tzinfo=TZ)


def main() -> None:
    """Command line: configure from the environment variables and run once or in a loop."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--once", action="store_true", help="one run and exit")
    ap.add_argument("--dry-run", action="store_true", help="write and send nothing; show the new rows and the messages")
    ap.add_argument("--interval", type=int, default=300, help="seconds between runs (default 300)")
    ap.add_argument("--days", type=int, default=7, help="search window in days (default 7)")
    ap.add_argument("--x-interval", type=int, default=600, help="seconds between X queries (default 600)")
    ap.add_argument("--slack-since", help="mark as skipped, instead of sending, the posts earlier than this time in TIMEZONE (e.g. 2026-12-08T12:00)")
    ap.add_argument("--no-x", action="store_true", help="do not query the X API")
    ap.add_argument("--no-slack", action="store_true", help="do not post to Slack")
    ap.add_argument("--mark-slack-sent", action="store_true", help="mark every row still to send as skipped, without sending, and exit")
    args = ap.parse_args()

    load_dotenv()
    try:
        topics = load_topics()
        sheet = Sheets.from_env()
    except (ConfigError, SheetsError) as e:
        sys.exit(f"configuration: {e}")
    configure_timezone()
    if sheet is None and not args.dry_run:
        sys.exit("configuration: set SPREADSHEET_ID and GOOGLE_SERVICE_ACCOUNT_FILE or GOOGLE_SERVICE_ACCOUNT_JSON "
                 "(see .env.example); --dry-run runs without them")

    if args.mark_slack_sent:
        mark_slack_sent(sheet, topics)  # type: ignore[arg-type]
        return

    # dry-run never touches the X API, which is paid
    with_x = bool(os.environ.get("X_BEARER_TOKEN")) and not args.no_x and not args.dry_run
    slacks: dict[str, slacksink.Slack] = {}  # one sender per topic that has a channel and a credential
    if not args.dry_run and not args.no_slack:
        for topic in topics:
            if not topic.slack:
                continue
            try:
                slacks[topic.name] = slacksink.Slack(topic.slack_channel_id, topic.slack_webhook)
            except slacksink.SlackError:
                pass  # no credential for this channel: the tab is still updated

    def on(v: object) -> str:
        return "on" if v else "off"

    slack_on = ", ".join(sorted(slacks)) if slacks else ("on" if args.dry_run and not args.no_slack else "off")
    print(f"X {on(with_x)} · spreadsheet {on(sheet)} · slack {slack_on}" + (" · dry-run" if args.dry_run else "")
          + ("" if args.once or args.dry_run else f" · every {args.interval}s"))
    if not args.dry_run and not slacks:
        print("warning: Slack is off, only the spreadsheet will be updated", file=sys.stderr)

    slack_since = parse_since(args.slack_since)
    last_x = 0.0
    while True:
        poll_now = with_x and time.time() - last_x >= args.x_interval
        try:
            run_once(topics, sheet, slacks, args.days, poll_now, args.dry_run, slack_since)
            if poll_now:
                last_x = time.time()
        except Exception:  # noqa: BLE001  (the loop outlives any run)
            traceback.print_exc()
        if args.once or args.dry_run:
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
