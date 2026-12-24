"""The Log tab: one row per topic per run, the newest LOG_ROWS kept."""

from __future__ import annotations

from buzzpulse.clock import stamp, with_tz
from buzzpulse.env import tab_name
from buzzpulse.sheets import Sheets, a1
from buzzpulse.style import LOG, style_tab
from buzzpulse.topics import Topic

__all__ = ["LAST_COL", "LOG_HEADER", "LOG_ROWS", "log_run"]

LOG_HEADER = [
    "Run at ({tz})",
    "Topic",
    "Seconds",
    "Found",
    "New",
    "Dropped",
    "Refreshed",
    "Rows",
    "Slack sent",
    "Per source",
    "Errors",
]
LAST_COL = "K"
LOG_ROWS = 3000  # the Log tab keeps this many rows; the oldest go


def log_run(sheet: Sheets, topic: Topic, log: dict) -> None:
    """Append the topic's run to the Log tab, dropping the oldest rows past LOG_ROWS."""
    tab = tab_name("log")
    if sheet.ensure_tab(tab):
        style_tab(sheet, tab, LOG)
        count = 0
    else:
        count = len(sheet.read(a1(tab, "A:A")))
    if count == 0:
        sheet.write(a1(tab, f"A1:{LAST_COL}1"), [with_tz(LOG_HEADER)])
        count = 1
    if count - 1 >= LOG_ROWS:
        drop = count - LOG_ROWS
        sheet.delete_rows(tab, 1, 1 + drop)
        count -= drop
    sheet.ensure_rows(tab, count + 1)
    row = [
        stamp(),
        topic.name,
        log["seconds"],
        log["found"],
        log["new"],
        log.get("dropped", 0),
        log["refreshed"],
        log["rows"],
        log["sent"],
        log["per_source"],
        "; ".join(log["errors"])[:2000],
    ]
    sheet.write(a1(tab, f"A{count + 1}:{LAST_COL}{count + 1}"), [row])
