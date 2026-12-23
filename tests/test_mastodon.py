"""collectors/mastodon.py: the instances, the hashtag timeline and its paging, the record and the filter, with the API replaced."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from unittest.mock import Mock

import pytest

from buzzpulse.collectors import mastodon
from buzzpulse.collectors.mastodon import (
    fetch,
    get,
    instances,
    normalize,
    status_text,
    tag_timeline,
)
from buzzpulse.errors import FetchError

SINCE = datetime(2026, 12, 15, tzinfo=UTC)


def status(
    n: int,
    created: str = "2026-12-22T10:00:00.000Z",
    content: str = "<p>acme</p>",
    tags: tuple[str, ...] = ("acme",),
    **over: object,
) -> dict:
    s = {
        "id": str(n),
        "url": f"https://fosstodon.org/@ann/{n}",
        "content": content,
        "created_at": created,
        "account": {
            "acct": "ann",
            "url": "https://fosstodon.org/@ann",
            "username": "ann",
            "display_name": "",
            "followers_count": 7,
        },
        "favourites_count": 1,
        "reblogs_count": 2,
        "replies_count": 3,
        "tags": [{"name": t} for t in tags],
        "language": "en",
    }
    s.update(over)
    return s


@pytest.fixture
def api(monkeypatch) -> Mock:
    mock = Mock()
    monkeypatch.setattr(mastodon, "get_json", mock)
    return mock


def test_instances_default_to_three_big_ones():
    assert instances() == ("mastodon.social", "fosstodon.org", "mastodon.online")


def test_instances_read_the_variable(monkeypatch):
    monkeypatch.setenv("MASTODON_INSTANCES", "fosstodon.org")
    assert instances() == ("fosstodon.org",)


def test_get_builds_the_url_on_the_instance(api):
    get("fosstodon.org", "/api/v1/timelines/tag/acme", limit=40)
    api.assert_called_once_with("https://fosstodon.org/api/v1/timelines/tag/acme?limit=40")


def test_tag_timeline_pages_backwards_until_since(api):
    api.side_effect = [[status(3), status(2)], [status(1, created="2026-12-01T00:00:00.000Z")]]
    assert [s["id"] for s in tag_timeline("fosstodon.org", "acme", SINCE)] == ["3", "2"]
    first, second = (call.args[0] for call in api.call_args_list)
    assert "max_id" not in first
    assert second.endswith("limit=40&max_id=2")


def test_tag_timeline_stops_on_an_empty_page(api):
    api.side_effect = [[status(1)], []]
    assert [s["id"] for s in tag_timeline("fosstodon.org", "acme", SINCE)] == ["1"]


def test_tag_timeline_of_an_instance_that_is_down_is_empty_with_a_note(api, capsys):
    api.side_effect = FetchError("HTTP 422")
    assert tag_timeline("mstdn.social", "acme", SINCE) == []
    assert "mstdn.social #acme: HTTP 422" in capsys.readouterr().err


def test_status_text_keeps_paragraphs_and_line_breaks():
    assert status_text("<p>a &amp; b</p><p>c<br>d</p>") == "a & b\n\nc\nd"


def test_normalize_keeps_paragraphs_and_completes_the_handle():
    m = normalize(status(1, content="<p>a &amp; b</p><p>c<br>d</p>"))
    assert (m["handle"], m["author"], m["author_followers"]) == ("@ann@fosstodon.org", "ann", 7)
    assert m["text"] == "a & b\n\nc\nd"
    assert (m["likes"], m["reposts"], m["comments"], m["extra"]["tags"]) == (1, 2, 3, ["acme"])
    assert m["extra"]["is_reply"] is False


def test_normalize_keeps_a_federated_handle_and_the_display_name():
    s = status(1, in_reply_to_id="0")
    s["account"].update(acct="bob@mastodon.social", display_name="Bob")
    m = normalize(s)
    assert (m["handle"], m["author"], m["extra"]["is_reply"]) == (
        "@bob@mastodon.social",
        "Bob",
        True,
    )


def test_fetch_keeps_a_post_naming_the_topic_or_carrying_a_tag_once_per_url(monkeypatch):
    monkeypatch.setenv("MASTODON_INSTANCES", "a.example, b.example")
    monkeypatch.setattr(
        mastodon,
        "tag_timeline",
        lambda instance, tag, since: [
            status(1, content="<p>about acme</p>", tags=()),
            status(2, content="<p>nothing</p>", tags=("acme",)),
            status(3, content="<p>nothing</p>", tags=("other",)),
        ],
    )
    mentions = fetch(SINCE, ["acme"], re.compile("acme"))
    assert [m["url"][-1] for m in mentions] == ["1", "2"]


def test_fetch_asks_every_instance_for_every_tag(monkeypatch):
    monkeypatch.setenv("MASTODON_INSTANCES", "a.example, b.example")
    timelines = Mock(return_value=[])
    monkeypatch.setattr(mastodon, "tag_timeline", timelines)
    assert fetch(SINCE, ["acme", "acmeio"], re.compile("acme")) == []
    assert [call.args[:2] for call in timelines.call_args_list] == [
        ("a.example", "acme"),
        ("a.example", "acmeio"),
        ("b.example", "acme"),
        ("b.example", "acmeio"),
    ]
