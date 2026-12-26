"""collectors/x.py: the token, the authenticated GET with its waits, the scan and the count, with urlopen replaced."""

from __future__ import annotations

import io
import json
import urllib.error
from unittest.mock import Mock

import pytest

from buzzpulse.collectors import x
from buzzpulse.collectors.x import (
    article,
    cmd_count,
    expand,
    get,
    main,
    referenced,
    scan,
    token,
    utc_iso,
)
from buzzpulse.errors import FetchError


def response(data: dict):
    return io.BytesIO(json.dumps(data).encode())


def http_error(code: int, body: bytes = b"", headers: dict | None = None) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        "https://api.x.com/2/x", code, "nope", headers or {}, io.BytesIO(body)
    )  # type: ignore[arg-type]


@pytest.fixture
def bearer(monkeypatch) -> str:
    monkeypatch.setenv("X_BEARER_TOKEN", "AAAA")
    return "AAAA"


@pytest.fixture
def urlopen(monkeypatch, bearer) -> Mock:
    mock = Mock()
    monkeypatch.setattr(x.urllib.request, "urlopen", mock)
    return mock


@pytest.fixture
def sleeps(monkeypatch) -> list[float]:
    slept: list[float] = []
    monkeypatch.setattr(x.time, "sleep", slept.append)
    return slept


def test_token_is_required():
    with pytest.raises(FetchError, match="set X_BEARER_TOKEN"):
        token()


def test_utc_iso_formats_as_the_api_wants(frozen_now):
    assert utc_iso(frozen_now) == "2026-12-22T12:00:00Z"


def test_get_sends_the_bearer_token(urlopen):
    urlopen.return_value = response({"data": []})
    assert get("/tweets/counts/recent", {"query": "acme"}) == {"data": []}
    (req,) = urlopen.call_args.args
    assert req.full_url == "https://api.x.com/2/tweets/counts/recent?query=acme"
    assert req.get_header("Authorization") == "Bearer AAAA"


def test_get_waits_out_the_rate_limit_until_its_reset(urlopen, sleeps, frozen_now, capsys):
    reset = str(int(frozen_now.timestamp()) + 30)
    urlopen.side_effect = [
        http_error(429, headers={"x-rate-limit-reset": reset}),
        response({"ok": 1}),
    ]
    assert get("/tweets/search/recent", {}) == {"ok": 1}
    assert sleeps == [30]
    assert "rate limit, waiting 30s" in capsys.readouterr().err


def test_get_waits_at_least_five_seconds_on_a_rate_limit_without_a_reset(
    urlopen, sleeps, frozen_now
):
    urlopen.side_effect = [http_error(429), response({"ok": 1})]
    get("/tweets/search/recent", {})
    assert sleeps == [60]  # no header: the reset defaults to a minute from now


def test_get_retries_a_server_error_twice_then_gives_up(urlopen, sleeps):
    urlopen.side_effect = http_error(503)
    with pytest.raises(FetchError, match="gave up on /tweets/search/recent after 3 attempts"):
        get("/tweets/search/recent", {})
    assert sleeps == [10, 20, 30]


def test_get_does_not_retry_a_client_error(urlopen, sleeps):
    urlopen.side_effect = http_error(401, b'{"title":"Unauthorized"}')
    with pytest.raises(
        FetchError, match='HTTP 401 at /tweets/search/recent: {"title":"Unauthorized"}'
    ):
        get("/tweets/search/recent", {})
    assert sleeps == []


def tweet(n: int, author: str = "u1") -> dict:
    return {
        "id": str(n),
        "author_id": author,
        "created_at": "2026-12-22T11:00:00.000Z",
        "text": f"t{n}",
        "lang": "en",
        "conversation_id": str(n),
        "public_metrics": {
            "like_count": 1,
            "retweet_count": 2,
            "quote_count": 3,
            "reply_count": 4,
            "impression_count": 5,
        },
    }


USERS = [
    {
        "id": "u1",
        "username": "ann",
        "name": "Ann",
        "verified": True,
        "public_metrics": {"followers_count": 9},
    }
]


@pytest.fixture
def api(monkeypatch) -> Mock:
    """Replace get with a mock: the test sets side_effect with the pages, and reads the parameters sent."""
    mock = Mock()
    monkeypatch.setattr(x, "get", mock)
    return mock


def test_scan_continues_from_the_since_id_and_pages_with_the_next_token(api, frozen_now):
    api.side_effect = [
        {
            "data": [tweet(12)],
            "includes": {"users": USERS},
            "meta": {"newest_id": "12", "next_token": "n1"},
        },
        {"data": [tweet(11, author="ghost"), tweet(12)], "meta": {"newest_id": "12"}},
    ]
    posts, newest = scan("acme -is:retweet", since_id="10")
    assert newest == "12"
    assert [p["id"] for p in posts] == ["12", "11"]  # a post seen on two pages counts once
    assert posts[0] == {
        "id": "12",
        "url": "https://x.com/ann/status/12",
        "posted_at": "2026-12-22T11:00:00.000Z",
        "found_at": "2026-12-22T12:00:00+00:00",
        "author": "Ann",
        "handle": "ann",
        "verified": True,
        "followers": 9,
        "text": "t12",
        "lang": "en",
        "likes": 1,
        "reposts": 2,
        "quotes": 3,
        "replies": 4,
        "views": 5,
        "is_reply": False,
        "reply_to": None,
        "quote_of": None,
        "article": None,
    }
    assert (posts[1]["url"], posts[1]["author"], posts[1]["followers"]) == (
        "https://x.com/i/status/11",
        None,
        None,
    )
    first, second = (call.args[1] for call in api.call_args_list)
    assert (first["query"], first["since_id"], first["sort_order"]) == (
        "acme -is:retweet",
        "10",
        "recency",
    )
    assert "start_time" not in first
    assert first["expansions"] == "author_id,referenced_tweets.id,referenced_tweets.id.author_id"
    assert "referenced_tweets" in first["tweet.fields"].split(",")
    assert second["next_token"] == "n1"  # noqa: S105 a pagination cursor, not a secret


LINKS = {
    "urls": [
        {"url": "https://t.co/a", "expanded_url": "https://acme.io/pricing"},
        {
            "url": "https://t.co/b",
            "expanded_url": "https://x.com/ann/status/12/photo/1",
            "display_url": "pic.x.com/b",
            "media_key": "3_1",
        },
        {"url": "https://t.co/c"},
    ]
}


def test_expand_puts_the_links_back_and_names_the_media():
    assert (
        expand("see https://t.co/a https://t.co/b https://t.co/c", LINKS)
        == "see https://acme.io/pricing pic.x.com/b https://t.co/c"
    )
    assert expand("plain", None) == "plain"
    assert expand("plain", {"urls": None}) == "plain"


def test_expand_takes_out_the_invisible_characters():
    assert (
        expand("Deal Through acme.\u200bio dlvr.\u200bit/x", None)
        == "Deal Through acme.io dlvr.it/x"
    )


def test_referenced_gives_the_post_answered_with_its_author_and_links():
    t = {"referenced_tweets": [{"type": "replied_to", "id": "7"}, {"type": "quoted", "id": "8"}]}
    tweets = {"7": {"author_id": "u2", "text": "which host? https://t.co/a", "entities": LINKS}}
    users = {"u2": {"username": "bob"}}
    assert referenced(t, "replied_to", tweets, users) == {
        "handle": "bob",
        "text": "which host? https://acme.io/pricing",
    }
    assert referenced(t, "quoted", tweets, users) is None  # not in includes: deleted or protected
    assert referenced({}, "replied_to", tweets, users) is None
    assert referenced(t, "replied_to", tweets, {}) == {
        "handle": None,
        "text": "which host? https://acme.io/pricing",
    }


def test_article_gives_the_title_and_the_text_or_the_preview():
    assert article({"article": {"title": " Hi ", "plain_text": " body ", "preview_text": "p"}}) == {
        "title": "Hi",
        "text": "body",
    }
    assert article({"article": {"preview_text": "p"}}) == {"title": "", "text": "p"}
    assert article({"article": {}}) is None
    assert article({}) is None


def test_scan_asks_for_the_article_and_keeps_it(api, frozen_now):
    t = tweet(12)
    t["text"] = "https://t.co/a"
    t["article"] = {"title": "Alice", "preview_text": "Down, down, down."}
    api.return_value = {"data": [t], "includes": {"users": USERS}, "meta": {"newest_id": "12"}}
    (post,), _ = scan("acme", since_id="10")
    assert "article" in api.call_args.args[1]["tweet.fields"].split(",")
    assert post["article"] == {"title": "Alice", "text": "Down, down, down."}


def test_scan_expands_the_links_and_keeps_the_post_a_reply_answers(api, frozen_now):
    t = tweet(12)
    t["text"] = "@bob acme https://t.co/b"
    t["entities"] = LINKS
    t["conversation_id"] = "7"
    t["referenced_tweets"] = [{"type": "replied_to", "id": "7"}]
    api.return_value = {
        "data": [t],
        "includes": {
            "users": [*USERS, {"id": "u2", "username": "bob", "name": "Bob"}],
            "tweets": [{"id": "7", "author_id": "u2", "text": "which host do you use?"}],
        },
        "meta": {"newest_id": "12"},
    }
    (post,), _ = scan("acme", since_id="10")
    assert post["text"] == "@bob acme pic.x.com/b"
    assert post["is_reply"] is True
    assert post["reply_to"] == {"handle": "bob", "text": "which host do you use?"}
    assert post["quote_of"] is None
    assert post["article"] is None


def test_scan_without_a_cursor_starts_at_the_start_time(api):
    api.return_value = {"data": [], "meta": {}}
    assert scan("acme", None, "2026-12-20T00:00:00Z") == ([], None)
    params = api.call_args.args[1]
    assert params["start_time"] == "2026-12-20T00:00:00Z"
    assert "since_id" not in params


def test_scan_without_a_cursor_or_a_start_time_starts_ten_minutes_ago(api, frozen_now):
    api.return_value = {"data": [], "meta": {}}
    scan("acme", None)
    assert api.call_args.args[1]["start_time"] == "2026-12-22T11:50:00Z"


def test_cmd_count_prints_the_posts_per_day_and_the_cost(api, topic, frozen_now, capsys):
    api.return_value = {
        "data": [
            {"start": "2026-12-21T00:00:00.000Z", "tweet_count": 40},
            {"start": "2026-12-22T00:00:00.000Z", "tweet_count": 60},
        ]
    }
    cmd_count(type("Args", (), {"topic": topic})())
    assert (
        capsys.readouterr().out
        == "2026-12-21      40\n2026-12-22      60\ntotal          100   (~US$ 0.50 in posts, plus profiles)\n"
    )
    path, params = api.call_args.args
    assert path == "/tweets/counts/recent"
    assert params == {
        "query": topic.x,
        "granularity": "day",
        "start_time": utc_iso(frozen_now - x.RECENT),
    }


def test_cmd_count_starts_at_the_topic_start_time(api, make_topic, frozen_now, capsys):
    api.return_value = {"data": []}
    cmd_count(type("Args", (), {"topic": make_topic(X_START_TIME="2026-12-20T00:00:00Z")})())
    assert api.call_args.args[1]["start_time"] == "2026-12-20T00:00:00Z"


@pytest.fixture
def command(monkeypatch, tmp_path):
    """Run the x command from an empty directory (no .env) with TERMS=acme; the arguments go in."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TERMS", "acme")

    def argv(*args: str) -> None:
        monkeypatch.setattr(x.sys, "argv", ["x", *args])

    return argv


def test_main_counts_for_the_topic(command, monkeypatch):
    command("count")
    counted = []
    monkeypatch.setattr(x, "cmd_count", lambda args: counted.append(args.topic.name))
    main()
    assert counted == ["mentions"]


def test_main_exits_with_the_fetch_error(command, monkeypatch):
    command("count")
    monkeypatch.setattr(x, "cmd_count", Mock(side_effect=FetchError("set X_BEARER_TOKEN")))
    with pytest.raises(SystemExit, match="set X_BEARER_TOKEN"):
        main()


def test_main_exits_130_on_ctrl_c(command, monkeypatch):
    command("count")
    monkeypatch.setattr(x, "cmd_count", Mock(side_effect=KeyboardInterrupt))
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code == 130
