"""The collectors' shared pieces, and what each one does with a document, without the network."""

from __future__ import annotations

import re

import pytest

from buzzpulse.collectors import bingnews, googlenews, mastodon
from buzzpulse.collectors.rss import parse_xml
from buzzpulse.collectors.text import one_line, strip_html
from buzzpulse.errors import FetchError

RSS_DOC = b"""<?xml version="1.0"?><rss><channel><item>
<title>Acme raises - Example</title><link>https://news.google.com/rss/articles/abc</link><guid>g1</guid>
<pubDate>Mon, 22 Dec 2026 10:00:00 GMT</pubDate><source url="https://www.example.com">Example</source>
</item></channel></rss>"""


@pytest.mark.parametrize(
    ("doc", "message"),
    [
        pytest.param(b'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">]><rss>&lol;</rss>', "refused", id="doctype-and-entities"),
        pytest.param(b"<rss><channel></rss>", "invalid XML", id="malformed"),
    ],
)
def test_parse_xml_refuses_what_it_cannot_trust(doc, message):
    with pytest.raises(FetchError, match=message):
        parse_xml(doc)


def test_googlenews_normalize_strips_the_outlet_suffix_and_reads_the_source():
    item = parse_xml(RSS_DOC).find("./channel/item")
    m = googlenews.normalize(item, "US:en", re.compile("acme", re.I))
    assert (m["text"], m["author"], m["handle"]) == ("Acme raises", "Example", "example.com")
    assert m["posted_at"] == "2026-12-22T10:00:00+00:00"
    assert m["extra"] == {"edition": "US:en", "guid": "g1", "topic_in_title": True}


def test_googlenews_editions_default_to_the_us():
    assert googlenews.editions() == (("en-US", "US", "US:en"),)


def test_googlenews_editions_read_the_variable_and_complete_a_bare_language(monkeypatch):
    monkeypatch.setenv("GOOGLE_NEWS_EDITIONS", "pt-BR/BR/BR:pt-419, de")
    assert googlenews.editions() == (("pt-BR", "BR", "BR:pt-419"), ("de", "DE", "DE:de"))


def test_googlenews_resolve_url_decodes_an_old_style_id(news_link):
    redirect, direct = news_link
    assert googlenews.resolve_url(redirect) == direct


def test_googlenews_resolve_url_leaves_other_links():
    assert googlenews.resolve_url("https://example.com/x") == "https://example.com/x"


@pytest.mark.parametrize(
    ("link", "real"),
    [
        pytest.param("https://www.bing.com/news/apiclick.aspx?ref=x&url=https%3A%2F%2Fexample.com%2Fa&c=1", "https://example.com/a", id="click-link"),
        pytest.param("https://example.com/b", "https://example.com/b", id="direct-link"),
    ],
)
def test_bingnews_real_url_unwraps_the_click_link(link, real):
    assert bingnews.real_url(link) == real


def test_mastodon_normalize_keeps_paragraphs_and_completes_the_handle():
    status = {
        "account": {"acct": "ann", "url": "https://fosstodon.org/@ann", "username": "ann", "display_name": "", "followers_count": 7},
        "url": "https://fosstodon.org/@ann/1", "content": "<p>a &amp; b</p><p>c<br>d</p>", "created_at": "2026-12-22T10:00:00.000Z",
        "favourites_count": 1, "reblogs_count": 2, "replies_count": 3, "tags": [{"name": "acme"}], "language": "en",
    }
    m = mastodon.normalize(status)
    assert (m["handle"], m["author"], m["author_followers"]) == ("@ann@fosstodon.org", "ann", 7)
    assert m["text"] == "a & b\n\nc\nd"
    assert (m["likes"], m["reposts"], m["comments"], m["extra"]["tags"]) == (1, 2, 3, ["acme"])


def test_one_line_joins_lines_escapes_pipes_drops_controls_and_cuts():
    assert one_line("a\nb|c\x00d", 5) == "a b\\|"


@pytest.mark.parametrize(
    ("html", "sep", "text"),
    [
        pytest.param("<p>a &amp; b</p><b>c</b>", "", "a & bc", id="tags-dropped-entities-decoded"),
        pytest.param("<p>a</p><p>b</p>", " ", "a  b", id="the-separator-stands-for-each-tag"),
    ],
)
def test_strip_html(html, sep, text):
    assert strip_html(html, sep=sep) == text
