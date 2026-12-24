"""runlog.py: one row per topic per run in the Log tab, the newest LOG_ROWS kept."""

from __future__ import annotations

from buzzpulse.clock import with_tz
from buzzpulse.runlog import LOG_HEADER, LOG_ROWS, log_run
from buzzpulse.style import LOG as LOG_STYLE, style_requests
from tests.fakes import FakeSheet

LOG = {
    "seconds": 1.5,
    "found": 3,
    "new": 1,
    "dropped": 2,
    "refreshed": 0,
    "rows": 10,
    "sent": 1,
    "per_source": "bluesky 3",
    "errors": ["a: down", "b: slow"],
}
ROW = ["2026-12-22 12:00:00", "mentions", 1.5, 3, 1, 2, 0, 10, 1, "bluesky 3", "a: down; b: slow"]
HEADER = with_tz(LOG_HEADER)


def test_log_run_starts_the_tab_with_the_header(topic, sheet, frozen_now):
    log_run(sheet, topic, LOG)
    assert "Log" in sheet.tabs()
    assert sheet.calls == [
        ("batch_update", style_requests(sheet.tabs()["Log"]["id"], LOG_STYLE)),
        ("ensure_rows", "Log", 2),
    ]
    assert sheet.written == [("'Log'!A1:K1", [HEADER]), ("'Log'!A2:K2", [ROW])]


def test_log_run_appends_after_the_last_row(topic, frozen_now):
    sheet = FakeSheet(tabs=("Log",), rows=[HEADER, ["r1"], ["r2"], ["r3"], ["r4"]])
    log_run(sheet, topic, LOG)
    assert sheet.calls == [("ensure_rows", "Log", 6)]
    assert sheet.written == [("'Log'!A6:K6", [ROW])]


def test_log_run_counts_a_run_without_the_judge_as_zero_dropped(topic, frozen_now):
    sheet = FakeSheet(tabs=("Log",), rows=[HEADER])
    log_run(sheet, topic, {k: v for k, v in LOG.items() if k != "dropped"})
    assert sheet.written == [("'Log'!A2:K2", [ROW[:5] + [0] + ROW[6:]])]


def test_log_run_drops_the_oldest_rows_past_the_limit(topic, frozen_now):
    sheet = FakeSheet(tabs=("Log",), rows=[HEADER] + [["r"]] * (LOG_ROWS + 2))
    log_run(sheet, topic, LOG)
    assert sheet.calls == [("delete_rows", "Log", 1, 4), ("ensure_rows", "Log", LOG_ROWS + 1)]
    assert sheet.written == [(f"'Log'!A{LOG_ROWS + 1}:K{LOG_ROWS + 1}", [ROW])]
