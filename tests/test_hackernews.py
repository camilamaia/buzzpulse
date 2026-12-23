"""collectors/hackernews.py: the Algolia search, its paging, the karma and the record, with the API replaced."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from unittest.mock import Mock

import pytest

from buzzpulse.collectors import hackernews
from buzzpulse.collectors.hackernews import fetch, get, normalize, search
from buzzpulse.errors import FetchError

SINCE = datetime(2026, 12, 15, tzinfo=UTC)


def hit(n: int, **over: object) -> dict:
    h = {
        "objectID": str(n),
        "author": "ann",
        "created_at": "2026-12-22T10:00:00Z",
        "_tags": ["comment"],
        "comment_text": f"<p>acme {n}</p>",
        "points": 3,
        "num_comments": 2,
        "story_id": 99,
        "story_title": "Show HN",
    }
    h.update(over)
    return h


@pytest.fixture
def api(monkeypatch) -> Mock:
    mock = Mock()
    monkeypatch.setattr(hackernews, "get_json", mock)
    return mock


def test_get_builds_the_url_with_and_without_parameters(api):
    get("users/ann")
    get("search_by_date", query="acme", page=0)
    assert [call.args[0] for call in api.call_args_list] == [
        "https://hn.algolia.com/api/v1/users/ann",
        "https://hn.algolia.com/api/v1/search_by_date?query=acme&page=0",
    ]


def test_search_pages_until_the_last_page(api):
    api.side_effect = [{"hits": [hit(1)], "nbPages": 2}, {"hits": [hit(2)], "nbPages": 2}]
    assert [h["objectID"] for h in search("acme", SINCE)] == ["1", "2"]
    first, second = (call.args[0] for call in api.call_args_list)
    assert f"numericFilters=created_at_i%3E{int(SINCE.timestamp())}" in first
    assert "tags=%28story%2Ccomment%29" in first
    assert first.endswith("page=0")
    assert second.endswith("page=1")


def test_search_of_nothing_is_one_page(api):
    api.return_value = {"hits": []}
    assert search("acme", SINCE) == []
    api.assert_called_once()


def test_normalize_a_comment_takes_its_text_and_the_story_title():
    m = normalize(hit(1), {"ann": 50})
    assert m["url"] == "https://news.ycombinator.com/item?id=1"
    assert (m["author"], m["handle"], m["author_followers"], m["text"]) == (
        "ann",
        "ann",
        50,
        "acme 1",
    )
    assert (m["likes"], m["reposts"], m["comments"]) == (3, 0, 2)
    assert m["extra"] == {
        "kind": "comment",
        "story_id": 99,
        "story_title": "Show HN",
        "link_url": None,
    }


def test_normalize_a_story_joins_the_title_and_its_text():
    m = normalize(
        hit(
            1,
            _tags=["story"],
            title="Acme raises",
            story_text="<p>details</p>",
            comment_text=None,
            url="https://acme.io",
        ),
        {},
    )
    assert m["text"] == "Acme raises\n\ndetails"
    assert m["author_followers"] == 0
    assert (m["extra"]["kind"], m["extra"]["story_title"], m["extra"]["link_url"]) == (
        "story",
        "Show HN",
        "https://acme.io",
    )


def test_fetch_keeps_what_matches_the_pattern_and_brings_the_karma(api):
    def answer(url):
        if "search_by_date" in url:
            return {
                "hits": [
                    hit(1),
                    hit(2, author="bob", comment_text="nothing here"),
                    hit(3, author="bob", title="ACME", comment_text=None),
                ],
                "nbPages": 1,
            }
        if url.endswith("users/ann"):
            return {"karma": 50}
        raise FetchError("HTTP 404")

    api.side_effect = answer
    mentions = fetch(SINCE, ["acme"], re.compile(r"\bacme\b", re.I))
    assert [m["url"][-1] for m in mentions] == ["1", "3"]
    assert [m["author_followers"] for m in mentions] == [
        50,
        0,
    ]  # bob's profile is unavailable: kept without karma


def test_fetch_counts_a_hit_once_across_the_queries(api):
    api.return_value = {"hits": [hit(1)], "nbPages": 1}
    api.side_effect = lambda url: (
        {"hits": [hit(1)], "nbPages": 1} if "search" in url else {"karma": 1}
    )
    assert len(fetch(SINCE, ["acme", "acme.io"], re.compile("acme"))) == 1
