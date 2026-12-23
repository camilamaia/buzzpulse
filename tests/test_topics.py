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
    assert topic.pattern.search("I love ACME.IO")
    assert not topic.pattern.search("acme cloud")
    assert topic.headline is topic.pattern
    assert topic.exclude is None
    assert topic.mastodon == ("acmeio",)  # both terms reduce to the same hashtag
    assert topic.x == '("acme.io" OR acmeio) -is:retweet'
    assert topic.bluesky == topic.hackernews == topic.news == topic.discourse == topic.terms
    assert topic.bluesky_domain is None
    assert topic.x_start is None
    assert topic.slack is False


def test_single_topic_overrides(make_topic):
    topic = make_topic(
        PATTERN=r"acme\s*io",
        HEADLINE=r"\bacme\b",
        HASHTAGS="acmeio, acme_io",
        NEWS_TERMS="acme inc",
        SLACK_WEBHOOK_URL="https://hooks.slack.com/services/x",
    )
    assert topic.pattern.pattern == r"acme\s*io"
    assert topic.headline.pattern == r"\bacme\b"
    assert topic.mastodon == ("acmeio", "acme_io")
    assert topic.news == ("acme inc",)
    assert topic.slack is True
    assert topic.slack_webhook.endswith("/x")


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
    assert (globex.name, globex.tab, globex.slack_channel_id) == (
        "globex-eu",
        "Globex-eu mentions",
        "C2",
    )
    assert acme.exclude.search("Acme  Corp")
    assert globex.exclude is None


@pytest.mark.parametrize(
    ("env", "message"),
    [
        pytest.param({}, "TERMS is not set", id="no-terms"),
        pytest.param({"TOPICS": "a,a", "TOPIC_A_TERMS": "x"}, "repeats", id="a-topic-twice"),
        pytest.param(
            {"TOPICS": "Bad Name", "TOPIC_BAD_NAME_TERMS": "x"},
            "topic name",
            id="a-name-with-a-space",
        ),
        pytest.param({"TERMS": "x", "PATTERN": "("}, "bad regex", id="a-bad-pattern"),
    ],
)
def test_bad_configuration_is_a_config_error(monkeypatch, env, message):
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    with pytest.raises(ConfigError, match=message):
        load_topics()


@pytest.fixture
def two_topics(monkeypatch, tmp_path):
    """TOPICS=a,b, read from an empty directory (no .env)."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOPICS", "a,b")
    monkeypatch.setenv("TOPIC_A_TERMS", "x")
    monkeypatch.setenv("TOPIC_B_TERMS", "y")


def test_cli_topic_defaults_to_the_first(two_topics):
    assert cli_topic(None).name == "a"


def test_cli_topic_picks_by_name(two_topics):
    assert cli_topic("b").name == "b"


def test_cli_topic_exits_on_an_unknown_name(two_topics):
    with pytest.raises(SystemExit):
        cli_topic("zzz")


def test_cli_topic_exits_on_a_bad_configuration(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit, match="configuration: TERMS is not set"):
        cli_topic(None)


def test_about_and_dropped_tab(make_topic):
    t = make_topic()
    assert (t.about, t.dropped_tab) == (None, "Dropped")
    t = make_topic(ABOUT="Acme, the cloud provider", SHEET_DROPPED_TAB="Left out")
    assert (t.about, t.dropped_tab) == ("Acme, the cloud provider", "Left out")


def test_several_topics_name_their_dropped_tabs(monkeypatch):
    monkeypatch.setenv("TOPICS", "acme,globex")
    monkeypatch.setenv("TOPIC_ACME_TERMS", "acme")
    monkeypatch.setenv("TOPIC_GLOBEX_TERMS", "globex")
    monkeypatch.setenv("TOPIC_GLOBEX_ABOUT", "Globex, the conglomerate")
    acme, globex = load_topics()
    assert (acme.dropped_tab, acme.about) == ("Acme dropped", None)
    assert (globex.dropped_tab, globex.about) == ("Globex dropped", "Globex, the conglomerate")
