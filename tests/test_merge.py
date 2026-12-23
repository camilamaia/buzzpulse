"""merge.py: what a run changes in a tab, decided without touching it."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from buzzpulse.merge import caption_for, merge, norm, per_source, title_key
from buzzpulse.rows import FIRST_ROW, FOLLOWERS, metric_cells, pad, to_row


def test_merge_adds_a_mention_once_though_it_arrived_twice(mention):
    new, _ = merge([], [mention(url="u2"), mention(url="u2")])
    assert [m["url"] for m in new] == ["u2"]


def test_merge_refreshes_the_metrics_of_a_known_mention(mention):
    known = to_row(mention(url="u1", likes=1))
    new, updates = merge([known], [mention(url="u1", likes=5)])
    assert new == []
    assert updates == {FIRST_ROW: metric_cells(mention(url="u1", likes=5))}


def test_merge_ignores_a_manual_row_without_a_key(mention):
    manual = pad(
        ["", "", "manual (linkedin)", "Ann", "", 5, "", "", "", "", "", "text", "https://x", "", ""]
    )
    assert merge([manual], [mention(url="u1")]) == ([mention(url="u1")], {})


def test_merge_same_metrics_is_not_an_update(mention):
    rows = [to_row(mention(url="u1"))]
    assert merge(rows, [mention(url="u1")]) == ([], {})


def test_merge_reads_the_numbers_the_spreadsheet_returns_as_floats(mention):
    rows = [to_row(mention(url="u1"))]
    rows[0][FOLLOWERS] = 9999.0
    assert merge(rows, [mention(url="u1")]) == ([], {})


def test_merge_never_refreshes_x(mention):
    rows = [to_row(mention(source="x", url="u1", likes=1))]
    assert merge(rows, [mention(source="x", url="u1", likes=99)]) == ([], {})


def test_merge_keeps_one_row_per_news_title(mention):
    rows = [to_row(mention(source="googlenews", url="g1", text="Acme raises $10M"))]
    new, _ = merge(
        rows,
        [
            mention(source="bingnews", url="b1", text="ACME raises $10M!"),
            mention(source="bingnews", url="b2", text="Other"),
        ],
    )
    assert [m["url"] for m in new] == ["b2"]


def test_per_source_counts_the_rows_posted_since(mention):
    rows = [
        to_row(mention(source="bluesky", posted_at="2026-12-21T00:00:00Z")),
        to_row(mention(source="bluesky", posted_at="2026-12-01T00:00:00Z")),
        to_row(mention(source="hackernews", posted_at="2026-12-22T00:00:00Z")),
    ]
    assert per_source(rows, datetime(2026, 12, 20, tzinfo=UTC)) == {"bluesky": 1, "hackernews": 1}


def test_caption_for_names_the_run_and_the_counts(frozen_now):
    assert caption_for({"hackernews": 1, "bluesky": 1}, 3, 1) == (
        "Last run: 2026-12-22 12:00 UTC · 3 mentions (1 new this run) · last 7 days per source: bluesky 1 · hackernews 1"
    )


@pytest.mark.parametrize(
    ("value", "normalized"),
    [
        pytest.param(None, "", id="none-is-empty"),
        pytest.param("", "", id="empty"),
        pytest.param(3, 3.0, id="a-number-is-a-float"),
        pytest.param(True, "True", id="a-bool-is-text"),
        pytest.param("x", "x", id="text"),
    ],
)
def test_norm(value, normalized):
    assert norm(value) == normalized


def test_title_key_keeps_only_the_words_in_lower_case():
    assert title_key("  Hello, World!  ") == "hello world"
