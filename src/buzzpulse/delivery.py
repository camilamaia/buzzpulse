"""The Slack step of a run: which rows go, the sending, and the record of it in column O of the tab."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from buzzpulse.clock import cell_time, stamp
from buzzpulse.rows import FIRST_ROW, KEY, POSTED, SENT, URL, row_record
from buzzpulse.sheets import Sheets, a1
from buzzpulse.sinks.slack import Slack
from buzzpulse.sinks.slack_messages import build_messages, format_for, normalize
from buzzpulse.tab import read_tab
from buzzpulse.topics import Topic

__all__ = ["HIGHLIGHT", "SKIPPED", "mark_slack_sent", "send_slack"]

HIGHLIGHT = 1000  # followers from which a mention gets its own Slack message
SKIPPED = "skipped"  # in O: not sent, by --slack-since or --mark-slack-sent


def send_slack(
    sheet: Sheets | None,
    topic: Topic,
    slack: Slack | None,
    rows: list[list],
    dry_run: bool,
    since: datetime | None,
    label: str | None,
) -> int:
    """Send the rows with a Key and no Slack sent time (or show them, in dry-run), then record the time in O. Return how many went.

    Rows posted before `since` are marked skipped instead. A Google News link resolved
    for the message is written back to the row's URL. What was sent is recorded even
    when a later message fails. Every message starts with `label` (the topic's name,
    when there are several).
    """
    pending = [(FIRST_ROW + i, row) for i, row in enumerate(rows) if row[KEY] and not row[SENT]]
    skipped = [n for n, row in pending if since and (t := cell_time(row[POSTED])) and t < since]
    items = [(n, row, normalize(row_record(row))) for n, row in pending if n not in skipped]
    fmt = slack.format if slack else format_for(topic.slack_webhook)
    messages = build_messages([it for _, _, it in items], HIGHLIGHT, fmt, label)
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
            data = [(a1(topic.tab, f"O{n}"), [[when]]) for n in sent] + [
                (a1(topic.tab, f"O{n}"), [[SKIPPED]]) for n in skipped
            ]
            data += [
                (a1(topic.tab, f"M{n}"), [[url_of[n][1]]])
                for n in sent
                if url_of[n][1] != url_of[n][0]
            ]
            sheet.write_many(data)
    if skipped:
        print(f"  slack: {len(skipped)} older than --slack-since marked {SKIPPED}")
    print(
        f"  slack: {len(sent)} mentions in {len(messages)} messages"
        if sent
        else "  slack: nothing new"
    )
    return len(sent)


def mark_slack_sent(sheet: Sheets, topics: Sequence[Topic]) -> None:
    """Mark every pending row of every topic as skipped, so the next run sends only what comes after."""
    for topic in topics:
        _, rows = read_tab(sheet, topic)
        pending = [FIRST_ROW + i for i, row in enumerate(rows) if row[KEY] and not row[SENT]]
        sheet.write_many([(a1(topic.tab, f"O{n}"), [[SKIPPED]]) for n in pending])
        print(f"{topic.name}: {len(pending)} rows marked {SKIPPED}")
