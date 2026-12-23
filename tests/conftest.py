"""Shared fixtures: a clean environment in UTC, a frozen clock, records and topics from factories, and the fakes."""

from __future__ import annotations

import base64
import os
from collections.abc import Callable, Iterator
from datetime import UTC, datetime

import pytest
from freezegun import freeze_time

from buzzpulse import clock
from buzzpulse.topics import Topic, load_topics
from tests.fakes import FakeSheet, FakeSlack

VARS = {
    "TOPICS",
    "TERMS",
    "PATTERN",
    "HEADLINE",
    "EXCLUDE",
    "HASHTAGS",
    "DOMAIN",
    "X_QUERY",
    "X_START_TIME",
    "X_BEARER_TOKEN",
    "SHEET_TAB",
    "SHEET_OVERVIEW_TAB",
    "SHEET_LOG_TAB",
    "SHEET_STATE_TAB",
    "SPREADSHEET_ID",
    "SLACK_CHANNEL_ID",
    "SLACK_WEBHOOK_URL",
    "SLACK_CHANNEL_NAME",
    "SLACK_BOT_TOKEN",
    "SLACK_USER_TOKEN",
    "BLUESKY_TERMS",
    "HACKERNEWS_TERMS",
    "NEWS_TERMS",
    "DISCOURSE_TERMS",
    "TIMEZONE",
    "TIMEZONE_LABEL",
    "DISCOURSE_FORUMS",
    "GOOGLE_NEWS_EDITIONS",
    "BING_NEWS_MARKETS",
    "MASTODON_INSTANCES",
    "SOURCES_OFF",
    "ABOUT",
    "SHEET_DROPPED_TAB",
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_FEDERATION_RULE_ID",
    "JUDGE_MODEL",
}
NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)  # what the clock says in the tests that freeze it


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Start every test without the monitor's variables and with the UTC zone, and leave the zone as found."""
    for name in list(os.environ):
        if name in VARS or name.startswith("TOPIC_"):
            monkeypatch.delenv(name)
    clock.configure(clock.UTC_ZONE)
    yield
    clock.configure(clock.UTC_ZONE)


@pytest.fixture
def environ(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """Give the test its own copy of the environment, for code that writes to it (load_dotenv)."""
    copy = dict(os.environ)
    monkeypatch.setattr(os, "environ", copy)
    return copy


@pytest.fixture
def frozen_now() -> Iterator[datetime]:
    """Freeze the clock at NOW, noon UTC on 2026-12-22, so the times the code writes are exact."""
    with freeze_time(NOW):
        yield NOW


@pytest.fixture
def mention() -> Callable[..., dict]:
    """Make collector records with every field filled, any of them overridable."""

    def make(**over: object) -> dict:
        m = {
            "source": "bluesky",
            "url": "https://bsky.app/profile/ann.bsky.social/post/1",
            "author": "Ann",
            "handle": "@ann.bsky.social",
            "author_followers": 9999,
            "text": "hello",
            "posted_at": "2026-12-22T10:00:00Z",
            "likes": 9,
            "reposts": 0,
            "comments": 0,
            "views": None,
            "extra": {},
        }
        m.update(over)
        return m

    return make


@pytest.fixture
def make_topic(monkeypatch: pytest.MonkeyPatch) -> Callable[..., Topic]:
    """Make the single topic configured by TERMS=acme plus the given variables."""

    def make(**env: str) -> Topic:
        monkeypatch.setenv("TERMS", "acme")
        for key, value in env.items():
            monkeypatch.setenv(key, value)
        (t,) = load_topics()
        return t

    return make


@pytest.fixture
def topic(make_topic: Callable[..., Topic]) -> Topic:
    """Configure the topic of TERMS=acme with the defaults: named mentions, the tab Mentions, no exclude pattern, no Slack."""
    return make_topic()


@pytest.fixture
def sheet() -> FakeSheet:
    """Open a spreadsheet with no tabs yet."""
    return FakeSheet()


@pytest.fixture
def slack() -> FakeSlack:
    """Set up a Slack sender that keeps the messages."""
    return FakeSlack()


@pytest.fixture
def news_link() -> tuple[str, str]:
    """Build a Google News redirect link of the old kind, decodable without the network, and the article it points to."""
    direct = "https://example.com/story"
    gn_id = (
        base64.urlsafe_b64encode(b'\x08\x13"\x19' + direct.encode() + b"\xd2\x01\x00")
        .decode()
        .rstrip("=")
    )
    return f"https://news.google.com/rss/articles/{gn_id}?oc=5", direct
