"""delivery.py: which rows go to Slack, what is recorded in column O, and the one-off mark of the pending rows."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from buzzpulse.delivery import SKIPPED, mark_slack_sent, send_slack
from buzzpulse.errors import SlackError
from buzzpulse.rows import SENT, header, pad, to_row
from buzzpulse.topics import load_topics
from tests.fakes import FakeSheet, FakeSlack


def test_send_slack_sends_the_rows_with_a_key_and_no_sent_time(topic, sheet, slack, mention):
    rows = [to_row(mention(url="u1")), to_row(mention(url="u2"))]
    rows[1][SENT] = "2026-12-01 00:00:00"  # already sent
    rows.append(
        pad(["", "", "manual (linkedin)", "", "", "", "", "", "", "", "", "t", "https://x", "", ""])
    )  # no key
    assert send_slack(sheet, topic, slack, rows, dry_run=False, since=None, label=None) == 1
    assert len(slack.posts) == 1
    assert "u1" in slack.posts[0][0]


def test_send_slack_records_the_time_in_column_o(topic, sheet, slack, mention, frozen_now):
    send_slack(
        sheet, topic, slack, [to_row(mention(url="u1"))], dry_run=False, since=None, label=None
    )
    assert sheet.written == [("'Mentions'!O3", [["2026-12-22 12:00:00"]])]


def test_send_slack_marks_the_rows_older_than_since_skipped(topic, sheet, slack, mention):
    rows = [to_row(mention(url="u1", posted_at="2026-12-01T00:00:00Z"))]
    assert (
        send_slack(
            sheet,
            topic,
            slack,
            rows,
            dry_run=False,
            since=datetime(2026, 12, 22, tzinfo=UTC),
            label=None,
        )
        == 0
    )
    assert slack.posts == []
    assert sheet.written == [("'Mentions'!O3", [[SKIPPED]])]


def test_send_slack_dry_run_prints_and_writes_nothing(topic, mention, capsys):
    assert (
        send_slack(
            None, topic, None, [to_row(mention(url="u1"))], dry_run=True, since=None, label=None
        )
        == 1
    )
    assert "slack message:" in capsys.readouterr().out


def test_send_slack_opens_every_message_with_the_label(topic, sheet, slack, mention):
    send_slack(
        sheet, topic, slack, [to_row(mention(url="u1"))], dry_run=False, since=None, label="acme"
    )
    assert slack.posts[0][0].startswith("*acme* · ")


def test_send_slack_records_what_went_before_a_failure(topic, sheet, mention, frozen_now):
    """A standalone message for the big account, then a digest that fails: the first row is still recorded."""
    rows = [
        to_row(mention(url="u1", author_followers=5000)),
        to_row(mention(url="u2", author_followers=10)),
    ]
    slack = FakeSlack(fail_at=2)
    with pytest.raises(SlackError):
        send_slack(sheet, topic, slack, rows, dry_run=False, since=None, label=None)
    assert sheet.written == [("'Mentions'!O3", [["2026-12-22 12:00:00"]])]


def test_send_slack_writes_a_resolved_news_link_back_to_the_row(
    topic, sheet, slack, mention, news_link, frozen_now
):
    redirect, direct = news_link
    row = to_row(mention(source="googlenews", url=redirect, handle="example.com", author="Example"))
    send_slack(sheet, topic, slack, [row], dry_run=False, since=None, label=None)
    assert ("'Mentions'!M3", [[direct]]) in sheet.written


def test_mark_slack_sent_marks_every_pending_row_of_every_topic(monkeypatch, mention, capsys):
    monkeypatch.setenv("TOPICS", "a,b")
    monkeypatch.setenv("TOPIC_A_TERMS", "x")
    monkeypatch.setenv("TOPIC_B_TERMS", "y")
    sent = to_row(mention(url="u1"))
    sent[SENT] = "2026-12-01 00:00:00"
    sheet = FakeSheet(
        tabs=("A mentions", "B mentions"),
        rows=[header(), sent, to_row(mention(url="u2")), to_row(mention(url="u3"))],
    )
    mark_slack_sent(sheet, load_topics())
    assert sheet.written == [
        ("'A mentions'!O4", [[SKIPPED]]),
        ("'A mentions'!O5", [[SKIPPED]]),
        ("'B mentions'!O4", [[SKIPPED]]),
        ("'B mentions'!O5", [[SKIPPED]]),
    ]
    assert capsys.readouterr().out == "a: 2 rows marked skipped\nb: 2 rows marked skipped\n"
