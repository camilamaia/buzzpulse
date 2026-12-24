"""The readers' note in the overview tab: what the spreadsheet is and how each source is read, from the configuration."""

from __future__ import annotations

from collections.abc import Sequence

from buzzpulse import judge
from buzzpulse.clock import zone
from buzzpulse.collectors import bingnews, discourse, googlenews, mastodon
from buzzpulse.delivery import SKIPPED
from buzzpulse.env import sources_off, tab_name
from buzzpulse.runlog import LOG_ROWS
from buzzpulse.sheets import Sheets, a1
from buzzpulse.sinks.slack_messages import OTHER_EMOJI, SOURCE_EMOJI, SOURCE_LABELS
from buzzpulse.style import rgb
from buzzpulse.topics import Topic

__all__ = [
    "COLUMN_WIDTHS",
    "FORMATS",
    "NOTES_LAST_COL",
    "NOTES_ROWS",
    "SECTION_COLORS",
    "TAB_COLORS",
    "Section",
    "Span",
    "notes",
    "rgb",
    "judged",
    "section_format",
    "sections",
    "spans",
    "style_requests",
    "tab_links",
    "tab_palette",
    "tab_requests",
    "write_notes",
]

NOTES_LAST_COL = "G"
NOTES_WIDTH = 7  # A:G
# the overview tab is written this tall, so a shorter note clears what an older one left
NOTES_ROWS = 100
COLUMN_WIDTHS = (190, 300, 280, 320, 200, 260, 220)  # pixels, A:G
TITLE_HEIGHT = 34  # pixels; a merged cell does not grow with its text, so the title, the intro and the notice get their height set
NOTICE_HEIGHT = 26
# the intro is merged over A:B only, a paragraph's width, so it reads without scrolling
INTRO_COLUMNS = 2
INTRO_CHARS_PER_LINE = 60  # fewer than fit in A:B at 11pt, so the row is never short of a line
INTRO_LINE_HEIGHT = 18
PX_PER_CHAR = 7  # a generous width of a 10pt character, so a merged row is never short of a line
BODY_LINE_HEIGHT = 15
BODY_PADDING = 6  # one line of 10pt is the 21px default row


# The look of the note: a title, an intro paragraph, a notice, and sections with a coloured band, a tinted header and bordered rows.
# Each section has a colour of its own, so the eye finds it by the band; the tabs get one each too, on the tab and in the Tabs section.
SECTION_COLORS: dict[
    str, tuple[str, str]
] = {  # the band, and the tint of the header and the first column
    "Tabs": ("#1E5AA8", "#DCE8F7"),
    "Topics": ("#0F766E", "#D6F0EC"),
    "Judge": ("#0E7490", "#D6EEF3"),
    "Sources": ("#6D3FA0", "#E9DFF5"),
    "Columns of the mention tabs": ("#2E7D32", "#DFF0E0"),
    "Columns of the Log tab": ("#2E7D32", "#DFF0E0"),
    "Columns of the State tab": ("#2E7D32", "#DFF0E0"),
    "Score": ("#B26A00", "#FBEBD0"),
    "Rules": ("#B3261E", "#F9DEDC"),
}
DEFAULT_COLORS = ("#2B3D4F", "#E5EAF2")  # a section not in SECTION_COLORS
TAB_COLORS = (
    "#1E5AA8",
    "#0F766E",
    "#6D3FA0",
    "#2E7D32",
    "#B26A00",
    "#B3261E",
    "#0E7490",
    "#7A5C00",
)  # cycled over the Tabs section
_GREY = rgb("#4C4C4C")
_ZEBRA = rgb("#F4F6F9")  # every other body row
_LINE = {"style": "SOLID", "width": 1, "colorStyle": {"rgbColor": rgb("#D8D8D8")}}
_BORDERS = {"top": _LINE, "bottom": _LINE, "left": _LINE, "right": _LINE}
_CELL = {"verticalAlignment": "TOP", "wrapStrategy": "WRAP"}
FORMATS = {
    "title": {**_CELL, "textFormat": {"bold": True, "fontSize": 16}},
    "intro": {**_CELL, "textFormat": {"fontSize": 11, "foregroundColorStyle": {"rgbColor": _GREY}}},
    "notice": {
        "verticalAlignment": "MIDDLE",
        "wrapStrategy": "WRAP",
        "backgroundColorStyle": {"rgbColor": rgb("#FFF3CD")},
        "textFormat": {
            "bold": True,
            "fontSize": 11,
            "foregroundColorStyle": {"rgbColor": rgb("#664D03")},
        },
    },
    "section": {
        "verticalAlignment": "MIDDLE",
        "wrapStrategy": "WRAP",
        "textFormat": {
            "bold": True,
            "fontSize": 12,
            "foregroundColorStyle": {"rgbColor": rgb("#FFFFFF")},
        },
    },
    "header": {**_CELL, "borders": _BORDERS, "textFormat": {"bold": True, "fontSize": 10}},
    "body": {**_CELL, "borders": _BORDERS, "textFormat": {"bold": False, "fontSize": 10}},
    "label": {
        **_CELL,
        "borders": _BORDERS,
        "textFormat": {"bold": True, "fontSize": 10},
    },  # the first column of a body row
}
Section = tuple[
    str, list[str] | None, list[list]
]  # title, header row (None when the rows are label/value pairs), rows


def section_format(kind: str, section: str = "") -> dict:
    """Return the format of a span: FORMATS[kind], with the section's colour on a band, a header or a label column."""
    dark, light = SECTION_COLORS.get(section, DEFAULT_COLORS)
    if kind == "section":
        return {**FORMATS[kind], "backgroundColorStyle": {"rgbColor": rgb(dark)}}
    if kind in ("header", "label"):
        return {**FORMATS[kind], "backgroundColorStyle": {"rgbColor": rgb(light)}}
    return FORMATS[kind]


def tab_palette(n: int) -> tuple[str, str]:
    """Return the colour of the n-th tab of the Tabs section: on the tab itself, and a tint of it behind the tab's name in the note."""
    dark = TAB_COLORS[n % len(TAB_COLORS)]
    c = rgb(dark)
    r, g, b = (round(255 - (255 - v * 255) * 0.18) for v in (c["red"], c["green"], c["blue"]))
    light = f"#{r:02X}{g:02X}{b:02X}"
    return dark, light


def _terms(*items: str) -> str:
    return ", ".join(items)


COLLECTORS = ("bluesky", "hackernews", "googlenews", "bingnews", "mastodon", "discourse", "x")


def _or(names: list[str]) -> str:
    """Names as a list: "a, b or c"."""
    return " or ".join(filter(None, [", ".join(names[:-1]), names[-1]])) if names else ""


def _badge(source: str) -> str:
    """Return a source's name behind the emoji its Slack messages carry, so the reader matches the two."""
    return f"{SOURCE_EMOJI.get(SOURCE_LABELS.get(source, ''), OTHER_EMOJI)} {source}"


def judged(topic: Topic) -> bool:
    """Whether the judge reads the topic's new mentions: a key is set and the topic says what it is about."""
    return judge.enabled() and bool(topic.about)


def sections(topics: Sequence[Topic]) -> tuple[str, str, str, list[Section]]:
    """Build the readers' note with its structure: the title, the intro, the notice, and the sections (title, header, rows).

    The facts (terms, patterns, editions, markets, instances, forums, the X queries)
    come from the configuration, so they follow it. Written every run.
    """
    z = zone()
    tabs = _terms(*(b.tab for b in topics))
    channels = sorted({b.slack_channel for b in topics if b.slack_channel})
    where = f"{_terms(*channels)} in Slack" if channels else "Slack"
    destinations = [b.slack_webhook or b.slack_channel_id for b in topics if b.slack]
    if len(destinations) != len(
        set(destinations)
    ):  # two topics share a channel: the messages say which topic
        where += ", each message starting with the topic's name"
    window = "Last 7 days, every run"
    title = f"How the {tabs} {'tabs are' if len(topics) > 1 else 'tab is'} built"
    intro = (
        "Every few minutes the monitor reads the sources below for each topic, adds the new mentions to the topic's tab, "
        f"refreshes the metrics of the last 7 days and posts the new ones to {where}. Accounts with 1000+ followers get "
        "their own message; the rest go grouped. Other things with the same name are left out by the exclusion patterns below"
        + (
            f", and a model ({judge.model()}) reads each new mention and leaves out the ones that are not about the topic; "
            "they go to the dropped tab with the reason."
            if any(judged(b) for b in topics)
            else "."
        )
    )
    notice = (
        "The monitor writes these tabs every few minutes. Sort and filter them as you like, and keep your notes "
        "from column P on; do not edit columns A:O, rows 1 and 2 or the tab names."
    )
    tabs_section: Section = (
        "Tabs",
        ["Tab", "What it holds"],
        [  # in the order the tabs are kept in the spreadsheet
            [
                tab_name("overview"),
                "This note: what runs, what each source keeps and what each column means. Rewritten every run",
            ],
            *[
                [
                    b.tab,
                    f"The mentions of {b.name}: {_terms(*b.terms)}. One row per mention, newest at the bottom"
                    + (
                        f"; the new ones go to {b.slack_channel} in Slack"
                        if b.slack_channel
                        else ""
                    ),
                ]
                for b in topics
            ],
            *[
                [
                    b.dropped_tab,
                    f"What the judge left out of {b.name}: mentions with the words but not about the topic, with the reason. "
                    "Not sent to Slack and not read again",
                ]
                for b in topics
                if judged(b)
            ],
            [
                tab_name("state"),
                "Where the X search continues from, per topic: the id of the last post read and the time of the last scan",
            ],
            [
                tab_name("log"),
                "One row per topic per run: when, how long, what the sources returned, what was new, dropped, refreshed "
                f"and sent to Slack, and any error. The newest {LOG_ROWS} rows are kept",
            ],
        ],
    )
    topics_section: Section = (
        "Topics",
        [
            "Topic",
            "Tab",
            "Search terms",
            "Mastodon hashtags",
            "Bluesky link domain",
            "X query",
            "Leaves out (regex)",
        ],
        [
            [
                b.name,
                b.tab,
                _terms(*b.terms),
                _terms(*("#" + t for t in b.mastodon)),
                b.bluesky_domain or "",
                b.x,
                b.exclude.pattern if b.exclude else "",
            ]
            for b in topics
        ],
    )
    judge_section: Section = (
        "Judge",
        None,
        [
            [
                "What it does",
                "A model reads each new mention, with what the topic is below, and leaves out the ones that are not about it: "
                "another company or product with the same name, the ordinary meaning of the word. They go to the topic's dropped tab "
                "with the reason, and are not read again. When in doubt it keeps the mention, and when a call fails the mentions "
                "are kept and the error goes to the Log",
            ],
            ["Model", judge.model() if judge.enabled() else "Off: no Anthropic credential is set"],
            *[
                [
                    b.name,
                    b.about
                    if judged(b)
                    else (
                        f"Off: no Anthropic credential is set (ABOUT: {b.about})"
                        if b.about
                        else "Off: ABOUT is not set"
                    ),
                ]
                for b in topics
            ],
        ],
    )
    off = sources_off()
    sources: Section = (
        "Sources",
        [
            "Source",
            "Where it looks",
            "Search terms",
            "Keeps only",
            "Followers column",
            "Likes / Reposts / Replies / Views",
            "Window",
        ],
        [
            [
                _badge("bluesky"),
                "Public search API of Bluesky, no login",
                "The topic's terms, plus posts that link to its domain",
                "Everything the search returns (the terms are exact). It matches the text, the links, the link card and the image alt texts, "
                "and the exclusions are checked on all of them",
                "Author's followers",
                "Likes, reposts + quotes, replies. Bluesky has no views",
                window,
            ],
            [
                _badge("hackernews"),
                "Algolia search of Hacker News, stories and comments",
                "The topic's terms",
                "Title, text or link must match the topic's pattern (the search also matches looser words)",
                "Author's karma",
                "Points as Likes, comment count as Replies",
                window,
            ],
            [
                _badge("googlenews"),
                f"Google News search RSS, {_terms(*(e[0] for e in googlenews.editions()))} editions",
                "The topic's terms",
                "Headline must match the topic's headline pattern (Google also matches looser words)",
                "None (the outlet goes in Author, its domain in Handle)",
                "None",
                window,
            ],
            [
                _badge("bingnews"),
                f"Bing News search RSS, {_terms(*bingnews.markets())} markets",
                "The topic's terms",
                "Headline matches the topic's headline pattern, or the snippet names the topic. The same article on Google and Bing is merged into one row",
                "None",
                "None",
                window,
            ],
            [
                _badge("mastodon"),
                f"Public hashtag timelines of {_terms(*mastodon.instances())} (no text search without login)",
                "The topic's hashtags",
                "Post names the topic or carries one of the hashtags",
                "Author's followers",
                "Favourites, boosts, replies. No views",
                window,
            ],
            [
                _badge("discourse"),
                f"Forum search of {_terms(*discourse.forums()) or 'no forum (DISCOURSE_FORUMS is empty)'}",
                "The topic's terms",
                "Post or thread title matches the topic's pattern",
                "Views of the thread (forums have no followers)",
                "Likes, thread replies",
                window,
            ],
            [
                _badge("x"),
                "X API v2 recent search, paid per post read",
                "The topic's X query",
                "What the query returns. X also matches the body of long Articles, so an Article can match on text that is not in the post",
                "Author's followers",
                "Likes, retweets, replies, impressions as Views. X posts are read once, so their metrics are as of collection time",
                "Only posts newer than the last one read, every run",
            ],
            [
                _badge("manual (platform)"),
                "Added by hand, with the platform in parentheses, for what the sources above miss (LinkedIn, Telegram, a forum)",
                "Whatever you found",
                "Chosen by hand",
                "What the platform shows, when available",
                "What the platform shows, when available",
                "Not refreshed and not sent to Slack: the monitor leaves rows without a Key alone",
            ],
        ],
    )
    # a source named in SOURCES_OFF is left out of the note
    sources = (sources[0], sources[1], [r for r in sources[2] if r[0].split(" ", 1)[1] not in off])
    collectors = [s for s in COLLECTORS if s not in off]
    columns: Section = (
        "Columns of the mention tabs",
        ["Column", "Meaning"],
        [
            [f"Found at ({z.label})", f"When the monitor first saw the mention, in {z.name}"],
            [f"Posted at ({z.label})", f"When it was published, in {z.name}"],
            [
                "Source",
                f"{_or(collectors)} for the collectors. "
                "manual (linkedin), manual (telegram), manual (x), manual (outlet) or manual (forum) for rows added by hand",
            ],
            ["Author", "Display name, or the outlet for news"],
            ["Handle", "Link to the author's profile, or to the outlet's site"],
            [
                "Followers",
                "The author's reach on that source: followers, karma on Hacker News, thread views on Discourse. Empty for news",
            ],
            ["Likes, Reposts, Replies, Views", "Engagement at the last refresh"],
            [
                "Score",
                "Reach and engagement in one number, decaying with age. Sort by it to find what matters first",
            ],
            ["Text", "The post, or the headline for news"],
            [
                "URL",
                "Link to the post or article (for Google News, the article's own link once it was sent to Slack)",
            ],
            [
                "Key",
                "How the monitor recognizes the mention across runs: the link the source gave. Hidden; do not edit",
            ],
            [
                f"Slack sent ({z.label})",
                "When the mention went to Slack. Empty: still to send, so clearing it sends the mention again. "
                f"'{SKIPPED}' when it was left out on purpose. Hidden",
            ],
        ],
    )
    log_columns: Section = (
        "Columns of the Log tab",
        ["Column", "Meaning"],
        [
            [f"Run at ({z.label})", f"When the topic's run ended, in {z.name}"],
            ["Topic", "The topic the row is about: one row per topic per run"],
            ["Seconds", "How long the topic's run took"],
            [
                "Found",
                "Mentions the sources returned in that run, before the ones already in the tab are set aside",
            ],
            ["New", "Rows added to the topic's tab in that run"],
            ["Dropped", "New mentions the judge left out in that run, written to the dropped tab"],
            ["Refreshed", "Rows from the last 7 days whose metrics were updated"],
            ["Rows", "Rows in the topic's tab after the run"],
            ["Slack sent", "Mentions posted to Slack in that run"],
            [
                "Per source",
                "Rows per source in the last 7 days, the same count as row 1 of the topic's tab",
            ],
            [
                "Errors",
                "What failed in that run, if anything. Empty means a clean run; a source that failed is retried on the next run",
            ],
        ],
    )
    state_columns: Section = (
        "Columns of the State tab",
        ["Column", "Meaning"],
        [
            [
                "Key",
                "What is remembered, per topic: x_since_id/<topic> is the id of the newest X post read, so the next run reads only what came "
                "after it; x_scanned_at/<topic> is when X was last searched, the starting point when there is no id yet",
            ],
            [
                "Value",
                "The id or the time. Clearing a topic's x_since_id makes the next run search X again from x_scanned_at, 7 days back at most "
                "(every post read is paid)",
            ],
            [f"Updated at ({z.label})", f"When the value last changed, in {z.name}"],
        ],
    )
    score: Section = (
        "Score",
        None,
        [
            [
                "Formula",
                "log10(followers + 1) x 1.5 + log10(likes + 2 x replies + 3 x reposts + views / 100 + 1) - days since posted / 7",
            ],
            [
                "Reading it",
                "A 10k-follower account with no engagement scores about 6. Each 10x in followers adds 1.5, each 10x in engagement adds 1, "
                "and a week of age takes 1 away",
            ],
            ["Column K", "A single formula in K3 fills the whole column. Do not type in column K"],
        ],
    )
    rules: Section = (
        "Rules",
        None,
        [
            [
                "Sorting and notes",
                "Rows may be sorted, filtered or moved: the monitor finds each mention by its Key, wherever the row is. "
                "Columns from P on are never touched, so notes, owners and statuses go there",
            ],
            [
                "Editing a row",
                "Columns F:L of a row the monitor knows are rewritten while its post is within the last 7 days, so an edit "
                "there does not last. A deleted row comes back on the next run and is sent to Slack again; to keep a mention "
                "out for good, move its row to the dropped tab. A renamed tab is recreated empty, and everything is sent again",
            ],
            [
                "What the monitor writes",
                f"Columns A:O of {tabs}, the dropped tabs, and the {tab_name('overview')}, {tab_name('log')} and {tab_name('state')} tabs",
            ],
            ["Row 1", "The time of the last run and the count per source for the last 7 days"],
            [
                "Not covered",
                "Reddit (new API apps are blocked), LinkedIn and Telegram (no public search). Mentions there are added by hand as manual rows",
            ],
        ],
    )
    return (
        title,
        intro,
        notice,
        [
            tabs_section,
            topics_section,
            judge_section,
            sources,
            columns,
            log_columns,
            state_columns,
            score,
            rules,
        ],
    )


def notes(topics: Sequence[Topic]) -> list[list]:
    """Lay out the readers' note as the rows of the overview tab: the title, the intro, the notice, and each section after a blank row."""
    title, intro, notice, parts = sections(topics)
    rows: list[list] = [[title], [intro], [notice]]
    for name, header, body in parts:
        rows += [[], [name]]
        if header:
            rows.append(list(header))
        rows += [list(r) for r in body]
    return rows


Span = tuple[
    str, int, int, str
]  # kind, first row, last row (zero-based), the section's title ("" above the sections)


def spans(topics: Sequence[Topic]) -> list[Span]:
    """Where each kind of row of notes() lands: title, intro, notice, then per section its band, its header and its body."""
    _, _, _, parts = sections(topics)
    out: list[Span] = [("title", 0, 0, ""), ("intro", 1, 1, ""), ("notice", 2, 2, "")]
    n = 3
    for name, header, body in parts:
        n += 1  # the blank row
        out.append(("section", n, n, name))
        n += 1
        if header:
            out.append(("header", n, n, name))
            n += 1
        if body:
            out.append(("body", n, n + len(body) - 1, name))
            n += len(body)
    return out


def section_widths(topics: Sequence[Topic]) -> dict[str, int]:
    """How many columns each section uses: a narrower one has its last column merged to the right edge, for a comfortable read."""
    return {
        name: max(len(r) for r in [header or [], *body])
        for name, header, body in sections(topics)[3]
    }


def lines_of(row: list, widths_px: Sequence[int]) -> int:
    """How many lines the tallest cell of a row takes, each cell given its width in pixels, at PX_PER_CHAR."""
    return (
        max(
            (
                -(-len(str(text)) // max(1, px // PX_PER_CHAR))
                for text, px in zip(row, widths_px, strict=False)
            ),
            default=1,
        )
        or 1
    )


def style_requests(
    sheet_id: int,
    kinds: list[Span],
    height: int,
    rows: Sequence[list] = (),
    widths: dict[str, int] | None = None,
) -> list[dict]:
    """Build the batchUpdate requests that give the note its look: a clean slate, the column widths, no gridlines, then each span.

    `rows` are the note's rows and `widths` the columns each section uses: a merged cell does not grow with its text,
    so the intro and every row whose last column is merged to the edge get the height of their lines.
    """
    widths = widths or {}

    def rows_px(first: int, last: int, px: int) -> dict:
        return {
            "updateDimensionProperties": {
                "range": {
                    "sheetId": sheet_id,
                    "dimension": "ROWS",
                    "startIndex": first,
                    "endIndex": last + 1,
                },
                "properties": {"pixelSize": px},
                "fields": "pixelSize",
            }
        }

    def grid(first: int, last: int, cols: int = NOTES_WIDTH, start: int = 0) -> dict:
        return {
            "sheetId": sheet_id,
            "startRowIndex": first,
            "endRowIndex": last + 1,
            "startColumnIndex": start,
            "endColumnIndex": cols,
        }

    def cells(rng: dict, fmt: dict) -> dict:
        return {
            "repeatCell": {
                "range": rng,
                "cell": {"userEnteredFormat": fmt},
                "fields": "userEnteredFormat",
            }
        }

    whole = grid(0, height - 1)
    requests: list[dict] = [
        {"unmergeCells": {"range": whole}},
        cells(whole, {}),  # an older note's look goes, wherever its rows were
        {
            "updateSheetProperties": {
                "properties": {"sheetId": sheet_id, "gridProperties": {"hideGridlines": True}},
                "fields": "gridProperties.hideGridlines",
            }
        },
        *[
            {
                "updateDimensionProperties": {
                    "range": {
                        "sheetId": sheet_id,
                        "dimension": "COLUMNS",
                        "startIndex": i,
                        "endIndex": i + 1,
                    },
                    "properties": {"pixelSize": px},
                    "fields": "pixelSize",
                }
            }
            for i, px in enumerate(COLUMN_WIDTHS)
        ],
    ]
    for kind, first, last, section in kinds:
        requests.append(cells(grid(first, last), section_format(kind, section)))
        if kind == "title":
            requests += [
                {"mergeCells": {"range": grid(first, last), "mergeType": "MERGE_ALL"}},
                rows_px(first, last, TITLE_HEIGHT),
            ]
        elif kind == "intro":
            lines = max(1, -(-len(str(rows[first][0]) if rows else 0) // INTRO_CHARS_PER_LINE))
            requests += [
                {
                    "mergeCells": {
                        "range": grid(first, last, INTRO_COLUMNS),
                        "mergeType": "MERGE_ALL",
                    }
                },
                rows_px(first, last, 8 + INTRO_LINE_HEIGHT * lines),
            ]
        elif kind == "notice":
            requests += [
                {"mergeCells": {"range": grid(first, last), "mergeType": "MERGE_ALL"}},
                rows_px(first, last, NOTICE_HEIGHT),
            ]
        elif kind == "body":
            requests.append(cells(grid(first, last, 1), section_format("label", section)))
        if (
            kind in ("header", "body") and 1 < widths.get(section, NOTES_WIDTH) < NOTES_WIDTH
        ):  # the last column reaches the edge
            w = widths[section]
            merged = [*COLUMN_WIDTHS[: w - 1], sum(COLUMN_WIDTHS[w - 1 :])]
            for n in range(first, last + 1):
                requests.append(
                    {"mergeCells": {"range": grid(n, n, start=w - 1), "mergeType": "MERGE_ALL"}}
                )
                lines = lines_of(rows[n], merged) if n < len(rows) else 1
                if lines > 1:
                    requests.append(rows_px(n, n, BODY_PADDING + BODY_LINE_HEIGHT * lines))
        if kind == "body":
            if section == "Tabs":  # each tab's name on a tint of the tab's own colour
                for i, n in enumerate(range(first, last + 1)):
                    requests.append(
                        cells(
                            grid(n, n, 1),
                            {
                                **section_format("label", section),
                                "backgroundColorStyle": {"rgbColor": rgb(tab_palette(i)[1])},
                            },
                        )
                    )
            for n in range(first + 1, last + 1, 2):  # every other row, past the first column
                requests.append(
                    {
                        "repeatCell": {
                            "range": grid(n, n, start=1),
                            "cell": {
                                "userEnteredFormat": {"backgroundColorStyle": {"rgbColor": _ZEBRA}}
                            },
                            "fields": "userEnteredFormat.backgroundColorStyle",
                        }
                    }
                )
    return requests


def tab_requests(sheet: Sheets, rows: list[list], kinds: list[Span]) -> list[dict]:
    """Build the requests that put the tabs in the order of the Tabs section and paint each with its colour, the one behind its name in the note.

    The index of each tab is set in turn, so a tab already in place stays and the others move up to their place; a tab the
    monitor does not know keeps its place after them.
    """
    existing = sheet.tabs()
    out: list[dict] = []
    for kind, first, last, section in kinds:
        if kind != "body" or section != "Tabs":
            continue
        for i, n in enumerate(range(first, last + 1)):
            name = rows[n][0]
            if name in existing:
                out.append(
                    {
                        "updateSheetProperties": {
                            "properties": {
                                "sheetId": existing[name]["id"],
                                "index": len(out),
                                "tabColorStyle": {"rgbColor": rgb(tab_palette(i)[0])},
                            },
                            "fields": "index,tabColorStyle",
                        }
                    }
                )
    return out


def write_notes(sheet: Sheets, topics: Sequence[Topic]) -> None:
    """Write the readers' note to the overview tab, NOTES_ROWS tall so an older, longer note is cleared, and give it its look."""
    tab = tab_name("overview")
    sheet.ensure_tab(tab)
    rows = notes(topics)
    width = max(len(row) for row in rows)
    height = max(len(rows), NOTES_ROWS)
    padded = [row + [""] * (width - len(row)) for row in rows] + [[""] * width] * (
        height - len(rows)
    )
    sheet.ensure_rows(tab, height)
    sheet.write(a1(tab, f"A1:{NOTES_LAST_COL}{height}"), padded)
    kinds = spans(topics)
    sheet.write_many(tab_links(sheet, tab, rows, kinds), formulas=True)
    sheet.batch_update(
        style_requests(sheet.tabs()[tab]["id"], kinds, height, rows, section_widths(topics))
        + tab_requests(sheet, rows, kinds)
    )


def tab_links(
    sheet: Sheets, tab: str, rows: list[list], kinds: list[Span]
) -> list[tuple[str, list[list]]]:
    """Build the HYPERLINK formulas that turn the names in the Tabs section into links to the tabs that exist (the State tab may not yet)."""
    sep, _ = sheet.formula_separators()
    existing = sheet.tabs()
    out: list[tuple[str, list[list]]] = []
    for kind, first, last, section in kinds:
        if kind != "body" or section != "Tabs":
            continue
        for n in range(first, last + 1):
            name = rows[n][0]
            if name in existing:
                quoted = name.replace('"', '""')
                out.append(
                    (
                        a1(tab, f"A{n + 1}"),
                        [[f'=HYPERLINK("#gid={existing[name]["id"]}"{sep}"{quoted}")']],
                    )
                )
    return out
