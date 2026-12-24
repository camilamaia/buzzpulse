"""The look of the monitor's tabs: frozen header, column widths, banding and formats, so a tab created from scratch looks the same.

A mention tab has a grey caption in row 1 and a dark header in row 2, both frozen; the Log
and State tabs have the dark header in row 1. Below it, every tab has one-line rows banded
white and grey, dates and numbers formatted, and a filter on the header. The mention tabs
also hide the Key and Slack sent columns and shade the Score from white to green.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from buzzpulse.env import tab_name
from buzzpulse.rows import (
    FOLLOWERS,
    FOUND,
    KEY,
    LIKES,
    POSTED,
    REPLIES,
    REPOSTS,
    SCORE,
    SENT,
    VIEWS,
)
from buzzpulse.sheets import Sheets
from buzzpulse.topics import Topic

__all__ = [
    "HEADER_HEIGHT",
    "LOG",
    "MENTIONS",
    "STATE",
    "TabStyle",
    "rgb",
    "style_requests",
    "style_tab",
    "style_tabs",
]

HEADER_HEIGHT = 34  # pixels
DATE_PATTERN = "yyyy-mm-dd hh:mm:ss"


def rgb(hex_color: str) -> dict:
    """Convert "#RRGGBB" to a Sheets rgbColor."""
    n = int(hex_color.lstrip("#"), 16)
    return {"red": (n >> 16) / 255, "green": ((n >> 8) & 255) / 255, "blue": (n & 255) / 255}


_HEADER = rgb("#2B3D4F")
_WHITE = rgb("#FFFFFF")
_BAND = rgb("#F4F6F9")
_CAPTION = rgb("#595959")
_SCORE_TOP = rgb("#56BA89")


@dataclass(frozen=True)
class TabStyle:
    """What a kind of tab looks like.

    The rows frozen at the top (the header is the last of them), the width of each column,
    the columns shown as a date, as a whole number, the score column, and the columns hidden
    [start, end).
    """

    frozen: int
    widths: tuple[int, ...]
    dates: tuple[int, ...] = ()
    numbers: tuple[int, ...] = ()
    score: int | None = None
    hidden: tuple[int, int] | None = None


MENTIONS = TabStyle(
    frozen=2,
    widths=(140, 140, 120, 160, 160, 80, 80, 80, 80, 80, 70, 460, 240, 100, 142),
    dates=(FOUND, POSTED),
    numbers=(FOLLOWERS, LIKES, REPOSTS, REPLIES, VIEWS),
    score=SCORE,
    hidden=(KEY, SENT + 1),
)
LOG = TabStyle(
    frozen=1,
    widths=(150, 100, 70, 70, 60, 70, 85, 70, 85, 360, 480),
    dates=(0,),
    numbers=(3, 4, 5, 6, 7, 8),
)
STATE = TabStyle(frozen=1, widths=(230, 230, 150), dates=(2,))
DROPPED = TabStyle(
    frozen=1,
    widths=(140, 140, 120, 160, 160, 460, 240, 100, 360),
    dates=(0, 1),
    hidden=(7, 8),  # the key
)


def style_requests(sheet_id: int, style: TabStyle) -> list[dict]:
    """Build the batchUpdate requests that give a tab its look. The body ranges are open at the bottom, so appended rows take the look."""
    width = len(style.widths)
    head = style.frozen - 1

    def grid(first: int, last: int | None = None, start: int = 0, end: int = width) -> dict:
        rng = {
            "sheetId": sheet_id,
            "startRowIndex": first,
            "startColumnIndex": start,
            "endColumnIndex": end,
        }
        return rng if last is None else {**rng, "endRowIndex": last + 1}

    def cells(rng: dict, fmt: dict, fields: str) -> dict:
        return {"repeatCell": {"range": rng, "cell": {"userEnteredFormat": fmt}, "fields": fields}}

    def columns(start: int, end: int, props: dict, fields: str) -> dict:
        return {
            "updateDimensionProperties": {
                "range": {
                    "sheetId": sheet_id,
                    "dimension": "COLUMNS",
                    "startIndex": start,
                    "endIndex": end,
                },
                "properties": props,
                "fields": fields,
            }
        }

    requests = [
        {
            "updateSheetProperties": {
                "properties": {
                    "sheetId": sheet_id,
                    "gridProperties": {"frozenRowCount": style.frozen},
                },
                "fields": "gridProperties.frozenRowCount",
            }
        },
        *[columns(i, i + 1, {"pixelSize": px}, "pixelSize") for i, px in enumerate(style.widths)],
        cells(
            grid(head, head),
            {
                "backgroundColorStyle": {"rgbColor": _HEADER},
                "wrapStrategy": "WRAP",
                "verticalAlignment": "MIDDLE",
                "textFormat": {"bold": True, "foregroundColorStyle": {"rgbColor": _WHITE}},
            },
            "userEnteredFormat(backgroundColorStyle,wrapStrategy,verticalAlignment,textFormat)",
        ),
        {
            "updateDimensionProperties": {
                "range": {
                    "sheetId": sheet_id,
                    "dimension": "ROWS",
                    "startIndex": head,
                    "endIndex": head + 1,
                },
                "properties": {"pixelSize": HEADER_HEIGHT},
                "fields": "pixelSize",
            }
        },
        cells(
            grid(style.frozen),
            {"wrapStrategy": "CLIP", "verticalAlignment": "MIDDLE"},
            "userEnteredFormat(wrapStrategy,verticalAlignment)",
        ),
        *[
            cells(
                grid(style.frozen, start=c, end=c + 1),
                {"numberFormat": {"type": "DATE_TIME", "pattern": DATE_PATTERN}},
                "userEnteredFormat.numberFormat",
            )
            for c in style.dates
        ],
        *[
            cells(
                grid(style.frozen, start=c, end=c + 1),
                {
                    "numberFormat": {"type": "NUMBER", "pattern": "#,##0"},
                    "horizontalAlignment": "RIGHT",
                },
                "userEnteredFormat(numberFormat,horizontalAlignment)",
            )
            for c in style.numbers
        ],
        {
            "addBanding": {
                "bandedRange": {
                    "range": grid(style.frozen),
                    "rowProperties": {
                        "firstBandColorStyle": {"rgbColor": _WHITE},
                        "secondBandColorStyle": {"rgbColor": _BAND},
                    },
                }
            }
        },
        {"setBasicFilter": {"filter": {"range": grid(head)}}},
    ]
    if head > 0:  # the caption above the header
        requests.append(
            cells(
                grid(0, head - 1),
                {
                    "verticalAlignment": "MIDDLE",
                    "textFormat": {"fontSize": 10, "foregroundColorStyle": {"rgbColor": _CAPTION}},
                },
                "userEnteredFormat(verticalAlignment,textFormat)",
            )
        )
    if style.score is not None:
        score = grid(style.frozen, start=style.score, end=style.score + 1)
        requests += [
            cells(
                score,
                {
                    "numberFormat": {"type": "NUMBER", "pattern": "0.00"},
                    "horizontalAlignment": "RIGHT",
                    "textFormat": {"bold": True},
                },
                "userEnteredFormat(numberFormat,horizontalAlignment,textFormat.bold)",
            ),
            {
                "addConditionalFormatRule": {
                    "index": 0,
                    "rule": {
                        "ranges": [score],
                        "gradientRule": {
                            "minpoint": {"type": "MIN", "colorStyle": {"rgbColor": _WHITE}},
                            "maxpoint": {"type": "MAX", "colorStyle": {"rgbColor": _SCORE_TOP}},
                        },
                    },
                }
            },
        ]
    if style.hidden:
        requests.append(columns(*style.hidden, {"hiddenByUser": True}, "hiddenByUser"))
    return requests


def style_tab(sheet: Sheets, title: str, style: TabStyle) -> None:
    """Give an existing tab its look, first dropping the banding and the conditional formats it has (they cannot overlap)."""
    sheet_id = sheet.tabs()[title]["id"]
    bands, rules = sheet.decorations(title)
    sheet.batch_update(
        [
            *[{"deleteBanding": {"bandedRangeId": b}} for b in bands],
            *[
                {"deleteConditionalFormatRule": {"sheetId": sheet_id, "index": 0}}
                for _ in range(rules)
            ],
            *style_requests(sheet_id, style),
        ]
    )


def style_tabs(sheet: Sheets, topics: Sequence[Topic]) -> list[str]:
    """Give every tab of the monitor that exists its look again: the topics' tabs and dropped tabs, the Log and the State. Return the tabs styled."""
    wanted = [
        *((t.tab, MENTIONS) for t in topics),
        *((t.dropped_tab, DROPPED) for t in topics),
        (tab_name("log"), LOG),
        (tab_name("state"), STATE),
    ]
    done = []
    for title, style in wanted:
        if title in sheet.tabs():
            style_tab(sheet, title, style)
            done.append(title)
    return done
