"""collectors/bingnews.py: the markets, the feed, the click link, the record and the filter, without the network."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from unittest.mock import Mock

import pytest

from buzzpulse.collectors import bingnews
from buzzpulse.collectors.bingnews import feed, fetch, markets, normalize, real_url, source_of
from buzzpulse.collectors.rss import parse_xml

SINCE = datetime(2026, 12, 15, tzinfo=UTC)
ANY = re.compile(".")


def item(
    title: str,
    link: str = "https://example.com/a",
    snippet: str = "",
    date: str = "Mon, 22 Dec 2026 10:00:00 GMT",
) -> str:
    return (
        f"<item><title>{title}</title><link>{link}</link><description>{snippet}</description><pubDate>{date}</pubDate>"
        "<News:Source>Example</News:Source></item>"
    )


def items(*docs: str) -> list:
    doc = (
        '<rss xmlns:News="https://www.bing.com/news/search?q=acme&amp;format=rss"><channel>'
        + "".join(docs)
        + "</channel></rss>"
    )
    return parse_xml(doc.encode()).findall("./channel/item")


def test_markets_default_to_the_us():
    assert markets() == ("en-US",)


def test_markets_read_the_variable(monkeypatch):
    monkeypatch.setenv("BING_NEWS_MARKETS", "en-GB, de-DE")
    assert markets() == ("en-GB", "de-DE")


def test_feed_asks_the_search_rss_for_the_market(monkeypatch):
    fetch_items = Mock(return_value=[])
    monkeypatch.setattr(bingnews, "fetch_items", fetch_items)
    assert feed("acme cloud", "en-US") == []
    fetch_items.assert_called_once_with(
        "https://www.bing.com/news/search?q=acme+cloud&format=rss&mkt=en-US"
    )


@pytest.mark.parametrize(
    ("link", "real"),
    [
        pytest.param(
            "https://www.bing.com/news/apiclick.aspx?ref=x&url=https%3A%2F%2Fexample.com%2Fa&c=1",
            "https://example.com/a",
            id="click-link",
        ),
        pytest.param("https://example.com/b", "https://example.com/b", id="direct-link"),
    ],
)
def test_real_url_unwraps_the_click_link(link, real):
    assert real_url(link) == real


def test_source_of_reads_the_namespaced_element():
    (it,) = items(item("t"))
    assert source_of(it) == "Example"


def test_source_of_an_item_without_one_is_empty():
    (it,) = items("<item><title>t</title></item>")
    assert source_of(it) == ""


def test_normalize_maps_the_item_into_the_record():
    (it,) = items(
        item(
            "Acme raises",
            "https://www.bing.com/news/apiclick.aspx?url=https%3A%2F%2Fwww.example.com%2Fa",
            "the snippet",
        )
    )
    m = normalize(it, "en-US", re.compile("Acme"))
    assert (m["url"], m["author"], m["handle"], m["text"]) == (
        "https://www.example.com/a",
        "Example",
        "example.com",
        "Acme raises",
    )
    assert m["posted_at"] == "2026-12-22T10:00:00+00:00"
    assert (m["author_followers"], m["likes"], m["views"]) == (None, 0, None)
    assert m["extra"] == {"market": "en-US", "snippet": "the snippet", "topic_in_title": True}


def test_fetch_keeps_a_relevant_headline_or_a_snippet_naming_the_topic_once_per_url(monkeypatch):
    monkeypatch.setattr(
        bingnews,
        "feed",
        lambda q, mkt: items(
            item("Acme raises", "https://example.com/1"),
            item("Acme raises", "https://example.com/1"),
            item("Funding news", "https://example.com/2", snippet="Acme raised"),
            item("Funding news", "https://example.com/3", snippet="nothing"),
            item("Acme in 2025", "https://example.com/4", date="Mon, 01 Dec 2026 10:00:00 GMT"),
        ),
    )
    mentions = fetch(SINCE, ["acme"], relevant=re.compile("acme", re.I), pattern=re.compile("Acme"))
    assert [m["url"] for m in mentions] == ["https://example.com/1", "https://example.com/2"]


def test_fetch_runs_every_query_in_every_market(monkeypatch):
    monkeypatch.setenv("BING_NEWS_MARKETS", "en-US, de-DE")
    feeds = Mock(return_value=[])
    monkeypatch.setattr(bingnews, "feed", feeds)
    assert fetch(SINCE, ["acme", "acme.io"], ANY, ANY) == []
    assert [call.args for call in feeds.call_args_list] == [
        ("acme", "en-US"),
        ("acme", "de-DE"),
        ("acme.io", "en-US"),
        ("acme.io", "de-DE"),
    ]
