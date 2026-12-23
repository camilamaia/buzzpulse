"""collectors/googlenews.py: the editions, the feed, the record, the filter and the redirect resolver, without the network."""

from __future__ import annotations

import contextlib
import io
import re
from datetime import UTC, datetime
from unittest.mock import Mock

import pytest

from buzzpulse.collectors import googlenews
from buzzpulse.collectors.googlenews import (
    _from_b64,
    _http,
    editions,
    feed,
    fetch,
    normalize,
    resolve_url,
)
from buzzpulse.collectors.rss import parse_xml

SINCE = datetime(2026, 12, 15, tzinfo=UTC)
ANY = re.compile(".")


def rss(*items: str) -> bytes:
    return b"<rss><channel>" + "".join(items).encode() + b"</channel></rss>"


def item(
    title: str,
    guid: str = "g1",
    date: str = "Mon, 22 Dec 2026 10:00:00 GMT",
    link: str = "https://news.google.com/rss/articles/abc",
) -> str:
    return (
        f"<item><title>{title}</title><link>{link}</link><guid>{guid}</guid><pubDate>{date}</pubDate>"
        '<source url="https://www.example.com">Example</source></item>'
    )


def items(*docs: str) -> list:
    return parse_xml(rss(*docs)).findall("./channel/item")


def test_normalize_strips_the_outlet_suffix_and_reads_the_source():
    (it,) = items(item("Acme raises - Example"))
    m = normalize(it, "US:en", re.compile("acme", re.I))
    assert (m["text"], m["author"], m["handle"]) == ("Acme raises", "Example", "example.com")
    assert m["posted_at"] == "2026-12-22T10:00:00+00:00"
    assert m["extra"] == {"edition": "US:en", "guid": "g1", "topic_in_title": True}


def test_normalize_an_item_without_a_source():
    (it,) = items("<item><title>t</title><pubDate>Mon, 22 Dec 2026 10:00:00 GMT</pubDate></item>")
    m = normalize(it, "US:en", ANY)
    assert (m["author"], m["handle"], m["url"], m["extra"]["guid"]) == ("", "", "", None)


def test_editions_default_to_the_us():
    assert editions() == (("en-US", "US", "US:en"),)


def test_editions_read_the_variable_and_complete_a_bare_language(monkeypatch):
    monkeypatch.setenv("GOOGLE_NEWS_EDITIONS", "pt-BR/BR/BR:pt-419, de")
    assert editions() == (("pt-BR", "BR", "BR:pt-419"), ("de", "DE", "DE:de"))


def test_feed_asks_the_search_rss_for_the_edition(monkeypatch):
    fetch_items = Mock(return_value=[])
    monkeypatch.setattr(googlenews, "fetch_items", fetch_items)
    assert feed("acme cloud", "en-US", "US", "US:en") == []
    fetch_items.assert_called_once_with(
        "https://news.google.com/rss/search?q=acme+cloud&hl=en-US&gl=US&ceid=US%3Aen"
    )


def test_fetch_keeps_the_relevant_headlines_since_the_date_once_per_guid(monkeypatch):
    monkeypatch.setattr(
        googlenews,
        "feed",
        lambda q, hl, gl, ceid: items(
            item("Acme raises - Example", "g1"),
            item("Acme raises - Example", "g1"),
            item("Old news about Acme", "g2", date="Mon, 01 Dec 2026 10:00:00 GMT"),
            item("Unrelated", "g3"),
        ),
    )
    mentions = fetch(SINCE, ["acme"], relevant=re.compile("acme", re.I), pattern=re.compile("acme"))
    assert [m["extra"]["guid"] for m in mentions] == ["g1"]
    assert mentions[0]["extra"]["topic_in_title"] is False  # the exact pattern is case-sensitive


def test_fetch_runs_every_query_in_every_edition(monkeypatch):
    monkeypatch.setenv("GOOGLE_NEWS_EDITIONS", "en-US, de")
    feeds = Mock(return_value=[])
    monkeypatch.setattr(googlenews, "feed", feeds)
    assert fetch(SINCE, ["acme", "acme.io"], ANY, ANY) == []
    assert [call.args for call in feeds.call_args_list] == [
        ("acme", "en-US", "US", "US:en"),
        ("acme", "de", "DE", "DE:de"),
        ("acme.io", "en-US", "US", "US:en"),
        ("acme.io", "de", "DE", "DE:de"),
    ]


@pytest.fixture
def cache(monkeypatch) -> dict:
    """Empty the resolver's cache for the test."""
    resolved: dict[str, str] = {}
    monkeypatch.setattr(googlenews, "RESOLVED", resolved)
    return resolved


def test_resolve_url_decodes_an_old_style_id_and_caches_it(news_link, cache):
    redirect, direct = news_link
    assert resolve_url(redirect) == direct
    assert cache == {redirect: direct}


def test_resolve_url_leaves_other_links(cache):
    assert resolve_url("https://example.com/x") == "https://example.com/x"
    assert cache == {}


NEW_ID = "CBMiQEFV"  # too short to carry a URL: the page has to be asked
PAGE = 'x data-n-a-sg="SIG" y data-n-a-ts="123" z'
BATCH = '[["wrb.fr","Fbv4je","[\\"garturlres\\",\\"https://example.com/story\\",null]"]]'


def test_resolve_url_asks_the_page_for_a_new_style_id(monkeypatch, cache):
    http = Mock(side_effect=[PAGE, BATCH])
    monkeypatch.setattr(googlenews, "_http", http)
    url = f"https://news.google.com/rss/articles/{NEW_ID}?oc=5"
    assert resolve_url(url) == "https://example.com/story"
    assert http.call_args_list[0].args == (url,)
    (batch_url,) = http.call_args_list[1].args
    assert batch_url.endswith("/batchexecute")
    assert b"SIG" in http.call_args_list[1].kwargs["data"]
    assert http.call_count == 2
    assert resolve_url(url) == "https://example.com/story"
    assert http.call_count == 2  # from the cache


def test_resolve_url_keeps_the_redirect_when_the_page_has_no_signature(monkeypatch, cache):
    monkeypatch.setattr(googlenews, "_http", Mock(return_value="<html>no signature</html>"))
    url = f"https://news.google.com/rss/articles/{NEW_ID}?oc=5"
    assert resolve_url(url) == url


def test_resolve_url_keeps_the_redirect_for_the_run_when_the_network_fails(
    monkeypatch, cache, capsys
):
    http = Mock(side_effect=OSError("timed out"))
    monkeypatch.setattr(googlenews, "_http", http)
    url = f"https://news.google.com/rss/articles/{NEW_ID}?oc=5"
    assert resolve_url(url) == url
    assert "google news: could not resolve" in capsys.readouterr().err
    assert resolve_url(url) == url
    assert http.call_count == 1  # cached as unresolved; the next run tries again


@pytest.mark.parametrize(
    "gn_id",
    [
        pytest.param("a", id="bad-padding"),
        pytest.param("!!!", id="not-base64"),
        pytest.param("aGVsbG8", id="no-url-inside"),
    ],
)
def test_from_b64_of_an_id_without_a_url_is_none(gn_id):
    assert _from_b64(gn_id) is None


def test_http_asks_as_a_browser_and_decodes_the_answer(monkeypatch):
    urlopen = Mock(return_value=contextlib.nullcontext(io.BytesIO(b"caf\xc3\xa9 \xff")))
    monkeypatch.setattr(googlenews.urllib.request, "urlopen", urlopen)
    assert (
        _http("https://news.google.com/x", data=b"f.req=1", headers={"Content-Type": "text/plain"})
        == "caf\u00e9 \ufffd"
    )
    (req,) = urlopen.call_args.args
    assert (req.full_url, req.data) == ("https://news.google.com/x", b"f.req=1")
    assert req.get_header("User-agent").startswith("Mozilla/5.0")
    assert req.get_header("Content-type") == "text/plain"
