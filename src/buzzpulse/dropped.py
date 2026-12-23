"""The dropped tab of a topic: what the judge left out, with the reason, so it is not read again."""

from __future__ import annotations

from buzzpulse.clock import local_time, now_iso, with_tz
from buzzpulse.sheets import Sheets, a1
from buzzpulse.style import DROPPED, style_tab
from buzzpulse.collectors.text import one_line
from buzzpulse.topics import Topic

__all__ = ["DROPPED_HEADER", "DROPPED_KEY", "dropped_row", "read_dropped", "write_dropped"]

DROPPED_HEADER = [
    "Found at ({tz})",
    "Posted at ({tz})",
    "Source",
    "Author",
    "Handle",
    "Text",
    "URL",
    "Key",
    "Reason",
]
DROPPED_KEY = 7  # column H: the key the mention is recognized by
LAST_COL = "I"


def read_dropped(sheet: Sheets | None, topic: Topic) -> set[str]:
    """Read the keys of the mentions already dropped for the topic; empty when there is no spreadsheet or tab yet."""
    if sheet is None or topic.dropped_tab not in sheet.tabs():
        return set()
    keys = set()
    for row in sheet.read(a1(topic.dropped_tab, "A2:H")):
        if len(row) > DROPPED_KEY and row[DROPPED_KEY]:
            keys.add(str(row[DROPPED_KEY]))
    return keys


def dropped_row(m: dict, why: str) -> list:
    """Write a dropped mention as a row A:I of the tab."""
    return [
        local_time((m.get("extra") or {}).get("found_at") or now_iso()),
        local_time(m["posted_at"]),
        m["source"],
        m.get("author") or "",
        m.get("handle") or "",
        one_line(m.get("text") or "", 300),
        m["url"],
        m["url"],
        why,
    ]


def write_dropped(sheet: Sheets, topic: Topic, dropped: list[tuple[dict, str]]) -> None:
    """Append the dropped mentions to the topic's dropped tab, creating it with its header on the first time."""
    if not dropped:
        return
    tab = topic.dropped_tab
    if sheet.ensure_tab(tab):
        style_tab(sheet, tab, DROPPED)
        count = 0
    else:
        count = len(sheet.read(a1(tab, "A:A")))
    if count == 0:
        sheet.write(a1(tab, f"A1:{LAST_COL}1"), [with_tz(DROPPED_HEADER)])
        count = 1
    last = count + len(dropped)
    sheet.ensure_rows(tab, last)
    sheet.write(
        a1(tab, f"A{count + 1}:{LAST_COL}{last}"), [dropped_row(m, why) for m, why in dropped]
    )
