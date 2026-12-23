"""Fakes for the two things a run talks to, the spreadsheet and Slack. They record what the monitor did."""

from __future__ import annotations

from buzzpulse.errors import SlackError

__all__ = ["FakeSheet", "FakeSlack"]


class FakeSheet:
    """A spreadsheet in memory, with the part of the Sheets interface the monitor uses.

    `tabs` are the tabs that exist and `rows` what any read returns. `written` collects
    the (range, values) pairs of every RAW write, `formulas` the ones written as
    formulas, and `calls` the changes to the grid (ensure_rows, delete_rows, hide_columns, batch_update).
    `decorated` is what decorations() answers for a tab: the banded range ids and the number of conditional formats.
    """

    def __init__(
        self,
        tabs: tuple[str, ...] = (),
        rows: list[list] | None = None,
        separators: tuple[str, str] = (",", "."),
    ) -> None:
        self._tabs = {title: {"id": n, "rows": 1000} for n, title in enumerate(tabs)}
        self.separators = separators  # what formula_separators() answers: en_US by default
        self.rows = rows or []
        self.written: list[tuple[str, list[list]]] = []
        self.formulas: list[tuple[str, list[list]]] = []
        self.calls: list[tuple] = []
        self.decorated: dict[
            str, tuple[list[int], int]
        ] = {}  # what decorations() answers per tab: banded range ids, rule count

    def tabs(self) -> dict[str, dict]:
        return self._tabs

    def formula_separators(self) -> tuple[str, str]:
        return self.separators

    def ensure_tab(self, title: str) -> bool:
        if title in self._tabs:
            return False
        self._tabs[title] = {"id": len(self._tabs), "rows": 1000}
        return True

    def ensure_rows(self, title: str, needed: int) -> None:
        self.calls.append(("ensure_rows", title, needed))

    def delete_rows(self, title: str, start: int, end: int) -> None:
        self.calls.append(("delete_rows", title, start, end))

    def hide_columns(self, title: str, start: int, end: int) -> None:
        self.calls.append(("hide_columns", title, start, end))

    def decorations(self, title: str) -> tuple[list[int], int]:
        return self.decorated.get(title, ([], 0))

    def batch_update(self, requests: list[dict]) -> None:
        self.calls.append(("batch_update", requests))

    def read(self, rng: str) -> list[list]:
        return self.rows

    def write_many(self, data: list[tuple[str, list[list]]], formulas: bool = False) -> None:
        (self.formulas if formulas else self.written).extend(data)

    def write(self, rng: str, values: list[list], formulas: bool = False) -> None:
        self.write_many([(rng, values)], formulas)


class FakeSlack:
    """A sender that keeps the messages instead of posting them; `fail_at` makes that post (counted from 1) raise."""

    format = "mrkdwn"

    def __init__(self, fail_at: int | None = None) -> None:
        self.posts: list[tuple[str, bool]] = []
        self.fail_at = fail_at

    def post(self, text: str, unfurl: bool) -> None:
        if self.fail_at is not None and len(self.posts) + 1 == self.fail_at:
            raise SlackError("channel_not_found")
        self.posts.append((text, unfurl))
