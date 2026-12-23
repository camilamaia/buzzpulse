"""collectors/discourse.py: the forums, the search with the topics attached, the record and the filter, with the API replaced."""

from __future__ import annotations

import argparse
import re
from datetime import UTC, datetime
from unittest.mock import Mock

import pytest

from buzzpulse.collectors import discourse
from buzzpulse.collectors.discourse import _fetch_for, fetch, forums, get, normalize, search
from buzzpulse.errors import FetchError

SINCE = datetime(2026, 12, 15, tzinfo=UTC)
FORUM = "meta.discourse.org"


def post(n: int, topic_id: int = 10, **over: object) -> dict:
    p = {
        "id": n,
        "topic_id": topic_id,
        "post_number": n,
        "username": "ann",
        "name": "Ann",
        "blurb": f"<b>acme</b> post {n}",
        "created_at": "2026-12-22T10:00:00.000Z",
        "like_count": 2,
    }
    p.update(over)
    return p


def topic(topic_id: int = 10, **over: object) -> dict:
    t = {
        "id": topic_id,
        "slug": "acme-thread",
        "title": "Acme thread",
        "views": 100,
        "posts_count": 4,
        "like_count": 9,
    }
    t.update(over)
    return t


@pytest.fixture
def api(monkeypatch) -> Mock:
    mock = Mock()
    monkeypatch.setattr(discourse, "get_json", mock)
    return mock


def test_forums_are_empty_unless_configured(monkeypatch):
    assert forums() == ()
    monkeypatch.setenv("DISCOURSE_FORUMS", "meta.discourse.org, forum.example")
    assert forums() == ("meta.discourse.org", "forum.example")


def test_get_asks_for_json_on_the_forum(api):
    get(FORUM, "/search.json", q="acme")
    api.assert_called_once_with(
        "https://meta.discourse.org/search.json?q=acme", headers={"Accept": "application/json"}
    )


def test_search_attaches_the_topic_of_each_post(api):
    api.return_value = {"posts": [post(1)], "topics": [topic()]}
    assert search(FORUM, "acme", SINCE) == [{"forum": FORUM, "post": post(1), "topic": topic()}]
    assert (
        api.call_args.args[0]
        == "https://meta.discourse.org/search.json?q=acme+after%3A2026-12-14+order%3Alatest"
    )


def test_search_fetches_a_topic_the_search_left_without_views(api):
    api.side_effect = [
        {"posts": [post(1), post(2)], "topics": [{"id": 10, "slug": "s"}]},
        {"views": 5, "posts_count": 2, "like_count": 1, "slug": "s", "title": "T"},
    ]
    found = search(FORUM, "acme", SINCE)
    assert [r["topic"] for r in found] == [
        {"id": 10, "slug": "s", "views": 5, "posts_count": 2, "like_count": 1, "title": "T"}
    ] * 2
    assert api.call_count == 2  # the second post reuses the fetched topic
    assert api.call_args_list[1].args[0] == "https://meta.discourse.org/t/10.json"


def test_search_keeps_a_post_whose_topic_cannot_be_fetched(api, capsys):
    api.side_effect = [{"posts": [post(1)], "topics": []}, FetchError("HTTP 404")]
    assert search(FORUM, "acme", SINCE) == [{"forum": FORUM, "post": post(1), "topic": {}}]
    assert "meta.discourse.org topic 10: HTTP 404" in capsys.readouterr().err


def test_search_of_a_forum_that_is_down_is_empty_with_a_note(api, capsys):
    api.side_effect = FetchError("HTTP 503")
    assert search(FORUM, "acme", SINCE) == []
    assert "meta.discourse.org: HTTP 503" in capsys.readouterr().err


def test_normalize_maps_the_post_and_its_topic_into_the_record():
    m = normalize({"forum": FORUM, "post": post(3), "topic": topic()})
    assert m["url"] == "https://meta.discourse.org/t/acme-thread/10/3"
    assert (m["author"], m["handle"], m["text"]) == ("Ann", "ann@meta.discourse.org", "acme post 3")
    assert (m["likes"], m["comments"], m["views"]) == (2, 3, 100)
    assert m["extra"] == {
        "forum": FORUM,
        "topic_title": "Acme thread",
        "topic_id": 10,
        "post_number": 3,
        "is_topic_start": False,
    }


def test_normalize_without_a_topic_has_no_views_and_no_replies():
    m = normalize({"forum": FORUM, "post": post(1, name=None), "topic": {}})
    assert (m["url"], m["author"], m["comments"], m["views"], m["extra"]["is_topic_start"]) == (
        "https://meta.discourse.org/t/topic/10/1",
        "ann",
        0,
        None,
        True,
    )


def test_fetch_keeps_a_post_whose_text_or_topic_title_names_the_topic_since_the_date(monkeypatch):
    monkeypatch.setenv("DISCOURSE_FORUMS", FORUM)
    monkeypatch.setattr(
        discourse,
        "search",
        lambda forum, q, since: [
            {"forum": forum, "post": post(1), "topic": topic()},
            {"forum": forum, "post": post(1), "topic": topic()},
            {"forum": forum, "post": post(2, blurb="nothing"), "topic": topic(title="Acme thread")},
            {"forum": forum, "post": post(3, blurb="nothing"), "topic": topic(title="Other")},
            {"forum": forum, "post": post(4, created_at="2026-12-01T00:00:00Z"), "topic": topic()},
        ],
    )
    mentions = fetch(SINCE, ["acme"], re.compile("acme", re.I))
    assert [m["extra"]["post_number"] for m in mentions] == [1, 2]


def test_fetch_takes_the_hosts_given_over_the_configured_forums(monkeypatch):
    monkeypatch.setenv("DISCOURSE_FORUMS", "configured.example")
    searches = Mock(return_value=[])
    monkeypatch.setattr(discourse, "search", searches)
    assert fetch(SINCE, ["acme"], re.compile("acme"), hosts=["given.example"]) == []
    assert [call.args[0] for call in searches.call_args_list] == ["given.example"]


def test_the_command_adds_the_forum_arguments_to_the_configured_forums(monkeypatch, topic):
    monkeypatch.setenv("DISCOURSE_FORUMS", "configured.example")
    fetches = Mock(return_value=[])
    monkeypatch.setattr(discourse, "fetch", fetches)
    _fetch_for(topic, SINCE, argparse.Namespace(forum=["extra.example"]))
    fetches.assert_called_once_with(
        SINCE, topic.discourse, topic.pattern, ["configured.example", "extra.example"]
    )
