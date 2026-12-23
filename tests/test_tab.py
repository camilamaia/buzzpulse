"""tab.py: reading a topic's tab, grouping the updates, and writing a run into the tab."""

from __future__ import annotations

from buzzpulse.rows import FIRST_ROW, handle_formula, header, pad, score_formula, to_row
from buzzpulse.style import MENTIONS, style_requests
from buzzpulse.tab import blocks, read_tab, write_tab
from tests.fakes import FakeSheet


def test_blocks_groups_contiguous_rows():
    assert blocks({5: ["a"], 6: ["b"], 9: ["c"]}) == [(5, [["a"], ["b"]]), (9, [["c"]])]


def test_blocks_of_nothing_is_empty():
    assert blocks({}) == []


def test_read_tab_without_a_spreadsheet_is_empty(topic):
    assert read_tab(None, topic) == (False, [])


def test_read_tab_without_the_tab_is_empty(topic, sheet):
    assert read_tab(sheet, topic) == (False, [])


def test_read_tab_recognizes_the_header_and_pads_the_rows(topic, mention):
    row = to_row(mention())
    sheet = FakeSheet(
        tabs=("Mentions",), rows=[header(), row[:5]]
    )  # the spreadsheet drops the empty cells at the end
    assert read_tab(sheet, topic) == (True, [pad(row[:5])])


def test_read_tab_notices_a_missing_header(topic):
    sheet = FakeSheet(tabs=("Mentions",), rows=[["Something else"]])
    assert read_tab(sheet, topic) == (False, [])


def test_write_tab_creates_the_tab_with_its_look_and_writes_the_header(
    topic, sheet, mention, frozen_now
):
    write_tab(
        sheet,
        topic,
        has_header=False,
        caption="cap",
        updates={},
        new=[mention()],
        first_new=FIRST_ROW,
    )
    assert "Mentions" in sheet.tabs()
    assert sheet.calls == [
        ("batch_update", style_requests(sheet.tabs()["Mentions"]["id"], MENTIONS)),
        ("ensure_rows", "Mentions", 3),
    ]
    assert sheet.written == [
        ("'Mentions'!A1", [["cap"]]),
        ("'Mentions'!A2:O2", [header()]),
        ("'Mentions'!A3:O3", [to_row(mention())]),
    ]
    assert sheet.formulas == [
        ("'Mentions'!K3", [[score_formula()]]),
        ("'Mentions'!E3:E3", [[handle_formula(mention())]]),
    ]


def test_write_tab_writes_the_formulas_with_the_separators_of_the_spreadsheet(
    topic, mention, frozen_now
):
    sheet = FakeSheet(tabs=("Mentions",), separators=(";", ","))
    write_tab(
        sheet,
        topic,
        has_header=True,
        caption="cap",
        updates={},
        new=[mention()],
        first_new=FIRST_ROW,
    )
    assert sheet.formulas == [
        ("'Mentions'!K3", [[score_formula(";", ",")]]),
        ("'Mentions'!E3:E3", [[handle_formula(mention(), ";")]]),
    ]
    assert ";" in sheet.formulas[0][1][0][0] and "1,5" in sheet.formulas[0][1][0][0]


def test_write_tab_on_an_existing_tab_writes_the_caption_the_changed_metrics_and_the_score_formula(
    topic,
):
    sheet = FakeSheet(tabs=("Mentions",))
    write_tab(
        sheet,
        topic,
        has_header=True,
        caption="cap",
        updates={4: ["m4"], 5: ["m5"], 9: ["m9"]},
        new=[],
        first_new=10,
    )
    assert sheet.calls == []
    assert sheet.written == [
        ("'Mentions'!A1", [["cap"]]),
        ("'Mentions'!F4:L5", [["m4"], ["m5"]]),
        ("'Mentions'!F9:L9", [["m9"]]),
    ]
    assert sheet.formulas == [("'Mentions'!K3", [[score_formula()]])]


def test_write_tab_links_row_1_to_the_overview_when_that_tab_exists(topic):
    sheet = FakeSheet(tabs=("Overview", "Mentions"), separators=(";", ","))
    write_tab(sheet, topic, has_header=True, caption="cap", updates={}, new=[], first_new=3)
    assert sheet.formulas == [
        ("'Mentions'!K3", [[score_formula(";", ",")]]),
        ("'Mentions'!L1", [['=HYPERLINK("#gid=0";"How this tab is built: see Overview")']]),
    ]
