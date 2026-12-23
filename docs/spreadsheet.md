# The spreadsheet

The monitor writes the spreadsheet as a Google service account, and the spreadsheet
holds everything the monitor remembers.

## Setup

1. Create an empty spreadsheet in Google Sheets; the monitor creates the tabs. Put
   the id from its URL in `SPREADSHEET_ID`.
2. In [Google Cloud](https://console.cloud.google.com/), create a project (or use
   one), enable the **Google Sheets API**, and under *IAM & Admin > Service Accounts*
   create a service account with no roles. Open it, *Keys > Add key > JSON*: the
   downloaded file is the key. Point `GOOGLE_SERVICE_ACCOUNT_FILE` at it (or put its
   content in `GOOGLE_SERVICE_ACCOUNT_JSON`). The key is a secret: keep it out of the
   repository.
3. Share the spreadsheet with the service account's e-mail (`client_email` in the
   key) as editor.

## Tabs

| Tab | Contents |
| --- | --- |
| one per topic (`SHEET_TAB`) | Row 1 the caption with the time of the last run and the count per source, row 2 the header, from row 3 one row per mention. Columns A:M are for the readers: when it was found and posted, source, author, handle (a link to the profile, or to the outlet's site), followers, likes, reposts, replies, views, score, text and URL. Column N is the mention's key (the link the source gave) and column O when it was sent to Slack, both hidden. |
| one per topic (`SHEET_DROPPED_TAB`) | What [the judge](configuration.md#the-judge) left out: when it was found and posted, source, author, handle, text, URL, the key (hidden) and the reason. Created on the first drop. The monitor reads the keys so a dropped mention is not read again. |
| `Overview` | A note for the readers (`notes()` in `overview.py`): what runs when, the topics and their terms, what each source searches and keeps, what each column means, the score and the rules. The facts come from the configuration; it is written every run. |
| `Log` | One row per topic per run: when, how long, what the sources returned, what was new, refreshed and sent to Slack, and any error. The newest 3000 rows are kept. |
| `State` | The X cursor per topic (`since_id` and the time of the last scan). Created only when X is on. |

Every tab gets its look when the monitor creates it (`style.py`): the header dark and
frozen, the columns sized, the rows banded, dates and numbers formatted, a filter on the
header; the mention tabs also shade the score and hide columns N and O. The overview tab
is restyled every run with the note. `--style-tabs` applies the look again to the tabs
that exist, which also drops any banding or conditional format added by hand.

## Rules of the data tabs

Also in the note:

- Rows may be sorted, filtered or moved: the monitor reads the tab before writing and
  finds each mention by its key. A deleted row comes back on the next run while its
  post is within the window.
- An empty column O means still to send, so clearing it sends the mention again;
  `skipped` means it was left out on purpose.
- Rows without a key are not the monitor's. Add mentions by hand that way (LinkedIn,
  Telegram, posts the feeds missed) with the platform in the Source column, as in
  `manual (linkedin)`: they are kept, never refreshed and never sent to Slack.
- Column K is one formula in K3 that fills the whole column; do not type in it. The
  monitor writes it every run.
- Everything else, other columns and other tabs, is left alone.

## How values are written

Values reach the spreadsheet as `RAW`, so a post that starts with `=` is text, not a
formula. The only formulas are the ones the monitor builds: the score in K3 (the
formula is in [Sources](sources.md#normalized-record)) and the profile link in the
Handle column. They are written with the separators of the spreadsheet's locale (`;`
and `1,5` in `pt_BR`, `,` and `1.5` in `en_US`), which the monitor reads from the
spreadsheet's properties. The Google Sheets API allows 60 writes per minute per user; a
run makes about six per topic.
