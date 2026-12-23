"""sinks/slack_messages.py: the messages, in both formats."""

from __future__ import annotations

import pytest

from buzzpulse.sinks.slack_messages import (
    Formatter,
    build_messages,
    format_for,
    normalize,
    num,
    source_of,
)


@pytest.fixture
def item():
    """Make the records the messages are built from, any field overridable."""

    def make(**over: object) -> dict:
        base = {
            "source": "Bluesky",
            "url": "https://bsky.app/p/1",
            "author": "Ann",
            "handle": "@ann",
            "followers": 5000,
            "text": "hello <world> & co",
            "posted_at": "",
            "likes": 1,
            "reposts": 0,
            "replies": 2,
            "views": None,
            "verified": None,
            "extra": {},
        }
        base.update(over)
        return base

    return make


def test_build_messages_gives_a_big_account_its_own_message(item):
    (text, unfurl, its), *_ = build_messages(
        [item(followers=5000), item(url="u2", followers=10)], highlight=1000
    )
    assert unfurl is True
    assert its == [item(followers=5000)]
    assert text == (
        "*Bluesky* · <https://bsky.app/p/1|@ann> (Ann) · *5k followers* · 1 like · 2 replies\n"
        "> hello &lt;world&gt; &amp; co"
    )


def test_build_messages_groups_the_rest_in_a_digest_most_followers_first(item):
    items = [item(followers=5000), item(url="u2", followers=10), item(url="u3", followers=20)]
    _, (text, unfurl, its) = build_messages(items, highlight=1000)
    assert unfurl is False
    assert len(its) == 2
    assert text.startswith("*2 new mentions* (")
    assert (
        "• *Bluesky* <u3|@ann> (Ann) · 20 followers · 1 like · 2 replies\n   hello &lt;world&gt; &amp; co"
        in text
    )
    assert text.index("<u3|") < text.index("<u2|")


def test_label_opens_every_message_and_one_mention_is_singular(item):
    items = [item(followers=5000), item(url="u2", followers=10)]
    (single, _, _), (digest, _, _) = build_messages(items, 1000, label="acme")
    assert single.startswith("*acme* · *Bluesky* · <https://bsky.app/p/1|@ann> (Ann)")
    assert digest.startswith("*acme: 1 new mention* (")


def test_plain_format_has_no_markup_and_bare_urls(item):
    ((text, _, _),) = build_messages([item(followers=5000)], 1000, "plain")
    assert (
        text
        == "📣🦋 Bluesky · @ann (Ann)\n5k followers · 1 like · 2 replies\n\nhello <world> & co\nhttps://bsky.app/p/1"
    )


def test_plain_digest_has_a_bullet_and_the_emoji_of_the_source_per_mention(item):
    items = [
        item(url="u2", followers=10),
        item(
            url="u3", source="Outlet", author="CRN", handle="", followers=None, likes=0, replies=0
        ),
    ]
    ((text, _, _),) = build_messages(items, 1000, "plain")
    assert (
        text.startswith("1 new mention") is False
        and text.startswith("2 new mentions · ")
        and " UTC\n\n• " in text
    )
    assert (
        "• 🦋 @ann (Ann) · 10 followers · 1 like · 2 replies\n   hello <world> & co\n   u2" in text
    )
    assert "• 📰 CRN\n   hello <world> & co\n   u3" in text


def test_plain_format_marks_a_source_without_an_emoji_and_opens_with_the_label(item):
    ((text, _, _),) = build_messages(
        [item(source="LowEndTalk", followers=5000)], 1000, "plain", label="acme"
    )
    assert text.startswith("acme · 📣📌 LowEndTalk · @ann (Ann)\n")


def test_formatter_rejects_an_unknown_format():
    with pytest.raises(ValueError, match="unknown message format"):
        Formatter("html")


def test_digest_is_chunked_by_size(item):
    items = [item(url=f"u{i}", followers=i) for i in range(40)]
    messages = build_messages(items, 1000)
    assert [len(its) for _, _, its in messages] == [15, 15, 10]
    assert messages[0][0].startswith("*15 new mentions, part 1/3*")


@pytest.mark.parametrize(
    ("webhook", "fmt"),
    [
        pytest.param(
            "https://hooks.slack.com/triggers/abc",
            "plain",
            id="a-workflow-trigger-takes-plain-text",
        ),
        pytest.param(
            "https://hooks.slack.com/services/abc", "mrkdwn", id="an-incoming-webhook-takes-mrkdwn"
        ),
        pytest.param(None, "mrkdwn", id="no-webhook-means-the-api-and-mrkdwn"),
    ],
)
def test_format_for(webhook, fmt):
    assert format_for(webhook) == fmt


@pytest.mark.parametrize(
    ("record", "label"),
    [
        pytest.param({"source": "hackernews"}, "Hacker News", id="a-known-source-by-its-name"),
        pytest.param({"source": "googlenews"}, "Outlet", id="news-is-the-outlet"),
        pytest.param(
            {"source": "manual", "extra": {"platform": "linkedin"}},
            "LinkedIn",
            id="manual-by-its-platform",
        ),
        pytest.param(
            {"source": "discourse", "url": "https://meta.discourse.org/t/x"},
            "meta.discourse.org",
            id="discourse-by-its-forum",
        ),
        pytest.param(
            {"source": "", "url": "https://www.lowendtalk.com/d/1"},
            "LowEndTalk",
            id="no-source-by-its-domain",
        ),
        pytest.param({"source": "Telegram"}, "Telegram", id="an-unknown-source-as-is"),
        pytest.param(
            {"source": "telegram"}, "Telegram", id="an-unknown-source-in-lower-case-gets-a-capital"
        ),
        pytest.param({"source": "", "url": ""}, "?", id="nothing"),
    ],
)
def test_source_of(record, label):
    assert source_of(record) == label


def test_normalize_adds_the_at_and_keeps_the_user_of_a_discourse_handle():
    rec = normalize(
        {
            "source": "discourse",
            "url": "https://f.example/t/1",
            "handle": "ann@f.example",
            "author": "Ann",
            "author_followers": None,
            "text": "",
            "posted_at": "",
            "likes": 1,
            "reposts": 0,
            "comments": 3,
            "views": 10,
        }
    )
    assert (rec["source"], rec["handle"], rec["replies"], rec["followers"]) == (
        "f.example",
        "@ann",
        3,
        None,
    )


def test_normalize_drops_the_handle_of_an_outlet():
    rec = normalize(
        {
            "source": "googlenews",
            "url": "https://example.com/a",
            "handle": "example.com",
            "author": "Example",
        }
    )
    assert (rec["source"], rec["handle"], rec["url"]) == ("Outlet", "", "https://example.com/a")


@pytest.mark.parametrize(
    ("value", "shown"),
    [
        pytest.param(None, "", id="none"),
        pytest.param("", "", id="empty"),
        pytest.param(999, "999", id="under-a-thousand"),
        pytest.param(1000, "1k", id="a-round-thousand"),
        pytest.param(1234, "1.2k", id="thousands-with-a-decimal"),
        pytest.param(1_500_000, "1.5M", id="millions"),
    ],
)
def test_num(value, shown):
    assert num(value) == shown
