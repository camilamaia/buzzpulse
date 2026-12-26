"""One run of the monitor: every collector, the spreadsheet and Slack, for each topic.

The spreadsheet is the only store (SPREADSHEET_ID, written as a Google service account:
see sheets.py). Each topic (topics.py reads them from the environment or the .env: one
topic from TERMS and friends, or several named in TOPICS) has a tab, described in
rows.py: new mentions go at the end, known ones have their metrics refreshed in place.
A Log tab (runlog.py) gets one row per topic per run, a State tab (state.py) keeps the
X cursor, and the overview tab (overview.py) a note for the readers.

Each run, for each topic: fetch the mentions of the last `days` days from every
collector (Bluesky, Hacker News, Google News, Bing News, Mastodon, Discourse) with the
topic's terms, plus the X recent search when it is on, skipping the sources named in
SOURCES_OFF; read the tab; append what is new and refresh what changed (merge.py,
tab.py); then send to Slack the rows not sent yet and record the time (delivery.py);
with several topics every message starts with the topic's name, since topics may share
a channel. A failing collector, topic or step does not stop the others, and the Log tab
records the error. The command line that runs this
once or in a loop is cli.py.
"""

from __future__ import annotations

import sys
import time
import traceback
from collections import Counter
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from functools import partial

from buzzpulse import judge
from buzzpulse.clock import now_iso
from buzzpulse.collectors import bingnews, bluesky, discourse, googlenews, hackernews, mastodon
from buzzpulse.collectors import x as xcol
from buzzpulse.delivery import send_slack
from buzzpulse.dropped import read_dropped, write_dropped
from buzzpulse.env import sources_off
from buzzpulse.errors import SheetsError
from buzzpulse.merge import caption_for, merge, per_source
from buzzpulse.overview import write_notes
from buzzpulse.rows import FIRST_ROW, SCORE, URL, score, to_row
from buzzpulse.runlog import log_run
from buzzpulse.sheets import Sheets
from buzzpulse.sinks.slack import Slack
from buzzpulse.state import State
from buzzpulse.tab import read_tab, write_tab
from buzzpulse.topics import Topic

__all__ = [
    "collect",
    "collectors_for",
    "excluded",
    "poll_x",
    "run_once",
    "run_topic",
    "show_dropped",
    "x_record",
]

Collector = Callable[[datetime], list[dict]]


# ---------------------------------------------------------------- collection


def collectors_for(topic: Topic) -> dict[str, Collector]:
    """Bind the keyless collectors to the topic's terms and pattern, by source name, without the ones SOURCES_OFF names."""
    found: dict[str, Collector] = {
        "bluesky": partial(bluesky.fetch, queries=topic.bluesky, domain=topic.bluesky_domain),
        "hackernews": partial(hackernews.fetch, queries=topic.hackernews, pattern=topic.pattern),
        "googlenews": partial(
            googlenews.fetch, queries=topic.news, relevant=topic.headline, pattern=topic.pattern
        ),
        "bingnews": partial(
            bingnews.fetch, queries=topic.news, relevant=topic.headline, pattern=topic.pattern
        ),
        "mastodon": partial(mastodon.fetch, tags=topic.mastodon, pattern=topic.pattern),
    }
    if discourse.forums():  # DISCOURSE_FORUMS empty: nothing to search
        found["discourse"] = partial(
            discourse.fetch, queries=topic.discourse, pattern=topic.pattern
        )
    off = sources_off()
    return {name: fetch for name, fetch in found.items() if name not in off}


def x_record(p: dict) -> dict:
    """Turn a post from the X collector into a collector record; `extra` carries the post a reply or a quote answers and the Article the post is, for the judge."""
    extra = {"found_at": p.get("found_at"), "reply": bool(p.get("is_reply"))}
    extra.update({k: p[k] for k in ("reply_to", "quote_of", "article") if p.get(k)})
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
        "extra": extra,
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
    return bool(
        topic.exclude.search(
            f"{m.get('text') or ''} {(m.get('extra') or {}).get('embed_text') or ''}"
        )
    )


def collect(topic: Topic, since: datetime, state: State | None) -> tuple[list[dict], list[str]]:
    """Run every collector for the topic, and the X scan when `state` is given and X is not off. Return (mentions, errors); a failing collector does not end the run."""
    mentions, errors = [], []
    sources: dict[str, Callable[[], list[dict]]] = {
        name: partial(fetch, since) for name, fetch in collectors_for(topic).items()
    }
    if state is not None and "x" not in sources_off():
        sources["x"] = partial(poll_x, topic, state)
    for name, fetch in sources.items():
        try:
            got = [m for m in fetch() if not excluded(topic, m)]
            print(f"  {name:<11} {len(got):>4}" + ("  new" if name == "x" else ""))
            mentions.extend(got)
        except Exception as e:  # noqa: BLE001  (any failure of one collector stays inside it)
            print(f"  {name:<11} error: {e}", file=sys.stderr)
            errors.append(f"{name}: {e}")
    return mentions, errors


# ---------------------------------------------------------------- a run


def run_topic(
    topic: Topic,
    sheet: Sheets | None,
    slack: Slack | None,
    state: State | None,
    since: datetime,
    dry_run: bool,
    slack_since: datetime | None,
    label: str | None,
) -> dict:
    """Collect, judge, update the tab and send to Slack for one topic. Return the numbers for the log; an error ends up in them."""
    started = time.monotonic()
    log = {
        "found": 0,
        "new": 0,
        "dropped": 0,
        "refreshed": 0,
        "rows": 0,
        "sent": 0,
        "per_source": "",
        "errors": [],
    }
    try:
        mentions, errors = collect(topic, since, state)
        log["found"], log["errors"] = len(mentions), errors
        has_header, rows = read_tab(sheet, topic)
        known = read_dropped(sheet, topic)  # dropped before: not read again
        new, updates = merge(rows, [m for m in mentions if m["url"] not in known])
        dropped: list[tuple[dict, str]] = []
        if judge.enabled() and topic.about:
            verdicts = judge.judge(topic, new)
            new, dropped = verdicts.kept, verdicts.dropped
            log["dropped"] = len(dropped)
            log["errors"].extend(verdicts.errors)
            for error in verdicts.errors:
                print(f"  {error}", file=sys.stderr)
            print(f"  judge: {len(dropped)} of {len(new) + len(dropped)} new not about the topic")
        all_rows = rows + [to_row(m) for m in new]
        counts = per_source(all_rows, since)
        log.update(
            new=len(new),
            refreshed=len(updates),
            rows=len(all_rows),
            per_source=" · ".join(f"{k} {v}" for k, v in sorted(counts.items())),
        )
        print(f"  {len(new)} new, {len(updates)} refreshed, {len(all_rows)} rows in the tab")
        if dry_run:
            show_dry_run(caption_for(counts, len(all_rows), len(new)), new)
            show_dropped(dropped)
        else:
            write_tab(
                sheet,
                topic,
                has_header,
                caption_for(counts, len(all_rows), len(new)),
                updates,
                new,
                FIRST_ROW + len(rows),
            )  # type: ignore[arg-type]
            write_dropped(sheet, topic, dropped)  # type: ignore[arg-type]
            if state is not None:
                state.flush()  # the X cursor moves once the posts are in the tab
        if slack is not None or dry_run:
            log["sent"] = send_slack(sheet, topic, slack, all_rows, dry_run, slack_since, label)
    except Exception as e:  # noqa: BLE001  (one topic's failure stays in its log row)
        traceback.print_exc()
        log["errors"].append(f"{type(e).__name__}: {e}")
    log["seconds"] = round(time.monotonic() - started, 1)
    return log


def show_dry_run(caption: str, new: list[dict]) -> None:
    """Print what a run would write: the caption and the 15 best new rows."""
    print(f"\n  {caption}")
    for m in sorted(new, key=score, reverse=True)[:15]:
        cells = to_row(m)[: URL + 1]
        cells[SCORE] = score(m)  # in the tab the formula computes it
        print("  " + " | ".join(" ".join(str(c).split())[:60] for c in cells if c != ""))
    print()


def show_dropped(dropped: list[tuple[dict, str]]) -> None:
    """Print what the judge left out and why."""
    for m, why in dropped:
        print(
            f"  dropped: {m['url']}\n    {' '.join((m.get('text') or '').split())[:100]}\n    {why}"
        )
    if dropped:
        print()


def run_once(
    topics: Sequence[Topic],
    sheet: Sheets | None,
    slacks: dict[str, Slack],
    days: int,
    with_x: bool,
    dry_run: bool,
    slack_since: datetime | None,
) -> None:
    """One run over every topic, then the readers' note."""
    since = datetime.now(UTC) - timedelta(days=days)
    print(f"{datetime.now().strftime('%H:%M:%S')} collecting since {since.date()}")
    state = State(sheet) if sheet is not None and with_x else None
    readers = Counter(
        t.slack_webhook or t.slack_channel_id for t in topics if t.slack
    )  # topics per Slack destination
    for topic in topics:
        print(f"{topic.name}:")
        shared = readers[topic.slack_webhook or topic.slack_channel_id] > 1 or (
            dry_run and len(topics) > 1
        )
        label = (
            topic.name if shared else None
        )  # topics sharing a channel: say which one a message is about
        log = run_topic(
            topic, sheet, slacks.get(topic.name), state, since, dry_run, slack_since, label
        )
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
