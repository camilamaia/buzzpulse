"""sinks/slack_messages.py: the messages, in both formats."""

from __future__ import annotations

import pytest

from buzzpulse.sinks.slack_messages import Formatter, build_messages, format_for, normalize, num, source_of


def item(**over: object) -> dict:
    base = {
        "source": "Bluesky", "url": "https://bsky.app/p/1", "author": "Ann", "handle": "@ann", "followers": 5000,
        "text": "hello <world> & co", "posted_at": "", "likes": 1, "reposts": 0, "replies": 2, "views": None, "verified": None, "extra": {},
    }
    base.update(over)
    return base


def test_build_messages_splits_singles_and_digest():
    items = [item(followers=5000), item(url="u2", followers=10), item(url="u3", followers=20)]
    messages = build_messages(items, highlight=1000)
    assert len(messages) == 2
    text, unfurl, its = messages[0]
    assert unfurl is True and its == [items[0]]
    assert text == ("*Bluesky* · <https://bsky.app/p/1|@ann> (Ann) · *5k followers* · 1 like · 2 replies\n"
                    "> hello &lt;world&gt; &amp; co")
    text, unfurl, its = messages[1]
    assert unfurl is False and len(its) == 2
    assert text.startswith("*2 new mentions* (")
    assert "• *Bluesky* <u3|@ann> (Ann) · 20 followers · 1 like · 2 replies\n   hello &lt;world&gt; &amp; co" in text
    assert text.index("<u3|") < text.index("<u2|")  # most followers first


def test_label_opens_every_message_and_one_mention_is_singular():
    items = [item(followers=5000), item(url="u2", followers=10)]
    (single, _, _), (digest, _, _) = build_messages(items, 1000, label="acme")
    assert single.startswith("*acme* · *Bluesky* · <https://bsky.app/p/1|@ann> (Ann)")
    assert digest.startswith("*acme: 1 new mention* (")


def test_plain_format_has_no_markup_and_bare_urls():
    ((text, _, _),) = build_messages([item(followers=5000)], 1000, "plain")
    assert text == "Bluesky · @ann (Ann) · 5k followers · 1 like · 2 replies\nhello <world> & co\nhttps://bsky.app/p/1"


def test_formatter_rejects_an_unknown_format():
    with pytest.raises(ValueError, match="unknown message format"):
        Formatter("html")


def test_digest_is_chunked_by_size():
    items = [item(url=f"u{i}", followers=i) for i in range(40)]
    messages = build_messages(items, 1000)
    assert [len(its) for _, _, its in messages] == [15, 15, 10]
    assert messages[0][0].startswith("*15 new mentions, part 1/3*")


def test_format_for_webhooks():
    assert format_for("https://hooks.slack.com/triggers/abc") == "plain"
    assert format_for("https://hooks.slack.com/services/abc") == "mrkdwn"
    assert format_for(None) == "mrkdwn"


@pytest.mark.parametrize(
    ("record", "label"),
    [
        ({"source": "hackernews"}, "Hacker News"),
        ({"source": "googlenews"}, "Outlet"),
        ({"source": "manual", "extra": {"platform": "linkedin"}}, "LinkedIn"),
        ({"source": "discourse", "url": "https://meta.discourse.org/t/x"}, "meta.discourse.org"),
        ({"source": "", "url": "https://www.lowendtalk.com/d/1"}, "LowEndTalk"),
        ({"source": "Telegram"}, "Telegram"),
        ({"source": "", "url": ""}, "?"),
    ],
)
def test_source_of(record, label):
    assert source_of(record) == label


def test_normalize_adds_the_at_and_drops_the_outlet_handle():
    rec = normalize({"source": "discourse", "url": "https://f.example/t/1", "handle": "ann@f.example", "author": "Ann",
                     "author_followers": None, "text": "", "posted_at": "", "likes": 1, "reposts": 0, "comments": 3, "views": 10})
    assert (rec["source"], rec["handle"], rec["replies"], rec["followers"]) == ("f.example", "@ann", 3, None)
    rec = normalize({"source": "googlenews", "url": "https://example.com/a", "handle": "example.com", "author": "Example"})
    assert (rec["source"], rec["handle"], rec["url"]) == ("Outlet", "", "https://example.com/a")


def test_num():
    assert (num(None), num(""), num(999), num(1000), num(1234), num(1_500_000)) == ("", "", "999", "1k", "1.2k", "1.5M")
