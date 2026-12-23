"""Fuzz target: a search RSS feed, as Google News or Bing News could send it.

The input is the body of the feed. parse_xml() must return the root or raise FetchError,
nothing else, whatever the bytes. The items that parse then go through the two news
collectors' normalize(), which may refuse a malformed item (a missing or bad date, a link
urllib does not take for a URL) with a ValueError, or an OverflowError for a date too far
for the C library: the collector fails for the run and the monitor records it
(monitor.collect). Anything else, a hang or a sanitizer report is a bug.
"""

from __future__ import annotations

import re
import sys

import atheris

from buzzpulse.collectors import bingnews, googlenews
from buzzpulse.collectors.rss import parse_xml
from buzzpulse.errors import FetchError

PATTERN = re.compile(r"acme", re.I)  # the topic a feed is searched for


def test_one_input(data: bytes) -> None:
    """Parse the feed and normalize its items as both collectors would."""
    try:
        root = parse_xml(data)
    except FetchError:
        return
    for item in root.findall("./channel/item"):
        try:
            googlenews.normalize(item, "US:en", PATTERN)
            bingnews.normalize(item, "en-US", PATTERN)
        except (ValueError, OverflowError):
            continue  # a malformed item: the collector fails for the run, the monitor logs it


def main() -> None:
    """Run the target under libFuzzer."""
    atheris.instrument_all()
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
