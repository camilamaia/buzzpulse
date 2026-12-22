"""merge.py and tab.blocks: what a run changes in a tab, decided without touching it."""

from __future__ import annotations

from datetime import UTC, datetime

from buzzpulse.merge import caption_for, merge, norm, per_source, title_key
from buzzpulse.rows import FIRST_ROW, FOLLOWERS, metric_cells, pad, to_row
from buzzpulse.tab import blocks
from conftest import mention


def test_merge_new_known_and_refreshed():
    known = to_row(mention(url="u1", likes=1))
    manual = pad(["", "", "manual (linkedin)", "Ann", "", 5, "", "", "", "", "", "text", "https://x", "", ""])  # no key
    new, updates = merge([known, manual], [mention(url="u1", likes=5), mention(url="u1", likes=5), mention(url="u2"), mention(url="u2")])
    assert [m["url"] for m in new] == ["u2"]  # once, though it arrived twice
    assert updates == {FIRST_ROW: metric_cells(mention(url="u1", likes=5))}


def test_merge_same_metrics_is_not_an_update():
    rows = [to_row(mention(url="u1"))]
    assert merge(rows, [mention(url="u1")]) == ([], {})
    rows[0][FOLLOWERS] = 9999.0  # the spreadsheet returns numbers as floats
    assert merge(rows, [mention(url="u1")]) == ([], {})


def test_merge_never_refreshes_x():
    rows = [to_row(mention(source="x", url="u1", likes=1))]
    assert merge(rows, [mention(source="x", url="u1", likes=99)]) == ([], {})


def test_merge_keeps_one_row_per_news_title():
    rows = [to_row(mention(source="googlenews", url="g1", text="Acme raises $10M"))]
    new, _ = merge(rows, [mention(source="bingnews", url="b1", text="ACME raises $10M!"), mention(source="bingnews", url="b2", text="Other")])
    assert [m["url"] for m in new] == ["b2"]


def test_per_source_and_caption():
    since = datetime(2026, 12, 20, tzinfo=UTC)
    rows = [
        to_row(mention(source="bluesky", posted_at="2026-12-21T00:00:00Z")),
        to_row(mention(source="bluesky", posted_at="2026-12-01T00:00:00Z")),
        to_row(mention(source="hackernews", posted_at="2026-12-22T00:00:00Z")),
    ]
    counts = per_source(rows, since)
    assert counts == {"bluesky": 1, "hackernews": 1}
    caption = caption_for(counts, 3, 1)
    assert caption.startswith("Last run: ")
    assert caption.endswith(" UTC · 3 mentions (1 new this run) · last 7 days per source: bluesky 1 · hackernews 1")


def test_norm_and_title_key():
    assert norm(None) == norm("") == ""
    assert norm(3) == 3.0 and norm(True) == "True" and norm("x") == "x"
    assert title_key("  Hello, World!  ") == "hello world"


def test_blocks_groups_contiguous_rows():
    assert blocks({5: ["a"], 6: ["b"], 9: ["c"]}) == [(5, [["a"], ["b"]]), (9, [["c"]])]
    assert blocks({}) == []
