"""Fuzz target: the Slack messages of a run, built from mentions whose every field is external text.

The input is lines. The first one sets the run: the follower threshold for a standalone
message, the format (plain, or anything else for mrkdwn) and the topic's label, separated
by spaces. Each group of eleven lines after it is one mention: source, URL, author,
handle, text and posted-at as text, then followers, likes, reposts, replies and views as
numbers (the digits of the line, else its length, None for an empty line), the shape the
collectors and the tab give delivery.send_slack(). build_messages() must hand back every
mention exactly once, standalone with the link preview for the accounts at the threshold
or above and grouped without it for the rest, and never an empty message. The one
exception allowed is the ValueError of a URL urllib refuses (an unclosed "[" in the host):
the Slack step fails for the run and the monitor records it.
"""

from __future__ import annotations

import re
import sys

import atheris

from buzzpulse.collectors import googlenews
from buzzpulse.sinks.slack_messages import build_messages, highlighted, normalize

FIELDS = 11  # lines per mention
NOT_DIGITS = re.compile(r"\D")


def no_lookup(_gn_id: str) -> None:
    """Stand in for the lookup that asks Google for the article behind a Google News link: the fuzzer has no network, so the link stays as it is, like after a failed lookup."""
    return None


def number(line: str) -> int | None:
    """Read a metric from a line: its digits, else its length; None when the line is empty."""
    if not line:
        return None
    digits = NOT_DIGITS.sub("", line)[:18]
    return int(digits) if digits else len(line)


def mention(lines: list[str]) -> dict:
    """Build a collector record from eleven lines."""
    source, url, author, handle, text, posted_at, *metrics = lines
    followers, likes, reposts, replies, views = (number(m) for m in metrics)
    return {
        "source": source,
        "url": url,
        "author": author,
        "handle": handle,
        "text": text,
        "posted_at": posted_at,
        "author_followers": followers,
        "likes": likes,
        "reposts": reposts,
        "comments": replies,
        "views": views,
    }


def test_one_input(data: bytes) -> None:
    """Build the messages of a run and check that nothing is lost, doubled or empty."""
    lines = data.decode("utf-8", "replace").split("\n")
    head = lines[0].split(" ", 2)
    highlight = number(head[0]) or 0
    fmt = "plain" if len(head) > 1 and head[1] == "plain" else "mrkdwn"
    label = head[2] if len(head) > 2 and head[2] else None
    groups = [lines[i : i + FIELDS] for i in range(1, len(lines) - FIELDS + 1, FIELDS)]
    try:
        new = [normalize(mention(group)) for group in groups]
        messages = build_messages(new, highlight, fmt, label)
    except ValueError:
        return  # a URL urllib refuses: the Slack step fails for the run, the monitor logs it
    sent = [it for _, _, items in messages for it in items]
    assert len(sent) == len(new), "a mention was lost or doubled"
    assert all(it in new for it in sent), "a mention came from nowhere"
    for text, unfurl, items in messages:
        assert text, "an empty message"
        standalone = len(items) == 1 and highlighted(items[0], highlight)
        assert unfurl == standalone, "the link preview is not where it should be"


def main() -> None:
    """Run the target under libFuzzer, with the Google News lookup off."""
    googlenews._from_batch = no_lookup
    atheris.instrument_all()
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
