"""clock.py: the display zone and the times of the spreadsheet."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from buzzpulse import clock
from buzzpulse.clock import Zone, cell_time, local_time, now_iso, stamp, with_tz

TOKYO = Zone("Asia/Tokyo", "JST", ZoneInfo("Asia/Tokyo"))


def test_zone_from_env_defaults_to_utc():
    z = Zone.from_env()
    assert (z.name, z.label) == ("UTC", "UTC")


def test_zone_from_env_labels_a_zone_without_a_word_abbreviation_by_its_name(monkeypatch):
    monkeypatch.setenv("TIMEZONE", "America/Sao_Paulo")  # the abbreviation is "-03"
    assert Zone.from_env().label == "America/Sao_Paulo"


def test_zone_from_env_reads_the_label(monkeypatch):
    monkeypatch.setenv("TIMEZONE", "America/Sao_Paulo")
    monkeypatch.setenv("TIMEZONE_LABEL", "BRT")
    assert Zone.from_env().label == "BRT"


def test_unknown_zone_falls_back_to_utc_with_a_warning(monkeypatch, capsys):
    monkeypatch.setenv("TIMEZONE", "Mars/Olympus")
    assert Zone.from_env().name == "UTC"
    assert "unknown TIMEZONE" in capsys.readouterr().err


def test_now_iso_is_utc_with_seconds(frozen_now):
    assert now_iso() == "2026-12-22T12:00:00+00:00"


def test_stamp_shows_now_in_the_configured_zone(frozen_now):
    clock.configure(TOKYO)
    assert stamp() == "2026-12-22 21:00:00"


@pytest.mark.parametrize(
    ("iso", "shown"),
    [
        pytest.param("2026-12-22T00:30:00Z", "2026-12-22 09:30:00", id="utc-z"),
        pytest.param("2026-12-22T00:30:00", "2026-12-22 09:30:00", id="naive-means-utc"),
        pytest.param("2026-12-22T02:30:00+02:00", "2026-12-22 09:30:00", id="with-an-offset"),
        pytest.param("not a date", "not a date", id="unparseable-stays-as-is"),
        pytest.param("", "", id="empty"),
    ],
)
def test_local_time_shows_the_instant_in_the_configured_zone(iso, shown):
    clock.configure(TOKYO)
    assert local_time(iso) == shown


def test_with_tz_fills_the_label_into_the_headers():
    clock.configure(TOKYO)
    assert with_tz(["Found at ({tz})", "Source"]) == ["Found at (JST)", "Source"]


@pytest.mark.parametrize(
    ("cell", "expected"),
    [
        pytest.param(
            "2026-12-22 09:30:00",
            datetime(2026, 12, 22, 9, 30, tzinfo=UTC),
            id="the-text-the-monitor-writes",
        ),
        pytest.param(
            45000.5,
            datetime(1899, 12, 30, tzinfo=UTC) + timedelta(days=45000.5),
            id="a-date-typed-by-hand-is-a-serial-number",
        ),
        pytest.param(
            "2026-12-22T09:30:00+02:00",
            datetime(2026, 12, 22, 7, 30, tzinfo=UTC),
            id="iso-with-an-offset",
        ),
        pytest.param(
            "2026-12-22T09:30:00",
            datetime(2026, 12, 22, 9, 30, tzinfo=UTC),
            id="iso-naive-is-in-the-zone",
        ),
        pytest.param("", None, id="empty"),
        pytest.param(None, None, id="none"),
        pytest.param(True, None, id="a-bool-is-not-a-serial-number"),
        pytest.param("x", None, id="junk"),
    ],
)
def test_cell_time_reads_text_serial_numbers_and_iso(cell, expected):
    assert cell_time(cell) == expected
