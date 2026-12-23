"""What a run changes in a tab, decided without touching it: the new mentions, the metrics to refresh, the counts."""

from __future__ import annotations

import re
from collections import Counter
from datetime import datetime

from buzzpulse.clock import cell_time, zone
from buzzpulse.rows import (
    FIRST_ROW,
    FOLLOWERS,
    KEY,
    NEWS_SOURCES,
    POSTED,
    SCORE,
    SOURCE,
    TEXT,
    metric_cells,
)

__all__ = ["caption_for", "merge", "norm", "per_source", "title_key"]


def title_key(text: object) -> str:
    """Title comparison key: lowercase, letters and digits only."""
    return re.sub(r"\W+", " ", str(text or "").lower()).strip()


def norm(v: object) -> object:
    """Normalize a cell value for comparison: empty and None alike, numbers as floats, the rest as text."""
    if v is None or v == "":
        return ""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    return str(v)


def merge(rows: list[list], mentions: list[dict]) -> tuple[list[dict], dict[int, list]]:
    """Match the mentions against the tab's rows (rows[0] is row FIRST_ROW).

    Return the mentions not in the tab, in arrival order, and the metric cells (F:L)
    of the known ones whose metrics changed, by row number. X posts are read once, so
    they are never refreshed. The same news on Google and Bing is one row: the first
    to arrive stays.
    """
    by_key: dict[str, tuple[int, list]] = {}
    news_titles: set[str] = set()
    for i, row in enumerate(rows):
        if not row[KEY]:
            continue  # a row added by hand, or emptied: not the monitor's
        by_key[str(row[KEY])] = (FIRST_ROW + i, row)
        if row[SOURCE] in NEWS_SOURCES:
            news_titles.add(title_key(row[TEXT]))
    new: list[dict] = []
    updates: dict[int, list] = {}
    seen: set[str] = set()  # the same post from two queries: once
    for m in mentions:
        if m["url"] in seen:
            continue
        hit = by_key.get(m["url"])
        if hit:
            n, row = hit
            if m["source"] == "x":
                continue
            fresh = metric_cells(m)
            current = row[FOLLOWERS : TEXT + 1]
            if any(
                norm(a) != norm(b)
                for i, (a, b) in enumerate(zip(current, fresh, strict=True))
                if i != SCORE - FOLLOWERS
            ):
                updates[n] = fresh
            continue
        if m["source"] in NEWS_SOURCES:
            key = title_key(m["text"])
            if key in news_titles:
                continue
            news_titles.add(key)
        seen.add(m["url"])
        new.append(m)
    return new, updates


def per_source(rows: list[list], since: datetime) -> Counter:
    """How many rows per source were posted since `since`, for the caption and the log."""
    return Counter(str(row[SOURCE]) for row in rows if (t := cell_time(row[POSTED])) and t >= since)


def caption_for(counts: Counter, total: int, new: int) -> str:
    """Caption for row 1 of the tab: the time of the run in the display zone and the count per source."""
    z = zone()
    when = datetime.now(z.tz).strftime("%Y-%m-%d %H:%M") + f" {z.label}"
    listed = " · ".join(f"{k} {v}" for k, v in sorted(counts.items()))
    return f"Last run: {when} · {total} mentions ({new} new this run) · last 7 days per source: {listed}"
