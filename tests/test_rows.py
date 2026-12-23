"""rows.py: a mention as a row, a row as a record, the score."""

from __future__ import annotations

import pytest

from buzzpulse.rows import (
    FOLLOWERS,
    FOUND,
    HANDLE,
    HEADER,
    KEY,
    POSTED,
    SCORE,
    SENT,
    SOURCE,
    URL,
    VIEWS,
    handle_formula,
    pad,
    profile_url,
    row_record,
    score,
    score_formula,
    to_row,
)


def test_score_adds_the_followers_and_the_engagement(frozen_now, mention):
    assert (
        score(mention(posted_at="2026-12-22T12:00:00Z")) == 7.0
    )  # 9999 followers: 6; 9 likes: 1; just posted: 0


def test_score_of_nothing_is_zero(frozen_now, mention):
    assert score(mention(author_followers=None, likes=0, posted_at="2026-12-22T12:00:00Z")) == 0.0


def test_score_takes_one_away_per_week_of_age(frozen_now, mention):
    assert score(mention(posted_at="2026-12-15T12:00:00Z")) == 6.0


def test_to_row_layout(mention):
    row = to_row(mention(extra={"found_at": "2026-12-22T11:00:00Z"}))
    assert len(row) == len(HEADER) == 15
    assert (row[FOUND], row[POSTED]) == ("2026-12-22 11:00:00", "2026-12-22 10:00:00")
    assert (row[SOURCE], row[HANDLE], row[FOLLOWERS]) == ("bluesky", "@ann.bsky.social", 9999)
    assert row[VIEWS] == ""
    assert row[SCORE] is None  # left to the formula
    assert row[URL] == row[KEY] == mention()["url"]
    assert row[SENT] == ""


def test_to_row_without_found_at_stamps_now(frozen_now, mention):
    assert to_row(mention())[FOUND] == "2026-12-22 12:00:00"


@pytest.mark.parametrize(
    ("source", "handle", "url"),
    [
        pytest.param("x", "@ann", "https://x.com/ann", id="x"),
        pytest.param(
            "bluesky", "@ann.bsky.social", "https://bsky.app/profile/ann.bsky.social", id="bluesky"
        ),
        pytest.param(
            "hackernews", "ann", "https://news.ycombinator.com/user?id=ann", id="hackernews"
        ),
        pytest.param("mastodon", "@ann@fosstodon.org", "https://fosstodon.org/@ann", id="mastodon"),
        pytest.param(
            "discourse",
            "ann@meta.discourse.org",
            "https://meta.discourse.org/u/ann",
            id="discourse",
        ),
        pytest.param("googlenews", "example.com", "https://example.com", id="news-outlet"),
        pytest.param("manual (linkedin)", "ann", "", id="manual-has-no-link"),
        pytest.param("x", "", "", id="no-handle"),
    ],
)
def test_profile_url(source, handle, url):
    assert profile_url({"source": source, "handle": handle}) == url


def test_handle_formula_links_the_handle_and_escapes_quotes():
    assert (
        handle_formula({"source": "x", "handle": '@an"n'})
        == '=HYPERLINK("https://x.com/an""n","@an""n")'
    )


def test_handle_formula_separates_the_arguments_as_the_spreadsheet_wants():
    assert (
        handle_formula({"source": "x", "handle": "@ann"}, ";")
        == '=HYPERLINK("https://x.com/ann";"@ann")'
    )


def test_score_formula_in_en_us_uses_commas_and_a_dot():
    assert score_formula() == (
        '=ARRAYFORMULA(IF(B3:B="","",ROUND(LOG10(N(F3:F)+1)*1.5'
        "+LOG10(N(G3:G)+2*N(I3:I)+3*N(H3:H)+N(J3:J)/100+1)-(NOW()-DATEVALUE(LEFT(B3:B,10)))/7,2)))"
    )


def test_score_formula_in_pt_br_uses_semicolons_and_a_comma():
    assert score_formula(";", ",") == (
        '=ARRAYFORMULA(IF(B3:B="";"";ROUND(LOG10(N(F3:F)+1)*1,5'
        "+LOG10(N(G3:G)+2*N(I3:I)+3*N(H3:H)+N(J3:J)/100+1)-(NOW()-DATEVALUE(LEFT(B3:B;10)))/7;2)))"
    )


def test_handle_formula_is_the_plain_handle_without_a_link():
    assert handle_formula({"source": "manual", "handle": "ann"}) == "ann"


def test_row_record_round_trip(mention):
    m = mention()
    rec = row_record(to_row(m))
    assert (rec["url"], rec["author_followers"], rec["text"], rec["comments"]) == (
        m["url"],
        9999,
        "hello",
        0,
    )


def test_pad_fills_to_the_header_width():
    assert len(pad([])) == 15


def test_pad_cuts_past_the_header_width():
    assert pad(list(range(20)))[-1] == 14


def test_a_padded_manual_row_reads_as_a_record():
    assert row_record(pad(["", "", "manual (linkedin)"]))["source"] == "manual (linkedin)"
