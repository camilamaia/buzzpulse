"""topics.py: one topic from the unprefixed variables, several from TOPICS."""

from __future__ import annotations

import pytest

from buzzpulse.errors import ConfigError
from buzzpulse.topics import cli_topic, load_topics, prefix_of


def test_single_topic_defaults(monkeypatch):
    monkeypatch.setenv("TERMS", '"acme.io",acmeio')
    (topic,) = load_topics()
    assert (topic.name, topic.tab) == ("mentions", "Mentions")
    assert topic.terms == ('"acme.io"', "acmeio")
    assert topic.pattern.search("I love ACME.IO") and not topic.pattern.search("acme cloud")
    assert topic.headline is topic.pattern and topic.exclude is None
    assert topic.mastodon == ("acmeio",)  # both terms reduce to the same hashtag
    assert topic.x == '("acme.io" OR acmeio) -is:retweet'
    assert topic.bluesky == topic.hackernews == topic.news == topic.discourse == topic.terms
    assert topic.bluesky_domain is None and topic.x_start is None
    assert topic.slack is False


def test_single_topic_overrides(monkeypatch):
    monkeypatch.setenv("TERMS", "acme")
    monkeypatch.setenv("PATTERN", r"acme\s*io")
    monkeypatch.setenv("HEADLINE", r"\bacme\b")
    monkeypatch.setenv("HASHTAGS", "acmeio, acme_io")
    monkeypatch.setenv("NEWS_TERMS", "acme inc")
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.com/services/x")
    (topic,) = load_topics()
    assert topic.pattern.pattern == r"acme\s*io" and topic.headline.pattern == r"\bacme\b"
    assert topic.mastodon == ("acmeio", "acme_io") and topic.news == ("acme inc",)
    assert topic.slack is True and topic.slack_webhook.endswith("/x")


def test_several_topics_use_prefixes_and_shared_defaults(monkeypatch):
    monkeypatch.setenv("TOPICS", "acme,globex-eu")
    monkeypatch.setenv("TOPIC_ACME_TERMS", "acme")
    monkeypatch.setenv("TOPIC_ACME_SHEET_TAB", "All mentions")
    monkeypatch.setenv("TOPIC_ACME_EXCLUDE", r"acme\s+corp")
    monkeypatch.setenv("TOPIC_GLOBEX_EU_TERMS", "globex")
    monkeypatch.setenv("TOPIC_GLOBEX_EU_SLACK_CHANNEL_ID", "C2")
    monkeypatch.setenv("SLACK_CHANNEL_ID", "C1")
    monkeypatch.setenv("TERMS", "ignored when TOPICS is set")
    acme, globex = load_topics()
    assert prefix_of("globex-eu") == "TOPIC_GLOBEX_EU_"
    assert (acme.name, acme.tab, acme.slack_channel_id) == ("acme", "All mentions", "C1")
    assert (globex.name, globex.tab, globex.slack_channel_id) == ("globex-eu", "Globex-eu mentions", "C2")
    assert acme.exclude.search("Acme  Corp") and globex.exclude is None


@pytest.mark.parametrize(
    ("env", "message"),
    [
        ({}, "TERMS is not set"),
        ({"TOPICS": "a,a", "TOPIC_A_TERMS": "x"}, "repeats"),
        ({"TOPICS": "Bad Name", "TOPIC_BAD_NAME_TERMS": "x"}, "topic name"),
        ({"TERMS": "x", "PATTERN": "("}, "bad regex"),
    ],
)
def test_bad_configuration_is_a_config_error(monkeypatch, env, message):
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    with pytest.raises(ConfigError, match=message):
        load_topics()


def test_cli_topic_picks_by_name_or_exits(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # no .env here
    monkeypatch.setenv("TOPICS", "a,b")
    monkeypatch.setenv("TOPIC_A_TERMS", "x")
    monkeypatch.setenv("TOPIC_B_TERMS", "y")
    assert cli_topic(None).name == "a"
    assert cli_topic("b").name == "b"
    with pytest.raises(SystemExit):
        cli_topic("zzz")
