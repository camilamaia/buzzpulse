"""collectors/bluesky.py: the search, its paging, the follower batches and the record, with the API replaced."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import Mock

import pytest

from buzzpulse.collectors import bluesky
from buzzpulse.collectors.bluesky import embed_text, fetch, followers_by_did, get, normalize, search
from buzzpulse.errors import FetchError

SINCE = datetime(2026, 12, 15, tzinfo=UTC)


def post(
    n: int, did: str = "did:plc:ann", handle: str = "ann.bsky.social", **record: object
) -> dict:
    return {
        "uri": f"at://{did}/app.bsky.feed.post/{n}",
        "indexedAt": "2026-12-22T10:00:00.000Z",
        "author": {"did": did, "handle": handle, "displayName": "Ann"},
        "record": {"text": f"post {n}", "createdAt": "2026-12-22T09:00:00.000Z", **record},
        "likeCount": 1,
        "repostCount": 2,
        "quoteCount": 3,
        "replyCount": 4,
    }


@pytest.fixture
def api(monkeypatch) -> Mock:
    """get_json replaced: the test sets return_value or side_effect, and reads the URLs called."""
    mock = Mock()
    monkeypatch.setattr(bluesky, "get_json", mock)
    return mock


def test_get_calls_the_method_with_its_parameters_and_retries(api):
    api.return_value = {"ok": True}
    assert get("app.bsky.actor.getProfiles", actors=["a", "b"]) == {"ok": True}
    api.assert_called_once_with(
        "https://api.bsky.app/xrpc/app.bsky.actor.getProfiles?actors=a&actors=b", attempts=3
    )


def test_search_pages_with_the_cursor_until_the_last_page(api):
    api.side_effect = [{"posts": [post(1)], "cursor": "c1"}, {"posts": [post(2)]}]
    assert [p["uri"] for p in search(SINCE, q="acme")] == [post(1)["uri"], post(2)["uri"]]
    first, second = (call.args[0] for call in api.call_args_list)
    assert "since=2026-12-15T00%3A00%3A00Z" in first
    assert "cursor" not in first
    assert "cursor=c1" in second


def test_search_stops_on_an_empty_page(api):
    api.side_effect = [{"posts": [], "cursor": "c1"}]
    assert search(SINCE, q="acme") == []


def test_search_raises_when_the_first_page_fails(api):
    api.side_effect = FetchError("HTTP 500")
    with pytest.raises(FetchError, match="HTTP 500"):
        search(SINCE, q="acme")


def test_search_keeps_the_newest_posts_when_the_next_page_is_refused(api, capsys):
    api.side_effect = [
        {"posts": [post(1)], "cursor": "c1"},
        FetchError("HTTP 403 forbidden by administrative rules"),
    ]
    assert [p["uri"] for p in search(SINCE, q="acme")] == [post(1)["uri"]]
    assert "bluesky acme: kept the newest 1, next page refused: HTTP 403" in capsys.readouterr().err


def test_followers_by_did_asks_in_batches_of_25(api):
    dids = [f"did:plc:{i}" for i in range(30)]
    api.side_effect = [
        {"profiles": [{"did": d, "followersCount": 7} for d in dids[:25]]},
        {"profiles": [{"did": d} for d in dids[25:]]},
    ]
    followers = followers_by_did(dids)
    assert followers == {d: 7 for d in dids[:25]} | {d: 0 for d in dids[25:]}
    assert api.call_args_list[0].args[0].count("actors=") == 25
    assert api.call_args_list[1].args[0].count("actors=") == 5


def test_embed_text_gathers_links_cards_and_alt_texts():
    record = {
        "embed": {
            "external": {"uri": "https://acme.io", "title": "Acme", "description": "cloud"},
            "images": [{"alt": "logo"}],
        },
        "facets": [{"features": [{"uri": "https://acme.io/x", "$type": "link"}]}],
    }
    assert embed_text(record) == "https://acme.io Acme cloud logo https://acme.io/x"


def test_embed_text_of_a_bare_post_is_empty():
    assert embed_text({"text": "hi"}) == ""


def test_normalize_maps_the_post_into_the_record():
    m = normalize(post(1, reply={"parent": {}}, langs=["en"]), {"did:plc:ann": 9})
    assert m["url"] == "https://bsky.app/profile/ann.bsky.social/post/1"
    assert (m["author"], m["handle"], m["author_followers"]) == ("Ann", "@ann.bsky.social", 9)
    assert (m["text"], m["posted_at"]) == ("post 1", "2026-12-22T09:00:00.000Z")
    assert (m["likes"], m["reposts"], m["comments"], m["views"]) == (1, 5, 4, None)
    assert m["extra"] == {
        "did": "did:plc:ann",
        "uri": post(1)["uri"],
        "is_reply": True,
        "langs": ["en"],
        "embed_text": "",
    }


def test_normalize_takes_the_invisible_characters_out_of_the_text_and_the_embed():
    p = post(1)
    p["record"]["text"] = "acme.\u200bio down"
    p["record"]["embed"] = {"external": {"uri": "https://acme.\u200bio", "title": "card"}}
    m = normalize(p, {})
    assert m["text"] == "acme.io down"
    assert m["extra"]["embed_text"] == "https://acme.io card"


def test_normalize_falls_back_to_the_handle_and_the_index_time():
    p = post(1)
    p["author"].pop("displayName")
    p["record"].pop("createdAt")
    m = normalize(p, {})
    assert (m["author"], m["posted_at"], m["author_followers"]) == (
        "ann.bsky.social",
        "2026-12-22T10:00:00.000Z",
        0,
    )


def test_fetch_searches_every_query_and_the_domain_once_each_post(api):
    def answer(url, attempts):
        if "searchPosts" in url and "domain=" in url:
            return {"posts": [post(2), post(3, did="did:plc:bob")]}
        if "searchPosts" in url:
            return {"posts": [post(1), post(2)]}
        return {
            "profiles": [
                {"did": "did:plc:ann", "followersCount": 9},
                {"did": "did:plc:bob", "followersCount": 1},
            ]
        }

    api.side_effect = answer
    mentions = fetch(SINCE, ["acme", "acme.io"], domain="acme.io")
    assert [m["url"].rsplit("/", 1)[1] for m in mentions] == ["1", "2", "3"]
    assert [m["author_followers"] for m in mentions] == [9, 9, 1]
    urls = [call.args[0] for call in api.call_args_list]
    assert sum("searchPosts" in u for u in urls) == 3
    assert sum("getProfiles" in u for u in urls) == 1
