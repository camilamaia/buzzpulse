"""monitor.py and delivery.py: a run's steps with fake collectors, a fake sheet and a fake Slack."""

from __future__ import annotations

from datetime import UTC, datetime

from buzzpulse import monitor
from buzzpulse.delivery import SKIPPED, send_slack
from buzzpulse.errors import FetchError
from buzzpulse.monitor import collect, collectors_for, excluded, x_record
from buzzpulse.rows import FIRST_ROW, SENT, pad, to_row
from buzzpulse.state import State
from buzzpulse.topics import load_topics
from conftest import mention


class FakeSheet:
    """Records what the monitor writes; `rows` is what the State tab reads back (None: the tab did not exist)."""

    def __init__(self, rows: list[list] | None = None) -> None:
        self.rows = rows
        self.written: list = []

    def ensure_tab(self, title: str) -> bool:
        return self.rows is None

    def ensure_rows(self, title: str, needed: int) -> None:
        pass

    def read(self, rng: str) -> list[list]:
        return self.rows or []

    def write(self, rng: str, values: list[list], formulas: bool = False) -> None:
        self.written.append((rng, values))

    def write_many(self, data: list, formulas: bool = False) -> None:
        self.written.append(data)


class FakeSlack:
    format = "mrkdwn"

    def __init__(self) -> None:
        self.posts: list[tuple[str, bool]] = []

    def post(self, text: str, unfurl: bool) -> None:
        self.posts.append((text, unfurl))


def topic(monkeypatch, **env: str):
    monkeypatch.setenv("TERMS", "acme")
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    (t,) = load_topics()
    return t


def test_x_record_maps_the_fields():
    rec = x_record({"url": "https://x.com/ann/status/1", "handle": "ann", "author": None, "followers": 5, "text": "t",
                    "posted_at": "2026-12-22T00:00:00.000Z", "likes": None, "reposts": 1, "quotes": 2, "replies": 3, "views": 4, "found_at": "f"})
    assert (rec["author"], rec["handle"], rec["likes"], rec["reposts"], rec["comments"], rec["views"]) == ("ann", "@ann", 0, 3, 3, 4)
    assert rec["extra"] == {"found_at": "f"}


def test_excluded_checks_the_text_and_the_embed(monkeypatch):
    t = topic(monkeypatch, EXCLUDE=r"acme\s+corp")
    assert excluded(t, {"text": "Acme Corp news"})
    assert excluded(t, {"text": "look", "extra": {"embed_text": "acme corp card"}})
    assert not excluded(t, {"text": "acme io"})
    monkeypatch.delenv("EXCLUDE")
    assert not excluded(topic(monkeypatch), {"text": "Acme Corp"})


def test_collectors_for_adds_discourse_only_with_forums(monkeypatch):
    t = topic(monkeypatch)
    assert set(collectors_for(t)) == {"bluesky", "hackernews", "googlenews", "bingnews", "mastodon"}
    monkeypatch.setenv("DISCOURSE_FORUMS", "meta.discourse.org")
    assert "discourse" in collectors_for(t)


def test_collect_keeps_going_when_a_collector_fails(monkeypatch, capsys):
    t = topic(monkeypatch)

    def down(since: datetime) -> list[dict]:
        raise FetchError("down")

    def up(since: datetime) -> list[dict]:
        return [{"text": "acme", "extra": {}}]

    monkeypatch.setattr(monitor, "collectors_for", lambda _topic: {"a": down, "b": up})
    mentions, errors = collect(t, datetime.now(UTC), None)
    assert mentions == [{"text": "acme", "extra": {}}] and errors == ["a: down"]
    assert "a           error: down" in capsys.readouterr().err


def test_send_slack_sends_the_pending_rows_and_records_them(monkeypatch):
    t = topic(monkeypatch)
    rows = [to_row(mention(url="u1")), to_row(mention(url="u2"))]
    rows[1][SENT] = "2026-12-01 00:00:00"  # already sent
    rows.append(pad(["", "", "manual (linkedin)", "", "", "", "", "", "", "", "", "t", "https://x", "", ""]))  # no key
    sheet, slack = FakeSheet(), FakeSlack()
    assert send_slack(sheet, t, slack, rows, dry_run=False, since=None, label=None) == 1
    assert len(slack.posts) == 1 and "u1" in slack.posts[0][0]
    (data,) = sheet.written
    assert [rng for rng, _ in data] == [f"'Mentions'!O{FIRST_ROW}"]


def test_send_slack_marks_old_rows_skipped(monkeypatch):
    t = topic(monkeypatch)
    rows = [to_row(mention(url="u1", posted_at="2026-12-01T00:00:00Z"))]
    sheet, slack = FakeSheet(), FakeSlack()
    assert send_slack(sheet, t, slack, rows, False, datetime(2026, 12, 22, tzinfo=UTC), None) == 0
    assert slack.posts == [] and sheet.written == [[("'Mentions'!O3", [[SKIPPED]])]]


def test_send_slack_dry_run_prints_and_writes_nothing(monkeypatch, capsys):
    t = topic(monkeypatch)
    assert send_slack(None, t, None, [to_row(mention(url="u1"))], True, None, None) == 1
    assert "slack message:" in capsys.readouterr().out


def test_send_slack_opens_every_message_with_the_label(monkeypatch):
    t = topic(monkeypatch)
    sheet, slack = FakeSheet(), FakeSlack()
    assert send_slack(sheet, t, slack, [to_row(mention(url="u1"))], False, None, "acme") == 1
    assert slack.posts[0][0].startswith("*acme* · ")


def test_state_reads_values_and_writes_only_on_change():
    sheet = FakeSheet([["x_since_id/a", 123.0, "t"], ["", "", ""]])
    state = State(sheet)
    assert state.get("x_since_id/a") == "123" and state.get("missing") is None
    state.set("x_since_id/a", "123")
    state.flush()
    assert sheet.written == []
    state.set("x_since_id/a", "124")
    state.flush()
    ((rng, values),) = sheet.written
    assert rng == "'State'!A1:C2"
    assert values[0] == ["Key", "Value", "Updated at (UTC)"] and values[1][:2] == ["x_since_id/a", "124"]
