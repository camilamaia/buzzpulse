"""rows.py: a mention as a row, a row as a record, the score."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from buzzpulse.clock import cell_time
from buzzpulse.rows import (
    FOLLOWERS, FOUND, HANDLE, HEADER, KEY, POSTED, SCORE, SENT, SOURCE, URL, VIEWS,
    handle_formula, pad, profile_url, row_record, score, to_row,
)
from conftest import mention


def test_score_known_values():
    now = datetime.now(timezone.utc).isoformat()
    assert score(mention(posted_at=now)) == 7.0  # 9999 followers: 6; 9 likes: 1; just posted: 0
    assert score(mention(author_followers=None, likes=0, posted_at=now)) == 0.0
    week_ago = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    assert score(mention(posted_at=week_ago)) == pytest.approx(6.0, abs=0.01)  # a week takes 1 away


def test_to_row_layout():
    row = to_row(mention(extra={"found_at": "2026-12-22T11:00:00Z"}))
    assert len(row) == len(HEADER) == 15
    assert (row[FOUND], row[POSTED]) == ("2026-12-22 11:00:00", "2026-12-22 10:00:00")
    assert (row[SOURCE], row[HANDLE], row[FOLLOWERS]) == ("bluesky", "@ann.bsky.social", 9999)
    assert row[VIEWS] == "" and row[SCORE] is None  # None is left to the formula
    assert row[URL] == row[KEY] == mention()["url"] and row[SENT] == ""


def test_to_row_without_found_at_stamps_now():
    found = cell_time(to_row(mention())[FOUND])
    assert found is not None and datetime.now(timezone.utc) - found < timedelta(minutes=1)


@pytest.mark.parametrize(
    ("source", "handle", "url"),
    [
        ("x", "@ann", "https://x.com/ann"),
        ("bluesky", "@ann.bsky.social", "https://bsky.app/profile/ann.bsky.social"),
        ("hackernews", "ann", "https://news.ycombinator.com/user?id=ann"),
        ("mastodon", "@ann@fosstodon.org", "https://fosstodon.org/@ann"),
        ("discourse", "ann@meta.discourse.org", "https://meta.discourse.org/u/ann"),
        ("googlenews", "example.com", "https://example.com"),
        ("manual (linkedin)", "ann", ""),
        ("x", "", ""),
    ],
)
def test_profile_url(source, handle, url):
    assert profile_url({"source": source, "handle": handle}) == url


def test_handle_formula_links_and_escapes_quotes():
    assert handle_formula({"source": "x", "handle": '@an"n'}) == '=HYPERLINK("https://x.com/an""n","@an""n")'
    assert handle_formula({"source": "manual", "handle": "ann"}) == "ann"


def test_row_record_round_trip():
    m = mention()
    rec = row_record(to_row(m))
    assert (rec["url"], rec["author_followers"], rec["text"], rec["comments"]) == (m["url"], 9999, "hello", 0)


def test_pad_fills_to_the_header_width():
    assert len(pad([])) == 15
    assert pad(list(range(20)))[-1] == 14
    assert row_record(pad(["", "", "manual (linkedin)"]))["source"] == "manual (linkedin)"
