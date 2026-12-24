"""overview.py: the readers' note follows the configuration, and is written a fixed height."""

from __future__ import annotations

from buzzpulse.overview import (
    COLUMN_WIDTHS,
    FORMATS,
    NOTES_LAST_COL,
    NOTES_ROWS,
    SECTION_COLORS,
    _or,
    lines_of,
    notes,
    rgb,
    section_format,
    section_widths,
    sections,
    spans,
    style_requests,
    tab_links,
    tab_palette,
    tab_requests,
    write_notes,
)
from tests.fakes import FakeSheet
from buzzpulse.topics import load_topics


def test_notes_name_the_channel(make_topic):
    t = make_topic(SLACK_CHANNEL_NAME="#mentions")
    (text,) = notes((t,))[1]
    assert "posts the new ones to #mentions in Slack. " in text


def test_notes_say_that_the_label_opens_the_messages_when_topics_share_a_channel(monkeypatch):
    monkeypatch.setenv("SLACK_CHANNEL_NAME", "#mentions")
    monkeypatch.setenv(
        "SLACK_WEBHOOK_URL", "https://hooks.slack.com/x"
    )  # unprefixed: both topics post there
    monkeypatch.setenv("TOPICS", "acme,globex")
    monkeypatch.setenv("TOPIC_ACME_TERMS", "acme")
    monkeypatch.setenv("TOPIC_GLOBEX_TERMS", "globex")
    (text,) = notes(load_topics())[1]
    assert "to #mentions in Slack, each message starting with the topic's name. " in text


def test_notes_do_not_mention_the_label_when_each_topic_has_its_own_channel(monkeypatch):
    monkeypatch.setenv("TOPICS", "acme,globex")
    for name in ("ACME", "GLOBEX"):
        monkeypatch.setenv(f"TOPIC_{name}_TERMS", name.lower())
        monkeypatch.setenv(f"TOPIC_{name}_SLACK_WEBHOOK_URL", f"https://hooks.slack.com/{name}")
        monkeypatch.setenv(f"TOPIC_{name}_SLACK_CHANNEL_NAME", f"#{name.lower()}")
    (text,) = notes(load_topics())[1]
    assert "to #acme, #globex in Slack. " in text


def test_write_notes_writes_the_note_as_a_rectangle_of_a_fixed_height(sheet, topic):
    write_notes(sheet, [topic])
    assert "Overview" in sheet.tabs()
    assert sheet.calls[0] == ("ensure_rows", "Overview", NOTES_ROWS)
    (rng, values) = sheet.written[0]
    assert rng == f"'Overview'!A1:{NOTES_LAST_COL}{NOTES_ROWS}"
    assert len(values) == NOTES_ROWS
    assert {len(row) for row in values} == {len(values[0])}
    assert values[-1] == [""] * len(values[0])


def test_notes_open_with_the_title_the_intro_and_the_notice_then_the_sections_after_a_blank_row(
    topic,
):
    _, intro, notice, parts = sections([topic])
    rows = notes([topic])
    assert (
        len(intro) < 400 and "from column P on" in notice
    )  # short enough to read without scrolling; what is safe to do in the tabs
    assert [p[0] for p in parts] == [
        "Tabs",
        "Topics",
        "Judge",
        "Sources",
        "Columns of the mention tabs",
        "Columns of the Log tab",
        "Columns of the State tab",
        "Score",
        "Rules",
    ]
    assert set(SECTION_COLORS) == {p[0] for p in parts}  # every section has its colour
    assert rows[:3] == [[rows[0][0]], [intro], [notice]]
    assert rows[3:6] == [[], ["Tabs"], list(parts[0][1])]  # blank, section band, header
    assert rows[-len(parts[-1][2]) - 1] == [
        "Rules"
    ]  # the last section has no header: its rows follow the band


def test_the_tabs_section_names_every_tab_of_the_monitor(make_topic):
    topic = make_topic(SLACK_CHANNEL_NAME="#mentions")
    (_, _, (name, header, rows)) = sections([topic])[3][0][0], None, sections([topic])[3][0]
    assert (name, header) == ("Tabs", ["Tab", "What it holds"])
    assert [r[0] for r in rows] == [
        "Overview",
        "Mentions",
        "State",
        "Log",
    ]  # the order of the tabs in the spreadsheet
    assert rows[1][1].startswith("The mentions of mentions: acme. ") and rows[1][1].endswith(
        "; the new ones go to #mentions in Slack"
    )


def test_spans_follow_the_rows_of_the_note(topic):
    rows = notes([topic])
    kinds = spans([topic])
    assert kinds[:3] == [("title", 0, 0, ""), ("intro", 1, 1, ""), ("notice", 2, 2, "")]
    for kind, first, last, section in kinds:
        assert first <= last and rows[first] != []  # never a blank row
        if kind == "section":
            assert rows[first] == [section] and rows[first - 1] == []
    assert kinds[-1][2] == len(rows) - 1  # the last body row is the last row


def test_tab_links_point_the_tabs_section_at_the_tabs_that_exist(topic):
    sheet = FakeSheet(tabs=("Overview", "Mentions", "Log"), separators=(";", ","))
    rows, kinds = notes([topic]), spans([topic])
    links = tab_links(sheet, "Overview", rows, kinds)
    (_, first, _, _) = next(k for k in kinds if k[0] == "body" and k[3] == "Tabs")
    assert links == [
        (f"'Overview'!A{first + 1}", [['=HYPERLINK("#gid=0";"Overview")']]),
        (f"'Overview'!A{first + 2}", [['=HYPERLINK("#gid=1";"Mentions")']]),
        (f"'Overview'!A{first + 4}", [['=HYPERLINK("#gid=2";"Log")']]),
    ]  # State does not exist yet: its name stays text


def test_write_notes_links_the_tabs_and_styles_the_tab_after_writing_it(sheet, topic):
    write_notes(sheet, [topic])
    rows, kinds = notes([topic]), spans([topic])
    assert (
        sheet.formulas == tab_links(sheet, "Overview", rows, kinds) and sheet.formulas
    )  # the Overview tab links to itself at least
    ((kind, requests),) = [c for c in sheet.calls if c[0] == "batch_update"][-1:]
    assert sheet.calls.index(("ensure_rows", "Overview", NOTES_ROWS)) < sheet.calls.index(
        (kind, requests)
    )
    tabs = tab_requests(sheet, rows, kinds)
    assert (
        requests
        == style_requests(
            sheet.tabs()["Overview"]["id"], kinds, NOTES_ROWS, rows, section_widths([topic])
        )
        + tabs
    )
    assert tabs == [
        {
            "updateSheetProperties": {
                "properties": {
                    "sheetId": sheet.tabs()["Overview"]["id"],
                    "index": 0,
                    "tabColorStyle": {"rgbColor": rgb(tab_palette(0)[0])},
                },
                "fields": "index,tabColorStyle",
            }
        }
    ]  # the only tab that exists; it is the 1st row of the Tabs section


def test_tab_requests_put_the_tabs_in_the_order_of_the_tabs_section(topic):
    sheet = FakeSheet(tabs=("Log", "Mentions", "Overview"))
    rows, kinds = notes([topic]), spans([topic])
    out = [
        (
            r["updateSheetProperties"]["properties"]["sheetId"],
            r["updateSheetProperties"]["properties"]["index"],
        )
        for r in tab_requests(sheet, rows, kinds)
    ]
    assert out == [
        (2, 0),
        (1, 1),
        (0, 2),
    ]  # Overview, Mentions, Log, each set in turn; State is missing and takes no index


def test_narrow_sections_merge_their_last_column_to_the_edge_and_size_the_rows_by_their_lines(
    topic,
):
    widths = section_widths([topic])
    assert (
        widths["Tabs"] == 2
        and widths["Topics"] == 7
        and widths["Sources"] == 7
        and widths["Rules"] == 2
    )
    assert (
        lines_of(["short", "x" * 500], [190, 1580]) == 3
        and lines_of(["a" * 60, "b"], [190, 1580]) == 3
        and lines_of([], [190]) == 1
    )
    rows = [
        [],
        [],
        [],
        [],
        ["Tabs"],
        ["Tab", "What it holds"],
        ["Overview", "y" * 300],
        ["Log", "z"],
    ]
    kinds = [("section", 4, 4, "Tabs"), ("header", 5, 5, "Tabs"), ("body", 6, 7, "Tabs")]
    styled = style_requests(7, kinds, 10, rows, widths)[3 + len(COLUMN_WIDTHS) :]
    merges = [r["mergeCells"]["range"] for r in styled if "mergeCells" in r]
    assert merges == [
        {
            "sheetId": 7,
            "startRowIndex": n,
            "endRowIndex": n + 1,
            "startColumnIndex": 1,
            "endColumnIndex": 7,
        }
        for n in (5, 6, 7)
    ]
    heights = [
        (
            r["updateDimensionProperties"]["range"]["startIndex"],
            r["updateDimensionProperties"]["properties"]["pixelSize"],
        )
        for r in styled
        if "updateDimensionProperties" in r
    ]
    assert heights == [
        (6, 6 + 15 * 2)
    ]  # 300 characters over 1580px at 7px each: two lines; the one-line rows keep their default
    assert not [
        r
        for r in style_requests(7, kinds, 10, rows, {"Tabs": 7})[3 + len(COLUMN_WIDTHS) :]
        if "mergeCells" in r
    ]  # full width: no merge


def test_the_sources_carry_the_emoji_of_their_slack_messages(topic):
    rows = {r[0] for _name, _header, body in sections([topic])[3] for r in body}
    assert {
        "🦋 bluesky",
        "🐦 x",
        "📰 googlenews",
        "📰 bingnews",
        "🟠 hackernews",
        "🐘 mastodon",
        "📌 discourse",
        "📌 manual (platform)",
    } <= rows


def test_the_sources_turned_off_are_left_out_of_the_note(monkeypatch, topic):
    monkeypatch.setenv("SOURCES_OFF", "googlenews,bingnews")
    parts = sections([topic])
    rows = {r[0]: r for _name, _header, body in parts[3] for r in body}
    assert "📰 googlenews" not in rows
    assert "📰 bingnews" not in rows
    assert rows["🦋 bluesky"][1].startswith("Public search API")
    columns = {
        r[0]: r[1]
        for name, _header, body in parts[3]
        if name == "Columns of the mention tabs"
        for r in body
    }
    assert columns["Source"].startswith(
        "bluesky, hackernews, mastodon, discourse or x for the collectors."
    )


def test_or_lists_the_names():
    assert _or(["x"]) == "x"
    assert _or(["a", "b"]) == "a or b"
    assert _or(["a", "b", "c"]) == "a, b or c"
    assert _or([]) == ""


def test_colours_are_sheets_rgb_and_each_section_tints_its_band_header_and_labels():
    assert rgb("#FF0080") == {"red": 1, "green": 0, "blue": 128 / 255}
    assert section_format("section", "Rules")["backgroundColorStyle"] == {
        "rgbColor": rgb(SECTION_COLORS["Rules"][0])
    }
    assert section_format("header", "Rules")["backgroundColorStyle"] == {
        "rgbColor": rgb(SECTION_COLORS["Rules"][1])
    }
    assert section_format("label", "Rules")["backgroundColorStyle"] == {
        "rgbColor": rgb(SECTION_COLORS["Rules"][1])
    }
    assert (
        section_format("body", "Rules") == FORMATS["body"]
        and section_format("title") == FORMATS["title"]
    )
    assert section_format("section", "Unknown")["backgroundColorStyle"] == {
        "rgbColor": rgb("#2B3D4F")
    }
    dark, light = tab_palette(0)
    assert (
        dark == "#1E5AA8" and light == "#D6E1EF" and tab_palette(8) == tab_palette(0)
    )  # a light tint of the same colour, cycling


def test_style_requests_clean_the_slate_size_the_columns_hide_the_gridlines_then_style_each_span():
    kinds = [
        ("title", 0, 0, ""),
        ("intro", 1, 1, ""),
        ("notice", 2, 2, ""),
        ("section", 4, 4, "S"),
        ("header", 5, 5, "S"),
        ("body", 6, 8, "S"),
    ]
    requests = style_requests(7, kinds, 100, [["t"], ["i" * 150], ["n"]])
    whole = {
        "sheetId": 7,
        "startRowIndex": 0,
        "endRowIndex": 100,
        "startColumnIndex": 0,
        "endColumnIndex": 7,
    }
    assert requests[0] == {"unmergeCells": {"range": whole}}
    assert requests[1] == {
        "repeatCell": {
            "range": whole,
            "cell": {"userEnteredFormat": {}},
            "fields": "userEnteredFormat",
        }
    }
    assert requests[2]["updateSheetProperties"]["properties"]["gridProperties"] == {
        "hideGridlines": True
    }
    widths = [
        r["updateDimensionProperties"]["properties"]["pixelSize"]
        for r in requests
        if "updateDimensionProperties" in r
        and r["updateDimensionProperties"]["range"]["dimension"] == "COLUMNS"
    ]
    assert widths == list(COLUMN_WIDTHS)
    styled = requests[3 + len(COLUMN_WIDTHS) :]
    assert styled[0]["repeatCell"]["cell"]["userEnteredFormat"] == FORMATS["title"]
    assert styled[1] == {
        "mergeCells": {"range": {**whole, "endRowIndex": 1}, "mergeType": "MERGE_ALL"}
    }  # the title spans A:G
    assert styled[2]["updateDimensionProperties"]["properties"] == {
        "pixelSize": 34
    }  # a merged cell does not grow: the height is set
    assert styled[4]["mergeCells"]["range"] == {
        **whole,
        "startRowIndex": 1,
        "endRowIndex": 2,
        "endColumnIndex": 2,
    }  # the intro spans A:B
    assert styled[5]["updateDimensionProperties"]["properties"] == {
        "pixelSize": 8 + 18 * 3
    }  # 150 characters over 60 per line: three lines
    assert styled[6]["repeatCell"]["cell"]["userEnteredFormat"] == FORMATS["notice"]
    assert styled[7]["mergeCells"]["range"] == {
        **whole,
        "startRowIndex": 2,
        "endRowIndex": 3,
    }  # the notice spans A:G
    assert styled[8]["updateDimensionProperties"]["properties"] == {"pixelSize": 26}
    assert styled[9]["repeatCell"]["cell"]["userEnteredFormat"] == section_format("section", "S")
    assert styled[10]["repeatCell"]["cell"]["userEnteredFormat"] == section_format("header", "S")
    assert styled[11]["repeatCell"]["range"] == {**whole, "startRowIndex": 6, "endRowIndex": 9}
    assert styled[11]["repeatCell"]["cell"]["userEnteredFormat"] == FORMATS["body"]
    assert styled[12]["repeatCell"]["range"] == {
        **whole,
        "startRowIndex": 6,
        "endRowIndex": 9,
        "endColumnIndex": 1,
    }  # first column
    assert styled[12]["repeatCell"]["cell"]["userEnteredFormat"] == section_format("label", "S")
    assert styled[13]["repeatCell"]["range"] == {
        **whole,
        "startRowIndex": 7,
        "endRowIndex": 8,
        "startColumnIndex": 1,
    }  # the 2nd body row, B:G
    assert (
        styled[13]["repeatCell"]["fields"] == "userEnteredFormat.backgroundColorStyle"
    )  # only the shade: the borders and the text stay
    assert len(styled) == 14


def test_the_tabs_section_paints_each_name_with_the_tint_of_its_tab():
    kinds = [("section", 0, 0, "Tabs"), ("body", 1, 2, "Tabs")]
    styled = style_requests(7, kinds, 10)[3 + len(COLUMN_WIDTHS) :]
    tints = [
        r["repeatCell"]["cell"]["userEnteredFormat"]["backgroundColorStyle"]["rgbColor"]
        for r in styled
        if r["repeatCell"]["range"]
        == {
            "sheetId": 7,
            "startRowIndex": 1,
            "endRowIndex": 2,
            "startColumnIndex": 0,
            "endColumnIndex": 1,
        }
        or r["repeatCell"]["range"]
        == {
            "sheetId": 7,
            "startRowIndex": 2,
            "endRowIndex": 3,
            "startColumnIndex": 0,
            "endColumnIndex": 1,
        }
    ]
    assert tints == [rgb(tab_palette(0)[1]), rgb(tab_palette(1)[1])]


def test_judge_section_says_it_is_off_and_why(make_topic):
    t = make_topic()
    body = {p[0]: p for p in sections((t,))[3]}["Judge"][2]
    assert body[1] == ["Model", "Off: no Anthropic credential is set"]
    assert body[2] == ["mentions", "Off: ABOUT is not set"]
    t = make_topic(ABOUT="Acme, the cloud provider")
    body = {p[0]: p for p in sections((t,))[3]}["Judge"][2]
    assert body[2] == [
        "mentions",
        "Off: no Anthropic credential is set (ABOUT: Acme, the cloud provider)",
    ]
    assert "Dropped" not in [r[0] for r in {p[0]: p for p in sections((t,))[3]}["Tabs"][2]]


def test_judge_section_and_tabs_follow_the_configuration(monkeypatch, make_topic):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-x")
    t = make_topic(ABOUT="Acme, the cloud provider")
    title, intro, _, parts = sections((t,))
    parts = {p[0]: p for p in parts}
    assert parts["Judge"][2][1] == ["Model", "claude-opus-5-6"]
    assert parts["Judge"][2][2] == ["mentions", "Acme, the cloud provider"]
    assert [r[0] for r in parts["Tabs"][2]] == ["Overview", "Mentions", "Dropped", "State", "Log"]
    assert "a model (claude-opus-5-6) reads each new mention" in intro
