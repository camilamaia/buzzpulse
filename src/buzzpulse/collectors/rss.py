"""The search RSS feeds: fetched with a size cap and parsed while refusing DOCTYPE and entity declarations."""

from __future__ import annotations

import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from xml.parsers import expat as pyexpat

from buzzpulse.collectors.http import TIMEOUT, request
from buzzpulse.errors import FetchError

__all__ = ["MAX_FEED_BYTES", "fetch_items", "parse_xml"]

MAX_FEED_BYTES = 5_000_000  # a search feed is tens of KB; anything above this is an anomaly


def parse_xml(data: bytes) -> ET.Element:
    """Parse the feed while refusing DOCTYPE and entity declarations.

    The expat shipped with the macOS Python (2.2.8) predates 2.4.1 and blows up on
    nested entities ("billion laughs"). Legitimate RSS declares none, so an expat
    pass that aborts at the DOCTYPE guarantees the real parse never sees an entity.
    """

    def forbid(*_args: object) -> None:
        raise FetchError("feed with a DOCTYPE or entity declaration, refused")

    check = pyexpat.ParserCreate()
    check.StartDoctypeDeclHandler = forbid
    check.EntityDeclHandler = forbid
    try:
        check.Parse(data, True)
        return ET.fromstring(data)
    except (pyexpat.ExpatError, ET.ParseError, ValueError, LookupError) as e:
        # expat refuses a declared encoding it cannot read with the last two (multi-byte, unknown)
        raise FetchError(f"invalid XML: {e}") from e


def fetch_items(url: str) -> list[ET.Element]:
    """Fetch the search feed at `url` and return its items."""
    try:
        with urllib.request.urlopen(request(url), timeout=TIMEOUT) as resp:
            root = parse_xml(resp.read(MAX_FEED_BYTES))
    except urllib.error.HTTPError as e:
        raise FetchError(f"HTTP {e.code} at {url}: {e.read()[:300]!r}") from e
    except urllib.error.URLError as e:
        raise FetchError(f"{url}: {e.reason}") from e
    return root.findall("./channel/item")
