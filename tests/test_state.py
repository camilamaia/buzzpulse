"""state.py: the State tab, read once and written when something changed."""

from __future__ import annotations

from buzzpulse.state import State
from buzzpulse.style import STATE, style_requests
from tests.fakes import FakeSheet


def test_state_reads_the_values_and_turns_a_number_back_into_text():
    sheet = FakeSheet(tabs=("State",), rows=[["x_since_id/a", 123.0, "t"], ["", "", ""]])
    state = State(sheet)
    assert state.get("x_since_id/a") == "123"
    assert state.get("missing") is None


def test_state_creates_the_tab_on_the_first_run_with_its_look(sheet):
    assert State(sheet).get("anything") is None
    assert "State" in sheet.tabs()
    assert sheet.calls == [("batch_update", style_requests(sheet.tabs()["State"]["id"], STATE))]


def test_state_setting_the_same_value_writes_nothing():
    sheet = FakeSheet(tabs=("State",), rows=[["x_since_id/a", "123", "t"]])
    state = State(sheet)
    state.set("x_since_id/a", "123")
    state.flush()
    assert sheet.written == []


def test_state_flush_writes_the_whole_table_after_a_change(frozen_now):
    sheet = FakeSheet(tabs=("State",), rows=[["x_since_id/a", "123", "t"]])
    state = State(sheet)
    state.set("x_since_id/a", "124")
    state.set("x_scanned_at/a", "2026-12-22T12:00:00+00:00")
    state.flush()
    assert sheet.calls == [("ensure_rows", "State", 3)]
    assert sheet.written == [
        (
            "'State'!A1:C3",
            [
                ["Key", "Value", "Updated at (UTC)"],
                ["x_scanned_at/a", "2026-12-22T12:00:00+00:00", "2026-12-22 12:00:00"],
                ["x_since_id/a", "124", "2026-12-22 12:00:00"],
            ],
        )
    ]


def test_state_flush_writes_once_per_change(frozen_now):
    sheet = FakeSheet(tabs=("State",), rows=[])
    state = State(sheet)
    state.set("k", "v")
    state.flush()
    state.flush()
    assert len(sheet.written) == 1
