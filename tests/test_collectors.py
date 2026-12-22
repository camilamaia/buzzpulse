"""The collectors' shared pieces, and what each one does with a document, without the network."""

from __future__ import annotations

import base64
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


def test_parse_xml_refuses_doctype_and_entities():
    with pytest.raises(FetchError, match="refused"):
        parse_xml(b'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">]><rss>&lol;</rss>')
    with pytest.raises(FetchError, match="invalid XML"):
        parse_xml(b"<rss><channel></rss>")


def test_googlenews_normalize_strips_the_outlet_suffix_and_reads_the_source():
    item = parse_xml(RSS_DOC).find("./channel/item")
    m = googlenews.normalize(item, "US:en", re.compile("acme", re.I))
    assert (m["text"], m["author"], m["handle"]) == ("Acme raises", "Example", "example.com")
    assert m["posted_at"] == "2026-12-22T10:00:00+00:00"
    assert m["extra"] == {"edition": "US:en", "guid": "g1", "topic_in_title": True}


def test_googlenews_editions(monkeypatch):
    assert googlenews.editions() == (("en-US", "US", "US:en"),)
    monkeypatch.setenv("GOOGLE_NEWS_EDITIONS", "pt-BR/BR/BR:pt-419, de")
    assert googlenews.editions() == (("pt-BR", "BR", "BR:pt-419"), ("de", "DE", "DE:de"))


def test_googlenews_resolve_url_decodes_old_ids_and_leaves_other_links():
    gn_id = base64.urlsafe_b64encode(b'\x08\x13"\x19https://example.com/story\xd2\x01\x00').decode().rstrip("=")
    assert googlenews.resolve_url(f"https://news.google.com/rss/articles/{gn_id}?oc=5") == "https://example.com/story"
    assert googlenews.resolve_url("https://example.com/x") == "https://example.com/x"


def test_bingnews_unwraps_the_click_link():
    assert bingnews.real_url("https://www.bing.com/news/apiclick.aspx?ref=x&url=https%3A%2F%2Fexample.com%2Fa&c=1") == "https://example.com/a"
    assert bingnews.real_url("https://example.com/b") == "https://example.com/b"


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


def test_text_helpers():
    assert one_line("a\nb|c\x00d", 5) == "a b\\|"
    assert strip_html("<p>a &amp; b</p><b>c</b>") == "a & bc"
    assert strip_html("<p>a</p><p>b</p>", sep=" ") == "a  b"
