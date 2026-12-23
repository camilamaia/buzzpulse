"""The State tab: what the monitor remembers between runs, the X cursor per topic."""

from __future__ import annotations

from buzzpulse.clock import stamp, with_tz
from buzzpulse.env import tab_name
from buzzpulse.sheets import Sheets, a1
from buzzpulse.style import STATE, style_tab

__all__ = ["STATE_HEADER", "State"]

STATE_HEADER = ["Key", "Value", "Updated at ({tz})"]


class State:
    """The State tab: one key, value and time per row. Read once, written when flushed after a change."""

    def __init__(self, sheet: Sheets) -> None:
        """Bind to the spreadsheet; nothing is read until the first get()."""
        self.sheet = sheet
        self.tab = tab_name("state")
        self.values: dict[str, str] | None = None
        self.times: dict[str, str] = {}
        self.dirty = False

    def load(self) -> dict[str, str]:
        """Read the tab, creating it on the first run."""
        if self.values is None:
            self.values = {}
            if self.sheet.ensure_tab(self.tab):
                style_tab(self.sheet, self.tab, STATE)
            else:
                for row in self.sheet.read(a1(self.tab, "A2:C")):
                    row = (list(row) + ["", "", ""])[:3]
                    if row[0]:
                        value = row[1]
                        if isinstance(value, float) and value.is_integer():
                            value = int(value)  # an id typed by hand came back as a number
                        self.values[str(row[0])] = str(value)
                        self.times[str(row[0])] = str(row[2])
        return self.values

    def get(self, key: str) -> str | None:
        """Return the value of a key, None when unset."""
        return self.load().get(key) or None

    def set(self, key: str, value: str) -> None:
        """Change a value in memory; flush() writes it."""
        if self.load().get(key) != value:
            self.values[key] = value  # type: ignore[index]
            self.times[key] = stamp()
            self.dirty = True

    def flush(self) -> None:
        """Write the whole table when something changed."""
        if not self.dirty or self.values is None:
            return
        rows = [[k, v, self.times.get(k, "")] for k, v in sorted(self.values.items())]
        self.sheet.ensure_rows(self.tab, len(rows) + 1)
        self.sheet.write(a1(self.tab, f"A1:C{len(rows) + 1}"), [with_tz(STATE_HEADER), *rows])
        self.dirty = False
