"""Shared fixtures: no monitor variable leaks in from the developer's shell, and times show in UTC."""

from __future__ import annotations

import os

import pytest

from buzzpulse import clock

VARS = {
    "TOPICS", "TERMS", "PATTERN", "HEADLINE", "EXCLUDE", "HASHTAGS", "DOMAIN", "X_QUERY", "X_START_TIME", "X_BEARER_TOKEN",
    "SHEET_TAB", "SHEET_OVERVIEW_TAB", "SHEET_LOG_TAB", "SHEET_STATE_TAB", "SPREADSHEET_ID",
    "SLACK_CHANNEL_ID", "SLACK_WEBHOOK_URL", "SLACK_CHANNEL_NAME", "SLACK_BOT_TOKEN", "SLACK_USER_TOKEN",
    "BLUESKY_TERMS", "HACKERNEWS_TERMS", "NEWS_TERMS", "DISCOURSE_TERMS", "TIMEZONE", "TIMEZONE_LABEL",
    "DISCOURSE_FORUMS", "GOOGLE_NEWS_EDITIONS", "BING_NEWS_MARKETS", "MASTODON_INSTANCES",
}


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start every test without the monitor's variables and with the UTC zone."""
    for name in list(os.environ):
        if name in VARS or name.startswith("TOPIC_"):
            monkeypatch.delenv(name)
    clock.configure(clock.UTC_ZONE)
    yield
    clock.configure(clock.UTC_ZONE)


def mention(**over: object) -> dict:
    """A collector record with every field, overridable."""
    m = {
        "source": "bluesky", "url": "https://bsky.app/profile/ann.bsky.social/post/1", "author": "Ann", "handle": "@ann.bsky.social",
        "author_followers": 9999, "text": "hello", "posted_at": "2026-12-22T10:00:00Z",
        "likes": 9, "reposts": 0, "comments": 0, "views": None, "extra": {},
    }
    m.update(over)
    return m
