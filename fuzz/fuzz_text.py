"""Fuzz target: one piece of external text (a post, a title, a link) through every cleaner it meets.

The input is the text, as UTF-8 with replacement characters for what is not. None of the
functions may raise, and each one keeps its promise: one_line() has no control characters
and at most `limit` characters, a plain-text excerpt is one line of at most `limit`
characters, safe_url() has nothing mrkdwn or Slack could take for a delimiter, and
title_key() is words separated by single spaces.
"""

from __future__ import annotations

import re
import sys

import atheris

from buzzpulse.collectors.googlenews import _from_b64
from buzzpulse.collectors.mastodon import status_text
from buzzpulse.collectors.text import one_line, strip_html
from buzzpulse.merge import title_key
from buzzpulse.sinks.slack_messages import EXCERPT, Formatter, safe_url

CONTROL = re.compile(r"[\x00-\x1f\x7f]")
URL_CHARS = re.compile(r"[A-Za-z0-9_.\-~:/?#\[\]@!$&'()*+,;=%]*\Z")  # what quote() lets through
WORDS = re.compile(r"(\w+( \w+)*)?\Z")
MRKDWN = Formatter("mrkdwn")
PLAIN = Formatter("plain")


def test_one_input(data: bytes) -> None:
    """Run the text through the cleaners and check what each one promises."""
    text = data.decode("utf-8", "replace")
    limit = 1 + len(data) % 300
    line = one_line(text, limit)
    assert len(line) <= limit, "one_line() past its limit"
    assert not CONTROL.search(line), "one_line() left a control character"
    strip_html(text)
    status_text(text)
    MRKDWN.excerpt(text, EXCERPT)
    excerpt = PLAIN.excerpt(text, EXCERPT)
    assert len(excerpt) <= EXCERPT, "excerpt() past its limit"
    assert "\n" not in excerpt, "excerpt() on more than one line"
    assert URL_CHARS.fullmatch(safe_url(text)), "safe_url() let a delimiter through"
    assert WORDS.fullmatch(title_key(text)), "title_key() is not words and single spaces"
    _from_b64(text)  # a Google News article id: the link inside it, or None


def main() -> None:
    """Run the target under libFuzzer."""
    atheris.instrument_all()
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
