"""Reading and writing a topic's tab in the spreadsheet; what to write is decided in merge.py."""

from __future__ import annotations

from buzzpulse.env import tab_name
from buzzpulse.rows import LAST_COL, handle_formula, header, pad, score_formula, to_row
from buzzpulse.sheets import Sheets, a1
from buzzpulse.style import MENTIONS, style_tab
from buzzpulse.topics import Topic

__all__ = ["blocks", "read_tab", "write_tab"]


def read_tab(sheet: Sheets | None, topic: Topic) -> tuple[bool, list[list]]:
    """Read the topic's tab: whether row 2 is the header, and the rows from row 3 on. Empty when there is no spreadsheet or tab yet."""
    if sheet is None or topic.tab not in sheet.tabs():
        return False, []
    values = sheet.read(a1(topic.tab, f"A2:{LAST_COL}"))
    head = pad(values[0]) if values else []
    return head == header(), [pad(r) for r in values[1:]]


def blocks(updates: dict[int, list]) -> list[tuple[int, list[list]]]:
    """Group the updates by row number into contiguous blocks: (first row, rows)."""
    out: list[tuple[int, list[list]]] = []
    for n in sorted(updates):
        if out and out[-1][0] + len(out[-1][1]) == n:
            out[-1][1].append(updates[n])
        else:
            out.append((n, [updates[n]]))
    return out


def write_tab(
    sheet: Sheets,
    topic: Topic,
    has_header: bool,
    caption: str,
    updates: dict[int, list],
    new: list[dict],
    first_new: int,
) -> None:
    """Write the run into the tab: the header when missing, the caption, the changed metrics and the new rows at the end, then the formulas."""
    if sheet.ensure_tab(topic.tab):
        style_tab(sheet, topic.tab, MENTIONS)
    data: list[tuple[str, list[list]]] = [(a1(topic.tab, "A1"), [[caption]])]
    if not has_header:
        data.append((a1(topic.tab, f"A2:{LAST_COL}2"), [header()]))
    for start, rows in blocks(updates):
        data.append((a1(topic.tab, f"F{start}:L{start + len(rows) - 1}"), rows))
    if new:
        last = first_new + len(new) - 1
        sheet.ensure_rows(topic.tab, last)
        data.append((a1(topic.tab, f"A{first_new}:{LAST_COL}{last}"), [to_row(m) for m in new]))
    sheet.write_many(data)
    sep, dec = sheet.formula_separators()  # the spreadsheet's locale decides them
    formulas = [
        (a1(topic.tab, "K3"), [[score_formula(sep, dec)]])
    ]  # every run: the score column dies if K3 is cleared
    overview = sheet.tabs().get(tab_name("overview"))
    if overview:  # row 1, past the caption: the way to the note
        formulas.append(
            (
                a1(topic.tab, "L1"),
                [
                    [
                        f'=HYPERLINK("#gid={overview["id"]}"{sep}"How this tab is built: see {tab_name("overview")}")'
                    ]
                ],
            )
        )
    if new:
        formulas.append(
            (
                a1(topic.tab, f"E{first_new}:E{first_new + len(new) - 1}"),
                [[handle_formula(m, sep)] for m in new],
            )
        )
    sheet.write_many(formulas, formulas=True)
