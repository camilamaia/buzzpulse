"""dropped.py: the dropped tab keeps what the judge left out, and its keys are read back."""

from __future__ import annotations

from buzzpulse.dropped import DROPPED_HEADER, dropped_row, read_dropped, write_dropped
from buzzpulse.style import DROPPED, style_requests
from tests.fakes import FakeSheet


def test_read_dropped_is_empty_without_a_spreadsheet_or_tab(topic):
    assert read_dropped(None, topic) == set()
    assert read_dropped(FakeSheet(tabs=("Mentions",)), topic) == set()


def test_read_dropped_returns_the_keys(topic):
    sheet = FakeSheet(
        tabs=("Dropped",),
        rows=[
            ["f", "p", "x", "a", "h", "t", "u1", "k1", "why"],
            ["f"],
            ["f", "p", "x", "a", "h", "t", "u2", "k2"],
        ],
    )
    assert read_dropped(sheet, topic) == {"k1", "k2"}


def test_dropped_row_has_the_mention_and_the_reason(mention, frozen_now):
    row = dropped_row(
        mention(text="a|b\nc", extra={"found_at": "2026-12-22T11:00:00+00:00"}), "the cartoon"
    )
    assert row == [
        "2026-12-22 11:00:00",
        "2026-12-22 10:00:00",
        "bluesky",
        "Ann",
        "@ann.bsky.social",
        "a\\|b c",
        "https://bsky.app/profile/ann.bsky.social/post/1",
        "https://bsky.app/profile/ann.bsky.social/post/1",
        "the cartoon",
    ]


def test_write_dropped_creates_the_tab_with_its_look_and_header(topic, mention, frozen_now):
    sheet = FakeSheet(tabs=("Mentions",))
    write_dropped(sheet, topic, [(mention(url="u1"), "no"), (mention(url="u2"), "nope")])
    assert "Dropped" in sheet.tabs()
    assert sheet.calls[0] == ("batch_update", style_requests(1, DROPPED))
    assert ("ensure_rows", "Dropped", 3) in sheet.calls
    assert [rng for rng, _ in sheet.written] == ["'Dropped'!A1:I1", "'Dropped'!A2:I3"]
    assert sheet.written[0][1] == [[c.format(tz="UTC") for c in DROPPED_HEADER]]
    assert [r[-1] for r in sheet.written[1][1]] == ["no", "nope"]


def test_write_dropped_appends_after_the_rows_there(topic, mention, frozen_now):
    sheet = FakeSheet(tabs=("Dropped",), rows=[["h"], ["r1"], ["r2"]])
    write_dropped(sheet, topic, [(mention(url="u3"), "no")])
    assert [rng for rng, _ in sheet.written] == ["'Dropped'!A4:I4"]


def test_write_dropped_writes_nothing_without_dropped_mentions(topic):
    sheet = FakeSheet(tabs=("Mentions",))
    write_dropped(sheet, topic, [])
    assert sheet.written == [] and "Dropped" not in sheet.tabs()
