"""The pieces the collectors share: the guarded RSS fetch and parse, and the text helpers."""

from __future__ import annotations

import argparse
import contextlib
import io
import urllib.error
from unittest.mock import Mock

import pytest

from buzzpulse.collectors import (
    bingnews,
    bluesky,
    cli,
    discourse,
    googlenews,
    hackernews,
    mastodon,
    rss,
)
from buzzpulse.collectors.rss import MAX_FEED_BYTES, fetch_items, parse_xml
from buzzpulse.collectors.text import one_line, strip_html, visible
from buzzpulse.errors import FetchError

FEED = b"<rss><channel><item><title>a</title></item><item><title>b</title></item></channel></rss>"


@pytest.mark.parametrize(
    ("doc", "message"),
    [
        pytest.param(
            b'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">]><rss>&lol;</rss>',
            "refused",
            id="doctype-and-entities",
        ),
        pytest.param(b"<rss><channel></rss>", "invalid XML", id="malformed"),
        pytest.param(
            b'<?xml version="1.0" encoding="UTF-7"?><rss/>',
            "invalid XML: multi-byte encodings",
            id="encoding-expat-cannot-read",  # found by fuzz/fuzz_rss_feed.py
        ),
        pytest.param(
            b'<?xml version="1.0" encoding="nonsense"?><rss/>',
            "invalid XML: unknown encoding",
            id="encoding-unknown",
        ),
    ],
)
def test_parse_xml_refuses_what_it_cannot_trust(doc, message):
    with pytest.raises(FetchError, match=message):
        parse_xml(doc)


@pytest.fixture
def urlopen(monkeypatch) -> Mock:
    mock = Mock()
    monkeypatch.setattr(rss.urllib.request, "urlopen", mock)
    return mock


def test_fetch_items_reads_the_feed_with_the_size_cap(urlopen):
    body = Mock(wraps=io.BytesIO(FEED))
    urlopen.return_value = contextlib.nullcontext(body)
    items = fetch_items("https://feeds.example/search?q=acme")
    assert [i.findtext("title") for i in items] == ["a", "b"]
    body.read.assert_called_once_with(MAX_FEED_BYTES)
    (req,) = urlopen.call_args.args
    assert req.full_url == "https://feeds.example/search?q=acme"
    assert req.get_header("User-agent").startswith("buzzpulse/")


def test_fetch_items_turns_an_http_error_into_a_fetch_error(urlopen):
    urlopen.side_effect = urllib.error.HTTPError(
        "https://feeds.example/x", 503, "nope", {}, io.BytesIO(b"busy")
    )  # type: ignore[arg-type]
    with pytest.raises(FetchError, match=r"HTTP 503 at https://feeds.example/x: b'busy'"):
        fetch_items("https://feeds.example/x")


def test_fetch_items_turns_a_network_failure_into_a_fetch_error(urlopen):
    urlopen.side_effect = urllib.error.URLError("no route")
    with pytest.raises(FetchError, match="https://feeds.example/x: no route"):
        fetch_items("https://feeds.example/x")


def test_one_line_joins_lines_escapes_pipes_drops_controls_and_cuts():
    assert one_line("a\nb|c\x00d", 5) == "a b\\|"


def test_visible_takes_out_the_characters_that_split_a_word():
    assert visible("acme.\u200bio dlvr.\u200bit/x \u2060\ufeff\u00ad\u180e") == "acme.io dlvr.it/x "
    assert visible(None) == ""


def test_visible_keeps_the_joiners_of_emoji_and_scripts():
    assert (
        visible("\U0001f468\u200d\U0001f469 \u0645\u06cc\u200c\u062e")
        == "\U0001f468\u200d\U0001f469 \u0645\u06cc\u200c\u062e"
    )


@pytest.mark.parametrize(
    ("html", "sep", "text"),
    [
        pytest.param("<p>a &amp; b</p><b>c</b>", "", "a & bc", id="tags-dropped-entities-decoded"),
        pytest.param("<p>a</p><p>b</p>", " ", "a  b", id="the-separator-stands-for-each-tag"),
    ],
)
def test_strip_html(html, sep, text):
    assert strip_html(html, sep=sep) == text


@pytest.mark.parametrize(
    ("module", "arguments"),
    [
        pytest.param(bluesky, lambda t: (t.bluesky, t.bluesky_domain), id="bluesky"),
        pytest.param(hackernews, lambda t: (t.hackernews, t.pattern), id="hackernews"),
        pytest.param(googlenews, lambda t: (t.news, t.headline, t.pattern), id="googlenews"),
        pytest.param(bingnews, lambda t: (t.news, t.headline, t.pattern), id="bingnews"),
        pytest.param(mastodon, lambda t: (t.mastodon, t.pattern), id="mastodon"),
        pytest.param(discourse, lambda t: (t.discourse, t.pattern, []), id="discourse"),
    ],
)
def test_each_collectors_command_fetches_with_the_topics_terms(
    monkeypatch, topic, module, arguments
):
    """main() hands cli.run a fetch bound to the topic's own terms and patterns, and the module's table."""
    runs = Mock()
    monkeypatch.setattr(cli, "run", runs)
    fetches = Mock(return_value=[])
    monkeypatch.setattr(module, "fetch", fetches)
    module.main()
    _doc, fetch, table = runs.call_args.args[:3]
    assert table is module.TABLE
    since = object()
    fetch(topic, since, argparse.Namespace(forum=None))
    assert fetches.call_args.args == (since, *arguments(topic))
