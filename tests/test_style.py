"""style.py: the look of the monitor's tabs, the same for a tab created from scratch."""

from __future__ import annotations

from buzzpulse.rows import KEY, SCORE, SENT
from buzzpulse.style import (
    DROPPED,
    HEADER_HEIGHT,
    LOG,
    MENTIONS,
    STATE,
    TabStyle,
    rgb,
    style_requests,
    style_tab,
    style_tabs,
)
from tests.fakes import FakeSheet


def kinds(requests: list[dict]) -> list[str]:
    return [next(iter(r)) for r in requests]


def test_rgb_turns_a_hex_colour_into_fractions():
    assert rgb("#FF0080") == {"red": 1, "green": 0, "blue": 128 / 255}


def test_a_mention_tab_freezes_the_caption_and_the_header_hides_the_keys_and_shades_the_score():
    requests = style_requests(7, MENTIONS)
    assert requests[0] == {
        "updateSheetProperties": {
            "properties": {"sheetId": 7, "gridProperties": {"frozenRowCount": 2}},
            "fields": "gridProperties.frozenRowCount",
        }
    }
    widths = [r["updateDimensionProperties"] for r in requests[1:16]]
    assert [w["properties"]["pixelSize"] for w in widths] == list(MENTIONS.widths) and widths[0][
        "range"
    ]["dimension"] == "COLUMNS"
    header = requests[16]["repeatCell"]
    assert header["range"] == {
        "sheetId": 7,
        "startRowIndex": 1,
        "endRowIndex": 2,
        "startColumnIndex": 0,
        "endColumnIndex": 15,
    }
    assert header["cell"]["userEnteredFormat"]["backgroundColorStyle"] == {
        "rgbColor": rgb("#2B3D4F")
    }
    assert header["cell"]["userEnteredFormat"]["textFormat"]["bold"] is True
    assert requests[17]["updateDimensionProperties"]["properties"] == {"pixelSize": HEADER_HEIGHT}
    body = requests[18]["repeatCell"]
    assert body["range"] == {
        "sheetId": 7,
        "startRowIndex": 2,
        "startColumnIndex": 0,
        "endColumnIndex": 15,
    }  # open at the bottom
    assert body["cell"]["userEnteredFormat"] == {
        "wrapStrategy": "CLIP",
        "verticalAlignment": "MIDDLE",
    }
    dates = [
        r
        for r in requests
        if r.get("repeatCell", {}).get("fields") == "userEnteredFormat.numberFormat"
    ]
    assert [d["repeatCell"]["range"]["startColumnIndex"] for d in dates] == [0, 1]
    assert dates[0]["repeatCell"]["cell"]["userEnteredFormat"]["numberFormat"] == {
        "type": "DATE_TIME",
        "pattern": "yyyy-mm-dd hh:mm:ss",
    }
    numbers = [
        r
        for r in requests
        if r.get("repeatCell", {}).get("fields")
        == "userEnteredFormat(numberFormat,horizontalAlignment)"
    ]
    assert [n["repeatCell"]["range"]["startColumnIndex"] for n in numbers] == [5, 6, 7, 8, 9]
    banding = next(r for r in requests if "addBanding" in r)["addBanding"]["bandedRange"]
    assert banding["range"] == body["range"] and banding["rowProperties"][
        "secondBandColorStyle"
    ] == {"rgbColor": rgb("#F4F6F9")}
    assert (
        next(r for r in requests if "setBasicFilter" in r)["setBasicFilter"]["filter"]["range"][
            "startRowIndex"
        ]
        == 1
    )
    caption = next(
        r
        for r in requests
        if r.get("repeatCell", {}).get("fields")
        == "userEnteredFormat(verticalAlignment,textFormat)"
    )
    assert (
        caption["repeatCell"]["range"]["startRowIndex"] == 0
        and caption["repeatCell"]["range"]["endRowIndex"] == 1
    )
    score = [
        r
        for r in requests
        if r.get("repeatCell", {}).get("range", {}).get("startColumnIndex") == SCORE
        and "numberFormat" in r["repeatCell"]["cell"]["userEnteredFormat"]
    ]
    assert score[-1]["repeatCell"]["cell"]["userEnteredFormat"]["numberFormat"] == {
        "type": "NUMBER",
        "pattern": "0.00",
    }
    rule = next(r for r in requests if "addConditionalFormatRule" in r)["addConditionalFormatRule"]
    assert rule["rule"]["ranges"] == [
        {"sheetId": 7, "startRowIndex": 2, "startColumnIndex": SCORE, "endColumnIndex": SCORE + 1}
    ]
    assert rule["rule"]["gradientRule"]["maxpoint"] == {
        "type": "MAX",
        "colorStyle": {"rgbColor": rgb("#56BA89")},
    }
    hidden = requests[-1]["updateDimensionProperties"]
    assert (hidden["range"]["startIndex"], hidden["range"]["endIndex"], hidden["properties"]) == (
        KEY,
        SENT + 1,
        {"hiddenByUser": True},
    )


def test_the_log_and_state_tabs_freeze_the_header_only_with_no_caption_score_or_hidden_columns():
    for style in (LOG, STATE):
        requests = style_requests(3, style)
        assert requests[0]["updateSheetProperties"]["properties"]["gridProperties"] == {
            "frozenRowCount": 1
        }
        header = requests[1 + len(style.widths)]["repeatCell"]["range"]
        assert (header["startRowIndex"], header["endRowIndex"], header["endColumnIndex"]) == (
            0,
            1,
            len(style.widths),
        )
        assert not {"addConditionalFormatRule"} & set(kinds(requests))
        assert "userEnteredFormat(verticalAlignment,textFormat)" not in [
            r.get("repeatCell", {}).get("fields") for r in requests
        ]
        assert all(
            r["updateDimensionProperties"]["properties"] != {"hiddenByUser": True}
            for r in requests
            if "updateDimensionProperties" in r
        )
    assert [
        r["repeatCell"]["range"]["startColumnIndex"]
        for r in style_requests(3, LOG)
        if r.get("repeatCell", {}).get("fields") == "userEnteredFormat.numberFormat"
    ] == [0]
    assert [
        r["repeatCell"]["range"]["startColumnIndex"]
        for r in style_requests(3, STATE)
        if r.get("repeatCell", {}).get("fields") == "userEnteredFormat.numberFormat"
    ] == [2]


def test_style_tab_drops_the_banding_and_the_rules_the_tab_has_before_adding_its_own():
    sheet = FakeSheet(tabs=("Mentions",))
    sheet.decorated["Mentions"] = ([11, 12], 2)
    style_tab(sheet, "Mentions", MENTIONS)
    ((_, requests),) = sheet.calls
    assert requests[:4] == [
        {"deleteBanding": {"bandedRangeId": 11}},
        {"deleteBanding": {"bandedRangeId": 12}},
        {"deleteConditionalFormatRule": {"sheetId": 0, "index": 0}},
        {"deleteConditionalFormatRule": {"sheetId": 0, "index": 0}},
    ]
    assert requests[4:] == style_requests(0, MENTIONS)


def test_style_tabs_styles_the_tabs_of_the_monitor_that_exist(topic):
    sheet = FakeSheet(tabs=("Overview", "Log", "Mentions"))
    assert style_tabs(sheet, [topic]) == [
        "Mentions",
        "Log",
    ]  # the State tab is missing; the Overview has a look of its own
    assert [c[1] for c in sheet.calls] == [style_requests(2, MENTIONS), style_requests(1, LOG)]


def test_style_tabs_styles_the_dropped_tab_too(topic):
    sheet = FakeSheet(tabs=("Mentions", "Dropped"))
    assert style_tabs(sheet, [topic]) == ["Mentions", "Dropped"]
    assert sheet.calls[1][1] == style_requests(1, DROPPED)


def test_a_style_is_a_value():
    assert TabStyle(frozen=1, widths=(1,)) == TabStyle(frozen=1, widths=(1,))
