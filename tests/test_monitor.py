"""monitor.py: a run's steps with fake collectors, a fake sheet and a fake Slack."""

from __future__ import annotations

from datetime import timedelta

import pytest

from buzzpulse import judge, monitor
from buzzpulse.collectors import x as xcol
from buzzpulse.errors import FetchError, SheetsError
from buzzpulse.monitor import (
    collect,
    collectors_for,
    excluded,
    poll_x,
    run_once,
    run_topic,
    x_record,
)
from buzzpulse.rows import header, to_row
from buzzpulse.state import State
from buzzpulse.topics import load_topics
from tests.fakes import FakeSheet


def test_x_record_maps_the_fields():
    rec = x_record(
        {
            "url": "https://x.com/ann/status/1",
            "handle": "ann",
            "author": None,
            "followers": 5,
            "text": "t",
            "posted_at": "2026-12-22T00:00:00.000Z",
            "likes": None,
            "reposts": 1,
            "quotes": 2,
            "replies": 3,
            "views": 4,
            "found_at": "f",
        }
    )
    assert (
        rec["author"],
        rec["handle"],
        rec["likes"],
        rec["reposts"],
        rec["comments"],
        rec["views"],
    ) == ("ann", "@ann", 0, 3, 3, 4)
    assert rec["extra"] == {"found_at": "f", "reply": False}


def test_x_record_says_when_the_post_is_a_reply():
    rec = x_record(
        {
            "url": "u",
            "posted_at": "2026-12-22T00:00:00.000Z",
            "public_metrics": {},
            "is_reply": True,
        }
    )
    assert rec["extra"]["reply"] is True
    assert "reply_to" not in rec["extra"]  # the API did not give the post answered


def test_x_record_keeps_the_post_a_reply_or_a_quote_answers():
    answered = {"handle": "bob", "text": "which host?"}
    rec = x_record(
        {
            "url": "u",
            "posted_at": "2026-12-22T00:00:00.000Z",
            "is_reply": True,
            "reply_to": answered,
            "quote_of": None,
        }
    )
    assert rec["extra"] == {"found_at": None, "reply": True, "reply_to": answered}


def test_x_record_keeps_the_article_the_post_is():
    art = {"title": "Alice", "text": "Down, down, down."}
    rec = x_record(
        {"url": "u", "posted_at": "2026-12-22T00:00:00.000Z", "article": art, "reply_to": None}
    )
    assert rec["extra"] == {"found_at": None, "reply": False, "article": art}


def test_excluded_matches_the_text(make_topic):
    t = make_topic(EXCLUDE=r"acme\s+corp")
    assert excluded(t, {"text": "Acme Corp news"})
    assert not excluded(t, {"text": "acme io"})


def test_excluded_matches_the_embed_too(make_topic):
    t = make_topic(EXCLUDE=r"acme\s+corp")
    assert excluded(t, {"text": "look", "extra": {"embed_text": "acme corp card"}})


def test_excluded_is_never_true_without_a_pattern(topic):
    assert not excluded(topic, {"text": "Acme Corp"})


def test_collectors_for_binds_the_keyless_sources(topic):
    assert set(collectors_for(topic)) == {
        "bluesky",
        "hackernews",
        "googlenews",
        "bingnews",
        "mastodon",
    }


def test_collectors_for_adds_discourse_with_forums(monkeypatch, topic):
    monkeypatch.setenv("DISCOURSE_FORUMS", "meta.discourse.org")
    assert "discourse" in collectors_for(topic)


def test_collectors_for_leaves_out_the_sources_turned_off(monkeypatch, topic):
    monkeypatch.setenv("DISCOURSE_FORUMS", "meta.discourse.org")
    monkeypatch.setenv("SOURCES_OFF", "googlenews,bingnews,discourse")
    assert set(collectors_for(topic)) == {"bluesky", "hackernews", "mastodon"}


def test_collect_leaves_x_out_when_it_is_off(monkeypatch, topic, sheet, frozen_now):
    monkeypatch.setenv("SOURCES_OFF", "x")
    monkeypatch.setattr(monitor, "collectors_for", lambda _topic: {})
    monkeypatch.setattr(monitor, "poll_x", lambda _topic, _state: [{"text": "from x", "extra": {}}])
    assert collect(topic, frozen_now, State(sheet)) == ([], [])


def test_collect_keeps_going_when_a_collector_fails(monkeypatch, topic, frozen_now, capsys):
    def down(since):
        raise FetchError("down")

    monkeypatch.setattr(
        monitor,
        "collectors_for",
        lambda _topic: {"a": down, "b": lambda since: [{"text": "acme", "extra": {}}]},
    )
    mentions, errors = collect(topic, frozen_now, None)
    assert mentions == [{"text": "acme", "extra": {}}]
    assert errors == ["a: down"]
    assert "a           error: down" in capsys.readouterr().err


def test_collect_drops_the_excluded_mentions(monkeypatch, make_topic, frozen_now):
    t = make_topic(EXCLUDE="corp")
    monkeypatch.setattr(
        monitor,
        "collectors_for",
        lambda _topic: {
            "a": lambda since: [{"text": "acme corp", "extra": {}}, {"text": "acme", "extra": {}}]
        },
    )
    assert collect(t, frozen_now, None) == ([{"text": "acme", "extra": {}}], [])


def test_collect_polls_x_only_with_a_state(monkeypatch, topic, sheet, frozen_now):
    monkeypatch.setattr(monitor, "collectors_for", lambda _topic: {})
    monkeypatch.setattr(monitor, "poll_x", lambda _topic, _state: [{"text": "from x", "extra": {}}])
    assert collect(topic, frozen_now, None) == ([], [])
    assert collect(topic, frozen_now, State(sheet)) == ([{"text": "from x", "extra": {}}], [])


@pytest.fixture
def scan(monkeypatch):
    """Replace the X scan: record its arguments, return what the test put in `scan.result`."""
    calls = []

    def fake(query, since_id, start_time):
        calls.append((query, since_id, start_time))
        return fake.result

    fake.result = ([], None)
    fake.calls = calls
    monkeypatch.setattr(monitor.xcol, "scan", fake)
    return fake


def test_poll_x_continues_from_the_cursor_and_moves_it(topic, scan, frozen_now):
    sheet = FakeSheet(tabs=("State",), rows=[["x_since_id/mentions", "100", "t"]])
    state = State(sheet)
    scan.result = (
        [
            {
                "url": "https://x.com/ann/status/101",
                "handle": "ann",
                "posted_at": "2026-12-22T11:00:00.000Z",
            }
        ],
        "101",
    )
    posts = poll_x(topic, state)
    assert scan.calls == [(topic.x, "100", None)]
    assert [p["url"] for p in posts] == ["https://x.com/ann/status/101"]
    assert state.get("x_since_id/mentions") == "101"
    assert state.get("x_scanned_at/mentions") == "2026-12-22T12:00:00+00:00"


@pytest.mark.parametrize(
    ("x_start", "scanned_at", "start"),
    [
        pytest.param(
            "2026-12-20T00:00:00Z", None, "2026-12-20T00:00:00Z", id="the-topic-start-time"
        ),
        pytest.param(
            None, "2026-12-22T11:50:00+00:00", "2026-12-22T11:50:00+00:00", id="else-the-last-scan"
        ),
        pytest.param("not a date", None, None, id="junk-means-the-default"),
        pytest.param(None, None, None, id="else-ten-minutes-ago-by-the-scan"),
    ],
)
def test_poll_x_without_a_cursor_starts_where_the_configuration_says(
    make_topic, scan, frozen_now, x_start, scanned_at, start
):
    t = make_topic(**({"X_START_TIME": x_start} if x_start else {}))
    sheet = FakeSheet(
        tabs=("State",), rows=[["x_scanned_at/mentions", scanned_at, "t"]] if scanned_at else []
    )
    poll_x(t, State(sheet))
    assert scan.calls == [(t.x, None, start)]


def test_poll_x_never_starts_further_back_than_the_search_reaches(
    make_topic, scan, frozen_now, sheet
):
    t = make_topic(X_START_TIME="2026-11-01T00:00:00Z")
    poll_x(t, State(sheet))
    assert scan.calls == [(t.x, None, xcol.utc_iso(frozen_now - xcol.RECENT))]


def test_run_topic_collects_merges_writes_and_sends(monkeypatch, topic, slack, mention, frozen_now):
    sheet = FakeSheet(tabs=("Mentions",), rows=[header(), to_row(mention(url="u1", likes=1))])
    monkeypatch.setattr(
        monitor,
        "collect",
        lambda _topic, since, state: ([mention(url="u1", likes=5), mention(url="u2")], ["x: down"]),
    )
    log = run_topic(
        topic,
        sheet,
        slack,
        None,
        since=frozen_now - timedelta(days=7),
        dry_run=False,
        slack_since=None,
        label=None,
    )
    assert log == {
        "found": 2,
        "new": 1,
        "dropped": 0,
        "refreshed": 1,
        "rows": 2,
        "sent": 2,
        "per_source": "bluesky 2",
        "errors": ["x: down"],
        "seconds": 0.0,
    }
    ranges = [rng for rng, _ in sheet.written]
    assert ranges[:3] == ["'Mentions'!A1", "'Mentions'!F3:L3", "'Mentions'!A4:O4"]
    assert sorted(ranges[3:]) == ["'Mentions'!O3", "'Mentions'!O4"]
    assert len(slack.posts) == 2


def test_run_topic_dry_run_writes_nothing_and_shows_the_run(
    monkeypatch, topic, mention, frozen_now, capsys
):
    monkeypatch.setattr(monitor, "collect", lambda _topic, since, state: ([mention(url="u1")], []))
    log = run_topic(
        topic, None, None, None, since=frozen_now, dry_run=True, slack_since=None, label=None
    )
    assert (log["new"], log["sent"]) == (1, 1)
    out = capsys.readouterr().out
    assert "Last run: 2026-12-22 12:00 UTC · 1 mentions (1 new this run)" in out
    assert "slack message:" in out


def test_run_topic_keeps_a_failure_in_the_log(monkeypatch, topic, frozen_now, capsys):
    def boom(_topic, since, state):
        raise RuntimeError("the tab is gone")

    monkeypatch.setattr(monitor, "collect", boom)
    log = run_topic(
        topic, None, None, None, since=frozen_now, dry_run=True, slack_since=None, label=None
    )
    assert log["errors"] == ["RuntimeError: the tab is gone"]
    assert "RuntimeError: the tab is gone" in capsys.readouterr().err


def test_run_topic_flushes_the_state_once_the_tab_is_written(monkeypatch, topic, sheet, frozen_now):
    state = State(sheet)
    state.set("x_since_id/mentions", "7")
    monkeypatch.setattr(monitor, "collect", lambda _topic, since, _state: ([], []))
    run_topic(
        topic, sheet, None, state, since=frozen_now, dry_run=False, slack_since=None, label=None
    )
    assert (
        "'State'!A1:C2",
        [["Key", "Value", "Updated at (UTC)"], ["x_since_id/mentions", "7", "2026-12-22 12:00:00"]],
    ) in sheet.written


@pytest.fixture
def steps(monkeypatch):
    """Replace the three steps of run_once by recorders: run_topic, log_run and write_notes."""
    ran, logged, noted = [], [], []
    monkeypatch.setattr(
        monitor,
        "run_topic",
        lambda topic, sheet, slack, state, since, dry_run, slack_since, label: (
            ran.append((topic.name, slack, state is not None, since, label)) or {"seconds": 0}
        ),
    )
    monkeypatch.setattr(monitor, "log_run", lambda sheet, topic, log: logged.append(topic.name))
    monkeypatch.setattr(
        monitor, "write_notes", lambda sheet, topics: noted.append([t.name for t in topics])
    )
    return ran, logged, noted


def test_run_once_runs_every_topic_with_its_sender_then_logs_and_writes_the_notes(
    monkeypatch, sheet, steps, frozen_now
):
    monkeypatch.setenv("TOPICS", "a,b")
    monkeypatch.setenv("TOPIC_A_TERMS", "x")
    monkeypatch.setenv("TOPIC_B_TERMS", "y")
    run_once(
        load_topics(),
        sheet,
        {"b": "sender b"},
        days=7,
        with_x=True,
        dry_run=False,
        slack_since=None,
    )
    ran, logged, noted = steps
    since = frozen_now - timedelta(days=7)
    assert ran == [
        ("a", None, True, since, None),
        ("b", "sender b", True, since, None),
    ]  # separate channels: no label
    assert logged == ["a", "b"]
    assert noted == [["a", "b"]]


@pytest.mark.parametrize(
    ("destinations", "dry_run", "labels"),
    [
        pytest.param(
            ("https://hooks.slack.com/x", "https://hooks.slack.com/x"),
            False,
            ("a", "b"),
            id="one-webhook-for-both-labels",
        ),
        pytest.param(
            ("https://hooks.slack.com/x", "https://hooks.slack.com/y"),
            False,
            (None, None),
            id="one-webhook-each-does-not",
        ),
        pytest.param(
            ("https://hooks.slack.com/x", "https://hooks.slack.com/y"),
            True,
            ("a", "b"),
            id="a-dry-run-labels-to-tell-them-apart",
        ),
    ],
)
def test_run_once_labels_the_messages_only_when_topics_share_a_channel(
    monkeypatch, sheet, steps, destinations, dry_run, labels
):
    monkeypatch.setenv("TOPICS", "a,b")
    for name, webhook in zip(("A", "B"), destinations, strict=True):
        monkeypatch.setenv(f"TOPIC_{name}_TERMS", name.lower())
        monkeypatch.setenv(f"TOPIC_{name}_SLACK_WEBHOOK_URL", webhook)
    run_once(load_topics(), sheet, {}, days=7, with_x=False, dry_run=dry_run, slack_since=None)
    assert tuple(label for _, _, _, _, label in steps[0]) == labels


def test_run_once_with_one_topic_labels_nothing(topic, sheet, steps, frozen_now):
    run_once([topic], sheet, {}, days=7, with_x=False, dry_run=False, slack_since=None)
    assert steps[0] == [("mentions", None, False, frozen_now - timedelta(days=7), None)]


def test_run_once_dry_run_neither_logs_nor_writes_the_notes(topic, sheet, steps, frozen_now):
    run_once([topic], sheet, {}, days=7, with_x=False, dry_run=True, slack_since=None)
    ran, logged, noted = steps
    assert len(ran) == 1
    assert (logged, noted) == ([], [])


def test_run_once_survives_a_failing_log_or_notes(monkeypatch, topic, sheet, frozen_now, capsys):
    def down(*args):
        raise SheetsError("quota")

    monkeypatch.setattr(monitor, "run_topic", lambda *args: {})
    monkeypatch.setattr(monitor, "log_run", down)
    monkeypatch.setattr(monitor, "write_notes", down)
    run_once([topic], sheet, {}, days=7, with_x=False, dry_run=False, slack_since=None)
    err = capsys.readouterr().err
    assert "log: quota" in err
    assert "notes: quota" in err


# ---------------------------------------------------------------- the judge


@pytest.fixture
def judged(monkeypatch, make_topic):
    """Turn the judge on for the topic acme, with a fake that drops every mention whose text says 'cartoon'."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-x")
    t = make_topic(ABOUT="Acme, the cloud provider")
    seen: list[list[dict]] = []

    def fake(topic, mentions):
        seen.append(mentions)
        out = judge.Verdicts(
            errors=["judge: one batch failed"] if any("fail" in m["text"] for m in mentions) else []
        )
        for m in mentions:
            (out.dropped if "cartoon" in m["text"] else out.kept).append(
                (m, "the cartoon") if "cartoon" in m["text"] else m
            )
        return out

    monkeypatch.setattr(judge, "judge", fake)
    return t, seen


def test_run_topic_judges_the_new_mentions_and_writes_the_dropped_ones(
    monkeypatch, judged, slack, mention, frozen_now
):
    t, seen = judged
    sheet = FakeSheet(tabs=("Mentions",), rows=[header(), to_row(mention(url="u1"))])
    monkeypatch.setattr(
        monitor,
        "collect",
        lambda _topic, since, state: (
            [
                mention(url="u1", text="cartoon"),
                mention(url="u2", text="acme cloud"),
                mention(url="u3", text="cartoon anvil"),
            ],
            [],
        ),
    )
    log = run_topic(t, sheet, slack, None, frozen_now - timedelta(days=7), False, None, None)
    assert [m["url"] for m in seen[0]] == ["u2", "u3"]  # u1 is in the tab already: not judged again
    assert (log["new"], log["dropped"], log["sent"], log["errors"]) == (1, 1, 2, [])
    assert [rng for rng, _ in sheet.written if "Dropped" in rng] == [
        "'Dropped'!A1:I1",
        "'Dropped'!A2:I2",
    ]
    (dropped_rows,) = [rows for rng, rows in sheet.written if rng == "'Dropped'!A2:I2"]
    assert dropped_rows[0][-3:] == ["u3", "u3", "the cartoon"]
    assert all("u3" not in text for text, _ in slack.posts)


def test_run_topic_leaves_out_what_was_dropped_before(monkeypatch, judged, mention, frozen_now):
    t, seen = judged
    sheet = FakeSheet(
        tabs=("Mentions", "Dropped"), rows=[["f", "p", "x", "a", "h", "t", "u9", "u9", "why"]]
    )
    monkeypatch.setattr(
        monitor, "collect", lambda _topic, since, state: ([mention(url="u9", text="cartoon")], [])
    )
    log = run_topic(t, sheet, None, None, frozen_now - timedelta(days=7), False, None, None)
    assert seen == [[]] and (log["new"], log["dropped"]) == (0, 0)


def test_run_topic_keeps_the_judge_errors_in_the_log(
    monkeypatch, judged, mention, frozen_now, capsys
):
    t, _ = judged
    sheet = FakeSheet(tabs=("Mentions",), rows=[header()])
    monkeypatch.setattr(
        monitor, "collect", lambda _topic, since, state: ([mention(url="u1", text="fail")], [])
    )
    log = run_topic(t, sheet, None, None, frozen_now - timedelta(days=7), False, None, None)
    assert log["errors"] == ["judge: one batch failed"] and log["new"] == 1
    assert "judge: one batch failed" in capsys.readouterr().err


def test_run_topic_dry_run_shows_the_dropped_mentions(
    monkeypatch, judged, mention, frozen_now, capsys
):
    t, _ = judged
    monkeypatch.setattr(
        monitor,
        "collect",
        lambda _topic, since, state: ([mention(url="u1", text="a cartoon\nanvil")], []),
    )
    run_topic(t, None, None, None, frozen_now - timedelta(days=7), True, None, None)
    out = capsys.readouterr().out
    assert "  judge: 1 of 1 new not about the topic" in out
    assert "  dropped: u1\n    a cartoon anvil\n    the cartoon" in out


def test_run_topic_skips_the_judge_without_a_key_or_an_about(
    monkeypatch, make_topic, mention, frozen_now
):
    called = []
    monkeypatch.setattr(judge, "judge", lambda topic, mentions: called.append(1))
    monkeypatch.setattr(monitor, "collect", lambda _topic, since, state: ([mention(url="u1")], []))
    run_topic(make_topic(ABOUT="Acme"), None, None, None, frozen_now, True, None, None)  # no key
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-x")
    monkeypatch.delenv("ABOUT")
    run_topic(make_topic(), None, None, None, frozen_now, True, None, None)  # no ABOUT
    assert called == []
