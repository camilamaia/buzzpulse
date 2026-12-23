"""The fuzz targets of fuzz/ (ClusterFuzzLite runs them under libFuzzer): each one takes its seed corpus and a few hostile inputs."""

from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

from buzzpulse.collectors import googlenews
from buzzpulse.collectors.rss import parse_xml

# atheris, the fuzzing engine, exists only in the ClusterFuzzLite container; a target
# needs it to run under libFuzzer, not to take one input.
sys.modules.setdefault("atheris", types.ModuleType("atheris"))

from fuzz import fuzz_rss_feed, fuzz_slack_messages, fuzz_text  # noqa: E402

FUZZ = Path(__file__).parent.parent / "fuzz"
TARGETS = {
    "fuzz_rss_feed": fuzz_rss_feed,
    "fuzz_slack_messages": fuzz_slack_messages,
    "fuzz_text": fuzz_text,
}
HOSTILE = {
    "empty": b"",
    "nul": b"\x00",
    "every-byte": bytes(range(256)),
    "not-utf8": b"\xff\xfe" * 500,
    "open-tags": b"<" * 10_000,
    "newlines": b"\n" * 100,
    "unicode": "é|<>&\u2028\u0085 “quotes” 😀 http://[::1".encode(),
    "ipv6-open": b"1 plain\nx\nhttp://[\n\n\n\n\n\n\n\n\n\n",
    "doctype": b'<?xml version="1.0"?><!DOCTYPE rss [<!ENTITY a "b">]><rss/>',
    "utf-7": b'<?xml version="1.0" encoding="UTF-7"?><rss/>',
    "far-date": b"<rss><channel><item><pubDate>Sun, 2"
    + b"6" * 60
    + b" Dec 2026</pubDate></item></channel></rss>",
    "deep": b"<rss><channel>" + b"<item>" * 2000 + b"</item>" * 2000 + b"</channel></rss>",
    "dates": b"<rss><channel><item><pubDate>garbage</pubDate></item><item><pubDate>Mon, 1 Jan 9999 00:00:00</pubDate><link>http://a]b</link></item></channel></rss>",
}


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.setattr(googlenews, "_from_batch", fuzz_slack_messages.no_lookup)


def seeds():
    for name, target in TARGETS.items():
        for path in sorted((FUZZ / "corpus" / name).iterdir()):
            yield pytest.param(target, path.read_bytes(), id=f"{name}/{path.name}")
        for label, data in HOSTILE.items():
            yield pytest.param(target, data, id=f"{name}/{label}")


@pytest.mark.parametrize(("target", "data"), list(seeds()))
def test_target_takes_the_input(target, data):
    target.test_one_input(data)


def test_every_target_has_a_seed_corpus():
    assert sorted(p.stem for p in FUZZ.glob("fuzz_*.py")) == sorted(TARGETS)
    for name in TARGETS:
        assert list((FUZZ / "corpus" / name).iterdir()), f"{name} has no seed"


def test_rss_seeds_are_feeds_with_items():
    for path in (FUZZ / "corpus" / "fuzz_rss_feed").iterdir():
        assert parse_xml(path.read_bytes()).findall("./channel/item"), path.name


def test_slack_seeds_are_whole_mentions():
    for path in (FUZZ / "corpus" / "fuzz_slack_messages").iterdir():
        lines = path.read_text().removesuffix("\n").split("\n")
        assert (len(lines) - 1) % fuzz_slack_messages.FIELDS == 0, path.name
