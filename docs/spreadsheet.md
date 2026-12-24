# The spreadsheet

The monitor writes the spreadsheet as a Google service account, and the spreadsheet
holds everything the monitor remembers: the mentions, what was sent to Slack, what the
judge left out, the X cursor and a log of every run. Nothing lives on disk, so the same
checkout runs on a laptop today and in a GitHub Actions job tomorrow and finds the same
memory.

Two kinds of tabs live in it. The readers use the mention tabs (one per topic) and the
`Overview`; the monitor keeps the dropped tabs, the `Log` and the `State` for itself.
The mention tabs are both: readers sort and filter them, and the monitor reads them back
to know what it already saw and what it already sent.

```mermaid
flowchart LR
    B((buzzpulse))
    subgraph readers ["For the readers"]
        O["Overview<br/>the readers' note"]
        M1["Acme mentions"]
        M2["Globex mentions"]
    end
    subgraph memory ["The monitor's memory"]
        D1["Acme dropped"]
        D2["Globex dropped"]
        S["State<br/>the X cursor"]
        L["Log<br/>one row per topic per run"]
    end
    B -->|"rewritten every run"| O
    B -->|"appended, metrics refreshed, read back"| M1
    B -->|"appended, metrics refreshed, read back"| M2
    B -->|"appended, keys read back"| D1
    B -->|"appended, keys read back"| D2
    B -->|"read, moved"| S
    B -->|"appended"| L
```

The names come from the configuration. With one topic the tabs are `Mentions` and
`Dropped`; with several, `<Name> mentions` and `<Name> dropped`, the name capitalized
(`Acme mentions`). The other three are shared by every topic.

| Tab | Variable | Default | Created |
| --- | --- | --- | --- |
| mentions of a topic | `SHEET_TAB`, or `TOPIC_<NAME>_SHEET_TAB` | `Mentions`, or `<Name> mentions` | on the first run |
| what the judge dropped | `SHEET_DROPPED_TAB`, or `TOPIC_<NAME>_SHEET_DROPPED_TAB` | `Dropped`, or `<Name> dropped` | on the first drop, so only with [the judge](configuration.md#the-judge) on |
| the readers' note | `SHEET_OVERVIEW_TAB` | `Overview` | at the end of the first run |
| the run log | `SHEET_LOG_TAB` | `Log` | on the first run |
| the X cursor | `SHEET_STATE_TAB` | `State` | at the first X query, so only with `X_BEARER_TOKEN` set |

The monitor touches only the tabs it names. The empty tab Google creates with the
spreadsheet (`Sheet1`) stays until you delete it, and a tab you add stays where it is,
after the monitor's.

## Setup

1. Create an empty spreadsheet in Google Sheets; the monitor creates the tabs. Put
   the id from its URL (`docs.google.com/spreadsheets/d/<id>/edit`) in
   `SPREADSHEET_ID`.
2. In [Google Cloud](https://console.cloud.google.com/), create a project (or use
   one), enable the **Google Sheets API**, and under *IAM & Admin > Service Accounts*
   create a service account with no roles. Open it, *Keys > Add key > JSON*: the
   downloaded file is the key. Point `GOOGLE_SERVICE_ACCOUNT_FILE` at it (or put its
   content in `GOOGLE_SERVICE_ACCOUNT_JSON`, which is what a CI secret holds). The key
   is a secret: keep it out of the repository.
3. Share the spreadsheet with the service account's e-mail (`client_email` in the
   key) as editor.

The spreadsheet's locale (*File > Settings*) decides how the monitor writes its
formulas, see [How values are written](#how-values-are-written). Set it before the
first run and leave it.

## The first run

`uv run buzzpulse --once` with the spreadsheet configured does this, in order:

1. Lists the tabs and reads the locale.
2. For each topic: creates the mention tab with its look, writes the caption in row 1,
   the header in row 2 and one row per mention from row 3, then the formulas. If the
   judge dropped mentions, creates the dropped tab and writes them. If X is on,
   creates the `State` tab and writes the cursor. Sends the new rows to Slack and
   records the time in column O. Appends one row to the `Log`, creating it.
3. At the end, writes the `Overview`, puts the tabs in order (`Overview`, the mention
   tabs, the dropped tabs, `State`, `Log`) and gives each a colour.

The link from a mention tab to the `Overview` (cell L1) appears from the second run on,
because the `Overview` does not exist yet when the first run writes the tabs.

A first run after a pause finds days of mentions that were never sent: see
[Running](running.md#what-a-run-does) for `--slack-since` and `--mark-slack-sent`.

## A mention's path through a run

Each run, each collector returns what it finds for the last 7 days (`--days`). The
spreadsheet decides what happens to each mention:

```mermaid
flowchart TD
    C["The collectors return the mentions<br/>of the last 7 days"] --> E{"Matches the topic's<br/>EXCLUDE regex?"}
    E -->|yes| OUT1["Left out, written nowhere"]
    E -->|no| K{"Key in the<br/>dropped tab?"}
    K -->|yes| OUT2["Left out: dropped on an earlier run"]
    K -->|no| T{"Key in the<br/>mention tab?"}
    T -->|"yes, and the source is X"| KEEP["Row kept as it is<br/>(X posts are read once)"]
    T -->|"yes"| R["Metrics refreshed in place<br/>(columns F:L)"]
    T -->|no| J{"Judge on, and the<br/>topic has an ABOUT?"}
    J -->|"not about the topic"| D["New row in the dropped tab,<br/>with the reason"]
    J -->|"about the topic, or judge off"| N["New row at the end<br/>of the mention tab"]
    N --> SL{"Column O empty?"}
    R --> SL
    SL -->|yes| SEND["Sent to Slack;<br/>O gets the time"]
    SL -->|no| DONE["Nothing more"]
```

The key is the link the source gave (column N), so a mention is the same mention across
runs even when its text or metrics change. Three more rules decide what is new:

- The same post returned by two queries (two terms, two editions) is one mention.
- The same news on Google News and Bing News is one row: titles are compared with
  only letters and digits, and the first to arrive stays.
- A row without a key is not the monitor's and is never matched: see
  [Rows added by hand](#rows-added-by-hand).

## The mention tabs

Row 1 is the caption, row 2 the header, and from row 3 one row per mention, newest at
the bottom. Both top rows are frozen.

The caption in A1 says when the monitor last ran and what the tab holds:

```
Last run: 2026-12-24 10:07 BRT · 212 mentions (3 new this run) · last 7 days per source: bluesky 41 · googlenews 12 · hackernews 7 · x 58
```

The count per source is of the rows posted within the window, the same number the
`Log` keeps in *Per source*. L1, in the same row, links to the `Overview`.

### Columns

Columns A:M are for the readers; N and O are the monitor's and hidden.

| Column | Header | What it holds | Written |
| --- | --- | --- | --- |
| A | Found at (tz) | When the monitor first saw the mention. | once |
| B | Posted at (tz) | When it was published. | once |
| C | Source | `bluesky`, `hackernews`, `googlenews`, `bingnews`, `mastodon`, `discourse` or `x`; `manual (platform)` for a row added by hand. | once |
| D | Author | Display name, or the outlet for news. | once |
| E | Handle | A link to the author's profile or the outlet's site, as a `HYPERLINK` formula; plain text when there is nowhere to link. | once |
| F | Followers | The author's reach on that source: followers; karma on Hacker News; views of the thread on Discourse. Empty for news. | refreshed |
| G, H, I, J | Likes, Reposts, Replies, Views | Engagement, with the names each source gives them (points, boosts, favourites, impressions). Empty when the source has no such count. | refreshed |
| K | Score | One formula in K3 fills the whole column. | every run |
| L | Text | The post, or the headline for news, up to 300 characters on one line. | refreshed |
| M | URL | Link to the post or article. For Google News, the feed's redirect link, replaced by the article's own link once the mention is sent to Slack. | once, or at sending |
| N | Key | How the monitor recognizes the mention across runs: the link the source gave. Hidden. | once |
| O | Slack sent (tz) | When the mention went to Slack. Empty: still to send. `skipped`: left out on purpose. Hidden. | at sending |

*Refreshed* means rewritten on every run while the post is within the window and the
collector returns it again, except for X, whose posts are read once (every read is
paid), so their metrics are as of collection time. The header carries the label of
`TIMEZONE` (`BRT`, `UTC`), and every time is written in that zone: see
[Times](#times-and-the-time-zone).

Where the Handle links to, by source:

| Source | Link |
| --- | --- |
| x | `https://x.com/<handle>` |
| bluesky | `https://bsky.app/profile/<handle>` |
| hackernews | `https://news.ycombinator.com/user?id=<handle>` |
| mastodon | `https://<instance>/@<user>`, from the handle `@user@instance` |
| discourse | `https://<forum>/u/<user>`, from the handle `user@forum` |
| googlenews, bingnews | `https://<domain>`, the outlet's site |

### The score

Column K puts reach and engagement in one number that decays with age, so sorting by
it brings up what matters now:

```
log10(followers + 1) * 1.5 + log10(likes + 2 * replies + 3 * reposts + views / 100 + 1) - days since posted / 7
```

A 10k-follower account with no engagement scores about 6. Each 10x in followers adds
1.5, each 10x in engagement adds 1, and a week of age takes 1 away. The spreadsheet
computes it, not the monitor: K3 holds one `ARRAYFORMULA` over the whole column, with
`NOW()` for the age, so the scores drop as the posts get older. The monitor rewrites K3
on every run, because the column dies if K3 is cleared, and never writes K4 and down.
Do not type in column K. The same formula, as the code computes it for `--dry-run`, is
in [Sources](sources.md#normalized-record).

### What the monitor changes, and what it leaves alone

Every run rewrites the caption and K3 and, for the rows it recognizes by their key,
columns F:L when a metric changed. New rows go after the last filled row. Everything
else is left alone, which is what makes the tab safe to work in:

- **Sort, filter and move rows.** The monitor reads the whole tab before writing and
  finds each mention by its key, wherever the row is. Sorting by score is the usual
  way to read it.
- **Write in other columns.** Column P and beyond are never touched: a note, a status,
  an owner. They stay with the row when you sort.
- **Do not delete rows 1 and 2.** The monitor expects the header in row 2; when it is
  not there it writes it again, over whatever is in that row.
- **A deleted row comes back** on the next run while its post is within the window, as
  a new row, and it is sent to Slack again, because the record of the sending was in
  the row. To keep a mention out for good, move its row to the dropped tab instead:
  see [The dropped tabs as a blocklist](#the-dropped-tabs-as-a-blocklist).
- **An emptied key turns the row into a manual row**: kept, never refreshed, never
  sent, and the mention comes back as a new row next to it. Do not edit column N.
- **A renamed tab is recreated** empty under the configured name on the next run, and
  everything is sent to Slack again. To rename a tab, set `SHEET_TAB` (or
  `TOPIC_<NAME>_SHEET_TAB`) to the new name as well.

Column O is the memory of what went to Slack. Its states:

```mermaid
stateDiagram-v2
    direction LR
    empty: empty (still to send)
    sent: the time it was sent
    skipped: skipped
    [*] --> empty: the row is written
    empty --> sent: the message went out
    empty --> skipped: older than the slack-since time,<br/>or mark-slack-sent
    sent --> empty: cleared by hand
    skipped --> empty: cleared by hand
```

Clearing O sends the mention again on the next run, which is how to resend one.
`skipped` is written by `--slack-since` (posts earlier than the time given) and by
`--mark-slack-sent` (everything still to send), both in [Running](running.md).

### Rows added by hand

A row without a key is yours. Add the mentions the sources cannot reach (LinkedIn,
Telegram, a post the feeds missed) with the platform in the Source column, as in
`manual (linkedin)`, and fill what you know: author, text, URL, followers, likes. The
score formula covers them too. They are kept, never refreshed and never sent to Slack,
and the `Overview` lists `manual (platform)` as one of the sources.

## The dropped tabs

[The judge](configuration.md#the-judge) is the model that reads each new mention of a
topic that has an `ABOUT` and says whether it is about the topic or only uses the
word. What it leaves out goes to the topic's dropped tab with the reason, and nowhere
else: not to the mention tab, not to Slack.

The tab exists only when the judge is on and has dropped something; it is created on
the first drop, with the header in row 1 and the rows from row 2, appended after the
last filled row. There is no caption.

| Column | Header | What it holds |
| --- | --- | --- |
| A | Found at (tz) | When the monitor saw the mention. |
| B | Posted at (tz) | When it was published. |
| C | Source | As in the mention tab. |
| D | Author | Display name, or the outlet. |
| E | Handle | Plain text, no link. |
| F | Text | Up to 300 characters on one line. |
| G | URL | Link to the post or article. |
| H | Key | The link the source gave, the same key the mention tab uses. Hidden. |
| I | Reason | The judge's reason, in a few words: `Acme Corporation of the cartoons`, `laptop model, not the company`. |

The tab serves two purposes:

- **Memory.** Every run reads column H before merging and sets those keys aside, so a
  dropped mention is not judged again (each call costs) and never reaches the tab or
  Slack while the post is within the window. The keys are read even when the judge
  is off, so turning the judge off does not bring back what it dropped.
- **Audit.** A real mention dropped by mistake is the cost to watch, so check the tab
  now and then, sorted by Reason. The judge is told to keep a mention when the text
  alone cannot tell, so the tab should hold clear cases: the other company, the
  ordinary meaning of the word, a place, a model number. A doubtful reason means
  `ABOUT` should say more about what the topic is and is not.

### Rescuing a mention dropped by mistake

Move the row to the mention tab, key included, so the monitor takes it as a mention it
already knows:

1. In the dropped tab, cut the row.
2. In the mention tab, paste it into an empty row at the end, column by column:
   A:E stay in A:E, Text (F) goes to L, URL (G) to M and Key (H) to N. Leave F:K and
   O empty.
3. Delete the row from the dropped tab, so the key is not set aside any more.

On the next run the monitor recognizes the key, refreshes the metrics (unless the
source is X) and, since column O is empty, sends the mention to Slack. Fix the cause
too: add to `ABOUT` what made the judge hesitate.

Deleting the row from the dropped tab without moving it also works while the post is
within the window: the mention comes back as new and is judged again. With the same
`ABOUT` it will most likely be dropped again, so change `ABOUT` first.

### The dropped tabs as a blocklist

The monitor only reads column H, so a row you add keeps a mention out for good, judge
or no judge. Move the row from the mention tab the other way round (A:E to A:E, L to
F, M to G, N to H) and write your reason in I, as in `removed by hand`. Copy the whole
row, not only the key: the monitor appends after the last filled cell of column A, and
a row with an empty A would be written over. When there is no dropped tab yet, create
it with the configured name and write the header above in row 1.

## The Overview tab

The readers' note: what runs when, the topics and their terms, what each source
searches and keeps, what each column means, the score and the rules. The facts come
from the configuration (`.env`, or the Actions variables), so the note follows it: to
change what it says, change the configuration, not the cells. It is rewritten at the
end of every run and by `--style-tabs`, 100 rows tall so that a shorter note clears
what a longer one left, over columns A:G, without gridlines.

| Section | What it says |
| --- | --- |
| title, intro and notice | What the spreadsheet is, where the new mentions go in Slack, and a yellow notice saying what is safe to do in the tabs (sort, filter, notes from column P on) and what is not (columns A:O, rows 1 and 2, the tab names). |
| Tabs | Every tab, in the order they are kept, with what it holds. Each name links to its tab and sits on a tint of the tab's own colour. The dropped tab of a topic is listed only when the judge reads that topic. |
| Topics | Per topic: tab, search terms, Mastodon hashtags, Bluesky link domain, X query, exclusion regex. |
| Judge | What the judge does, the model, and each topic's `ABOUT` (or why the judge is off for it). |
| Sources | Per source: where it looks, the terms, what it keeps, what fills Followers and the engagement columns, the window. A source in `SOURCES_OFF` is left out. The last row is `manual (platform)`. |
| Columns of the mention tabs, of the Log tab, of the State tab | What each column means. |
| Score | The formula, how to read it, the K3 rule. |
| Rules | Sorting and notes, what happens to an edited, deleted or renamed row or tab, what the monitor writes, row 1, what is not covered (Reddit, LinkedIn, Telegram). |

Writing the note also puts the tabs in order (`Overview`, the mention tabs, the dropped
tabs of the judged topics, `State`, `Log`), gives each a colour, the one behind its name
in the Tabs section, and leaves any other tab after them.

## The Log tab

One row per topic per run, appended at the end, also when the run failed. The header is
in row 1. The newest 3000 rows are kept: past that, the oldest are deleted before the
new row is written. `--dry-run` writes nothing here.

| Column | What it holds |
| --- | --- |
| Run at (tz) | When the topic's run ended. |
| Topic | The topic the row is about. |
| Seconds | How long the topic's run took, collectors and judge included. |
| Found | Mentions the sources returned, before the ones already in the tab are set aside. |
| New | Rows added to the mention tab. |
| Dropped | New mentions the judge left out, written to the dropped tab. `0` when the judge is off. |
| Refreshed | Rows whose metrics were rewritten. |
| Rows | Rows in the mention tab after the run, manual rows included. |
| Slack sent | Mentions posted to Slack in that run. |
| Per source | Rows per source within the window, the same count as the caption. |
| Errors | What failed, `source: message` joined by `; `, up to 2000 characters. Empty is a clean run. |

A `Log` tab written before the *Dropped* column existed needs it inserted by hand once:
insert a column before *Refreshed* and write `Dropped` in its header cell. The monitor
writes the header only when it creates the tab, so without the column the new rows
would sit one column off from the old header.

Errors never stop a run: a collector that fails leaves its sources out of *Found* and
is tried again next run; a judge call that fails keeps its batch and writes
`judge: ...`; a spreadsheet or Slack failure ends the topic's run and lands here with
the exception's name. Filter the column for non-empty cells to see what has been
failing, and compare *Found* with *New* to see how much of what the sources return is
already known.

## The State tab

What the monitor needs to remember between runs and cannot read from the data: where
the X search continues from. It is created at the first X query, so a spreadsheet
without `X_BEARER_TOKEN` never has it, and `--dry-run` and `--no-x` never touch it.

| Key | Value |
| --- | --- |
| `x_since_id/<topic>` | The id of the newest X post read. The next run asks X only for what came after it, so no post is paid twice. |
| `x_scanned_at/<topic>` | When X was last searched for the topic. The starting point when there is no id yet. |

Each row has the time the value last changed. The whole table is rewritten when a value
changed, after the posts are in the mention tab, so a run that fails between the two
re-reads the posts rather than losing them.

To search X again for a topic, clear its `x_since_id` value: the next run starts from
`x_scanned_at` (or `X_START_TIME`), 7 days back at most, which is as far as the recent
search goes. Every post read is paid.

## The look of the tabs

Every tab gets its look when the monitor creates it, with the formats open at the
bottom so that appended rows take it too:

| Tab | Frozen | Header | Hidden | Formats |
| --- | --- | --- | --- | --- |
| mentions | rows 1 and 2 | row 2, dark, with a filter | N:O | caption grey; dates as `yyyy-mm-dd hh:mm:ss`; counts as `#,##0`; the score bold, two decimals, shaded from white to green across the column; rows banded white and grey |
| dropped | row 1 | row 1, dark, with a filter | H | dates; banding |
| Log | row 1 | row 1, dark, with a filter | none | dates; counts; banding |
| State | row 1 | row 1, dark, with a filter | none | the date; banding |
| Overview | none | none | none | its own: title, grey intro, yellow notice, a coloured band per section, bordered rows |

`uv run buzzpulse --style-tabs` applies the look again to every tab of the monitor that
exists, rewrites the `Overview` and exits, without reading a source or writing a value.
It is for a tab that lost its look (formats cleared, a column resized by accident) and
for an upgrade that changed the look. It drops any banding or conditional format added
by hand, since those cannot overlap the monitor's; everything else you did to the tab
stays.

## How values are written

```mermaid
sequenceDiagram
    participant B as buzzpulse
    participant S as the spreadsheet
    B->>S: list the tabs, read the locale (once per process)
    loop each topic
        B->>S: read the mention tab (A2:O) and the dropped keys (A2:H)
        B->>S: caption, header, refreshed metrics, new rows (RAW)
        B->>S: K3, L1 and the Handle links (formulas)
        B->>S: the dropped rows, when there are any
        B->>S: the State tab, when the X cursor moved
        B->>S: column O of the rows sent to Slack
        B->>S: one row in the Log
    end
    B->>S: the Overview, its links, its look and the tab order
```

**Text, never formulas.** Values reach the spreadsheet as `RAW`, so a post that starts
with `=` is text, not a formula, whatever it says. The only formulas are the ones the
monitor builds: the score in K3, the profile link in the Handle column, the link to the
`Overview` in L1 and the tab links in the `Overview`. Those are written with the
separators of the spreadsheet's locale, which the monitor reads from the spreadsheet's
properties: `;` between arguments and `1,5` in `pt_BR`, `,` and `1.5` in `en_US`. If
you change the locale, restart the monitor; `--once` reads it on every run.

**Reads come back typed.** The monitor reads numbers as numbers and text as text, and a
date typed by hand into a time column (a real date cell, not the monitor's text) is
understood too, so a manual row counts in the caption and in the window.

**Quota.** The Sheets API allows 60 writes per minute per user. A run makes between 3
and 6 writes per topic (fewer when nothing was dropped, sent or moved) plus 3 for the
`Overview`, so a few topics every 5 minutes are far from it. When Google answers 429
or 5xx, the call waits 5, 10 and then 15 seconds and tries again, up to four times,
then the error goes to the `Log`. A tab grows by 200 rows when the next write would
pass its last row.

## Times and the time zone

`TIMEZONE` (an IANA name, default `UTC`) is the zone of every time the spreadsheet
shows, and `TIMEZONE_LABEL` (default: the zone's abbreviation) the label in the headers:
`Found at (BRT)`. Times are written as text, `2026-12-24 10:07:00`, so they read the
same in any viewer. When the zone changes, the header is rewritten on the next run (its
label no longer matches), but the times already in the rows stay in the old zone. The
search window itself is computed in UTC.

## When something looks wrong

| What you see | Why | What to do |
| --- | --- | --- |
| `HTTP 403` on the first call | The spreadsheet is not shared with the service account, or the Sheets API is not enabled in its project. | Share it with `client_email` as editor; enable the API. |
| `HTTP 404` | `SPREADSHEET_ID` is not the id. | Copy what sits between `/d/` and `/edit` in the URL. |
| `service account key without client_email` | The JSON is not a service account key (an OAuth client file, often). | Download a key from the service account's *Keys* tab. |
| `configuration: set SPREADSHEET_ID and ...` | The spreadsheet variables are missing and this is not a `--dry-run`. | Set them, or add `--dry-run`. |
| `#ERROR!` in K3 or in a Handle cell | The spreadsheet's locale changed while the monitor was running. | Restart it, or run `--style-tabs`. |
| A tab came back empty and Slack got everything again | The tab was renamed or deleted. | Set `SHEET_TAB` to the new name; or run `--no-slack` then `--mark-slack-sent` before the next run. |
| A row I deleted is back | Its post is still within the window. | Move it to the dropped tab instead ([blocklist](#the-dropped-tabs-as-a-blocklist)). |
| A mention was sent to Slack twice | Its column O was cleared, or its row was deleted and came back. | Nothing; that is the record of the sending. |
| Times are off by some hours | `TIMEZONE` is unset, so they are in UTC. | Set `TIMEZONE`; the rows already written keep their times. |
| `HTTP 429` in the `Log` | Many topics, or another writer on the same account, passed the quota. | The monitor retried; raise `--interval` if it repeats. |
