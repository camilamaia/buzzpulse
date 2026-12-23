"""What the monitor reads from the environment: the .env, list variables, the sources turned off and the names of its tabs."""

from __future__ import annotations

import os
from pathlib import Path

from buzzpulse.errors import ConfigError

__all__ = ["SOURCES", "TABS", "env_list", "load_dotenv", "sources_off", "tab_name"]

# the names of the sources, as SOURCES_OFF and the Source column of the tabs say them
SOURCES = ("bluesky", "hackernews", "googlenews", "bingnews", "mastodon", "discourse", "x")

TABS = {
    "overview": ("SHEET_OVERVIEW_TAB", "Overview"),
    "log": ("SHEET_LOG_TAB", "Log"),
    "state": ("SHEET_STATE_TAB", "State"),
}


def load_dotenv(path: Path = Path(".env")) -> None:
    """Load the .env of the current directory (or `path`) into the environment, without overriding variables already set."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if (
            len(value) >= 2
            and value[0] == value[-1]
            and value[0] in "'\""
            and value[0] not in value[1:-1]
        ):
            value = value[1:-1]  # one quoted value; a list of quoted terms keeps every quote
        os.environ.setdefault(key.strip(), value)


def env_list(name: str, default: tuple[str, ...] = ()) -> tuple[str, ...]:
    """Read a comma-separated variable as a tuple, blanks dropped; `default` when unset or empty."""
    raw = os.environ.get(name, "")
    items = tuple(s.strip() for s in raw.split(",") if s.strip())
    return items or default


def sources_off() -> frozenset[str]:
    """Read SOURCES_OFF, the sources the monitor does not read (names as in SOURCES, any case); ConfigError on a name that is not one."""
    off = frozenset(s.lower() for s in env_list("SOURCES_OFF"))
    unknown = sorted(off - set(SOURCES))
    if unknown:
        raise ConfigError(
            f"SOURCES_OFF names no source: {', '.join(unknown)} (the sources are {', '.join(SOURCES)})"
        )
    return off


def tab_name(kind: str) -> str:
    """Name the overview, log or state tab, from its variable or the default."""
    var, default = TABS[kind]
    return os.environ.get(var) or default
