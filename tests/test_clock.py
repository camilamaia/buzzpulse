"""clock.py: the display zone and the times of the spreadsheet."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from buzzpulse import clock
from buzzpulse.clock import UTC, Zone, cell_time, local_time, with_tz


def test_zone_from_env_defaults_to_utc():
    z = Zone.from_env()
    assert (z.name, z.label) == ("UTC", "UTC")


def test_zone_from_env_reads_the_name_and_the_label(monkeypatch):
    monkeypatch.setenv("TIMEZONE", "America/Sao_Paulo")
    assert Zone.from_env().label == "America/Sao_Paulo"  # the abbreviation is "-03", not a word
    monkeypatch.setenv("TIMEZONE_LABEL", "BRT")
    assert Zone.from_env().label == "BRT"


def test_unknown_zone_falls_back_to_utc(monkeypatch, capsys):
    monkeypatch.setenv("TIMEZONE", "Mars/Olympus")
    assert Zone.from_env().name == "UTC"
    assert "unknown TIMEZONE" in capsys.readouterr().err


def test_local_time_and_headers_follow_the_configured_zone():
    clock.configure(Zone("Asia/Tokyo", "JST", ZoneInfo("Asia/Tokyo")))
    assert local_time("2026-12-22T00:30:00Z") == "2026-12-22 09:30:00"
    assert local_time("2026-12-22T00:30:00") == "2026-12-22 09:30:00"  # naive means UTC
    assert local_time("not a date") == "not a date" and local_time("") == ""
    assert with_tz(["Found at ({tz})", "Source"]) == ["Found at (JST)", "Source"]


def test_cell_time_reads_text_serial_numbers_and_iso():
    clock.configure(UTC)
    assert cell_time("2026-12-22 09:30:00") == datetime(2026, 12, 22, 9, 30, tzinfo=timezone.utc)
    assert cell_time(45000.5) == datetime(1899, 12, 30, tzinfo=timezone.utc) + timedelta(days=45000.5)
    assert cell_time("2026-12-22T09:30:00+02:00").utcoffset() == timedelta(hours=2)
    assert cell_time("") is None and cell_time(None) is None and cell_time(True) is None and cell_time("x") is None
