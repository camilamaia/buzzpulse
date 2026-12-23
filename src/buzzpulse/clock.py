"""The time zone the spreadsheet shows times in, and the times written to and read from it.

TIMEZONE (an IANA name, default UTC) and TIMEZONE_LABEL (default: the zone's
abbreviation, else its name) are read once by Zone.from_env(), and configure() makes
that zone the one every function here uses; until then it is UTC. Date windows stay
in UTC.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

__all__ = [
    "UTC_ZONE",
    "Zone",
    "cell_time",
    "configure",
    "local_time",
    "now_iso",
    "stamp",
    "with_tz",
    "zone",
]

SHOWN = "%Y-%m-%d %H:%M:%S"  # how the spreadsheet shows a time


@dataclass(frozen=True)
class Zone:
    """A display zone: its IANA name, its label in the headers and the tzinfo."""

    name: str
    label: str
    tz: tzinfo

    @classmethod
    def from_env(cls) -> Zone:
        """Read TIMEZONE and TIMEZONE_LABEL; an unknown zone falls back to UTC with a warning."""
        name = os.environ.get("TIMEZONE") or "UTC"
        try:
            tz: tzinfo = ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError):
            print(f"warning: unknown TIMEZONE {name!r}, showing times in UTC", file=sys.stderr)
            tz, name = UTC, "UTC"
        abbr = datetime.now(tz).tzname() or name
        return cls(name, os.environ.get("TIMEZONE_LABEL") or (abbr if abbr.isalpha() else name), tz)


UTC_ZONE = Zone("UTC", "UTC", UTC)
_zone = UTC_ZONE


def configure(z: Zone) -> None:
    """Make `z` the zone the functions below use; the command line calls it once, from the environment."""
    global _zone
    _zone = z


def zone() -> Zone:
    """Return the configured zone, UTC until configure() is called."""
    return _zone


def now_iso() -> str:
    """Now in UTC, ISO 8601 with seconds."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def stamp() -> str:
    """Now as the spreadsheet shows times."""
    return datetime.now(_zone.tz).strftime(SHOWN)


def local_time(iso: str) -> str:
    """ISO timestamp (any offset, Z or naive UTC) as "YYYY-MM-DD HH:MM:SS" in the zone; unparseable stays as is."""
    if not iso:
        return ""
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return iso
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(_zone.tz).strftime(SHOWN)


def cell_time(value: object) -> datetime | None:
    """Parse a Found at or Posted at cell: the text the monitor writes, or a date typed by hand (a serial number); None when neither."""
    if isinstance(value, bool) or value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return datetime(1899, 12, 30, tzinfo=_zone.tz) + timedelta(days=float(value))
    text = str(value)
    try:
        return datetime.strptime(text, SHOWN).replace(tzinfo=_zone.tz)
    except ValueError:
        pass
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=_zone.tz)


def with_tz(row: Sequence[str]) -> list[str]:
    """Fill the zone's label into a header row ({tz})."""
    return [h.format(tz=_zone.label) for h in row]
