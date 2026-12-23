# buzzpulse

[![Tests](https://github.com/camilamaia/buzzpulse/actions/workflows/tests.yml/badge.svg)](https://github.com/camilamaia/buzzpulse/actions/workflows/tests.yml)
[![Lint](https://github.com/camilamaia/buzzpulse/actions/workflows/lint.yml/badge.svg)](https://github.com/camilamaia/buzzpulse/actions/workflows/lint.yml)
[![Coverage](https://codecov.io/gh/camilamaia/buzzpulse/branch/main/graph/badge.svg)](https://codecov.io/gh/camilamaia/buzzpulse)
[![Bandit](https://github.com/camilamaia/buzzpulse/actions/workflows/bandit.yml/badge.svg)](https://github.com/camilamaia/buzzpulse/actions/workflows/bandit.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/camilamaia/buzzpulse/badge)](https://scorecard.dev/viewer/?uri=github.com/camilamaia/buzzpulse)

Monitor of mentions of a topic across social networks, forums and the press. A topic is
a set of search terms with its filters and destinations: a brand, a product, a
competitor, a person, an event. You put the terms in the `.env`; the monitor collects
everything that matches them in the last few days, keeps one record per mention with
the author's follower count and the post's engagement, computes a reach score and
delivers it to a Google Sheets tab and a Slack channel. The spreadsheet is also the
monitor's memory: what was already seen, what was already sent to Slack, the X cursor
and a log of every run live in it, so the monitor needs no disk and runs anywhere,
including a GitHub Actions workflow. Nothing about a topic lives in the code, and the
same checkout follows one topic or several, each with its own tab. The goal is social
listening: find quickly who is talking about the topic and with how much reach.

## Sources

| Source | How | Key | Reach |
| --- | --- | --- | --- |
| Bluesky | public API at `api.bsky.app` (searchPosts, getProfiles) | no | author's followers |
| Hacker News | Algolia API, stories and comments | no | author's karma |
| Google News | search RSS, the editions you list | no | the outlet |
| Bing News | search RSS, the markets you list | no | the outlet |
| Mastodon | public hashtag timelines on the instances you list | no | author's followers |
| Discourse | `/search.json` of the forums you list | no | views of the thread |
| X | API v2 recent search, paid per post read | `X_BEARER_TOKEN` | author's followers |

Reddit and LinkedIn are out: Reddit requires OAuth and has blocked new apps, and
LinkedIn has no path without an account.

Every collector takes a `since` date (default: 7 days ago), queries the topic's terms,
deduplicates and returns the normalized record described below. What each one does,
taken from the code:

### Bluesky (`buzzpulse.collectors.bluesky`)

- **Endpoint:** `app.bsky.feed.searchPosts` on `api.bsky.app`, sorted by latest,
  100 per page, paged until the cursor runs out (some queries refuse the second
  page with HTTP 403; the newest 100 are kept). No login.
- **Terms:** one text query per term (`BLUESKY_TERMS`, default the
  topic's terms). Plus, with `DOMAIN`, a search restricted to posts
  that link to that domain, which catches posts that share a link without naming the
  topic.
- **Reach:** the author's follower count, from `app.bsky.actor.getProfiles` in
  batches of 25.
- **Engagement:** likes, reposts (reposts plus quotes) and replies. Bluesky has no
  view count.
- **Keeps only:** everything the search returns. It matches the text, the links,
  the link card (URL, title, description) and the image alt texts, so a post can
  come back without the topic in its text; the topic's exclude pattern is checked
  on all of them.
- **Dedupe:** by the post's `at://` URI. `extra` keeps the DID, the URI, whether the
  post is a reply, its languages and `embed_text` (the links, link card and alt
  texts, which the topic's exclude pattern is matched on too).

### Hacker News (`buzzpulse.collectors.hackernews`)

- **Endpoint:** Algolia `search_by_date` at `hn.algolia.com`, tags `story` and
  `comment`, 100 per page, with `created_at_i` filtered by `since`.
- **Terms:** the topic's terms (`HACKERNEWS_TERMS` to override).
  Algolia also matches looser words, so a hit only stays if its title, text or link
  URL matches the topic pattern (`PATTERN`).
- **Reach:** the author's karma, from `users/<name>`. A deleted profile counts as 0
  and the hit is kept.
- **Engagement:** points as likes and the comment count as replies. No reposts, no
  views.
- **Text:** the title plus the story or comment body with HTML stripped, up to 600
  characters. `extra` says whether it is a story or a comment, the parent story and
  the linked URL.

### Google News (`buzzpulse.collectors.googlenews`)

- **Endpoint:** the search RSS at `news.google.com/rss/search`, one feed per term
  per edition.
- **Terms:** the topic's terms (`NEWS_TERMS` to override).
- **Editions:** `GOOGLE_NEWS_EDITIONS` (default `en-US`). Each edition indexes
  different outlets. An entry is `hl` alone (`en-US` means `gl` `US` and `ceid`
  `US:en`) or `hl/gl/ceid` when the derived values are not right (Brazil is
  `pt-BR/BR/BR:pt-419`).
- **Filter:** Google also matches looser words, so an article only stays if its
  title matches the topic's headline pattern (`HEADLINE`, default the
  topic pattern). `extra.topic_in_title` records whether the title names the topic
  exactly.
- **Reach and engagement:** none. The outlet name goes in `author` and its domain
  in `handle`, to weight by hand later.
- **Links:** Google returns a redirect through `news.google.com`, not the article
  URL. The Slack sink resolves it to the real link when the mention is sent, and the
  monitor writes that link back to the row's URL column. Dedupe is by the item's GUID.

### Bing News (`buzzpulse.collectors.bingnews`)

- **Endpoint:** the search RSS at `bing.com/news/search?format=rss`, one feed per
  term per market.
- **Terms:** the topic's terms (`NEWS_TERMS` to override).
- **Markets:** `BING_NEWS_MARKETS` (default `en-US`).
- **Filter:** the title must match the topic's headline pattern, or the snippet must
  match the topic pattern.
- **Reach and engagement:** none, like Google News. Bing wraps the link in
  `apiclick.aspx?url=`, which the collector unwraps, so the record has the
  article's real URL. Dedupe is by that URL, and the same article seen on both
  Google and Bing is merged by title in `merge.py`.

### Mastodon (`buzzpulse.collectors.mastodon`)

- **Endpoint:** the public hashtag timeline `/api/v1/timelines/tag/<tag>`, 40 per
  page, paged backwards until `since`. Mastodon has no global text search without
  login, so coverage comes only from hashtags.
- **Hashtags:** `HASHTAGS` (default: the topic's terms reduced to
  letters, digits and underscores, so `"acme.io"` becomes `acmeio`).
- **Instances:** `MASTODON_INSTANCES` (default `mastodon.social`, `fosstodon.org`
  and `mastodon.online`). Each instance only knows the posts it federated, so all of
  them are queried and merged. Some instances (`infosec.exchange`, `mstdn.social`,
  `hachyderm.io`) require login on the hashtag timeline (HTTP 422); their posts
  arrive through the others. An instance that is down is reported on stderr and
  skipped.
- **Filter:** the status must match the topic pattern in its text or carry one of
  the hashtags.
- **Reach:** the author's follower count, which comes with the status.
- **Engagement:** favourites as likes, boosts as reposts, replies. No views.
- **Handle:** `@user@instance`, with the instance added when the API returns only
  the local part. Dedupe is by the status URL.

### Discourse (`buzzpulse.collectors.discourse`)

- **Endpoint:** `/search.json` on each forum, with `after:<date>` and
  `order:latest`. Any Discourse forum answers it without a key.
- **Forums:** `DISCOURSE_FORUMS` (hosts). Empty, the collector stays off.
  `--forum <host>` adds one for a single run of the collector on its own.
- **Terms:** the topic's terms (`DISCOURSE_TERMS` to override). The
  post blurb or the thread's title must match the topic pattern.
- **Reach:** the thread's view count (a thread is a Discourse "topic"), fetched from
  `/t/<id>.json` when the search result does not carry it. There is no follower count
  on Discourse.
- **Engagement:** the post's likes and the thread's reply count (posts minus one).
- **Handle:** `user@forum`. `extra` keeps the thread's title and id, the post number
  and whether the post opened the thread. A forum that is down is reported on
  stderr and skipped.

### X (`buzzpulse.collectors.x`)

- **Endpoint:** `/2/tweets/search/recent` on `api.x.com`, 100 per page, with
  author expansion. Paid per post read, so it runs only with `X_BEARER_TOKEN` and
  never in `--dry-run`.
- **Query:** `X_QUERY`. The default joins the topic's terms with `OR`
  and excludes retweets: `("acme.io" OR acmeio) -is:retweet`. Write your own to add
  context words, handles or negative terms, as in

  ```
  ("acme.io" OR acmeio OR @acmeio OR (acme (cloud OR outage OR "bare metal"))) -is:retweet -"acme corporation"
  ```

  Retweets are excluded; quotes and replies are kept. X also indexes the body of
  long-form Articles, so an Article can match on text that is not in the post
  itself.
- **Window:** the first scan starts at `X_START_TIME`, else at the previous scan,
  else 10 minutes before now (the recent search reaches back 7 days at most). After
  that it continues from the `since_id` kept in the spreadsheet's State tab, never
  re-reading old posts.
- **Reach:** the author's follower count, plus the verified flag.
- **Engagement:** likes, retweets as reposts, quotes, replies and impressions as
  views. X posts are read once, so their metrics are as of collection time.

## Topics

One topic needs no name. Its variables are unprefixed, and `TERMS` is the only one
required:

| Variable | Purpose | Default |
| --- | --- | --- |
| `TERMS` | Search terms, comma-separated, used by every source. Quote a term to search it as a phrase. | required |
| `PATTERN` | Regex a hit must match to count as a mention (title, text or link; case-insensitive). | the terms, escaped |
| `HEADLINE` | Regex a news headline must match. The news feeds match looser words, so a topic that is a common word needs this. | the pattern |
| `EXCLUDE` | Regex that drops a hit: other things with the same name. Matched on the text and, for Bluesky, on the link card and alt texts. A hit that matches goes neither to the tab nor to Slack. | nothing dropped |
| `HASHTAGS` | Mastodon hashtags, without the `#`. | the terms reduced to `[a-z0-9_]` |
| `DOMAIN` | Bluesky also returns posts that link to this domain. | none |
| `X_QUERY` | X recent search query. | the terms joined with `OR`, `-is:retweet` |
| `X_START_TIME` | Where the first X scan starts (ISO 8601 UTC, within the last 7 days). | the previous scan, else 10 minutes before now |
| `SHEET_TAB` | Spreadsheet tab. | `Mentions` |
| `SLACK_CHANNEL_ID`, `SLACK_WEBHOOK_URL` | Where the new mentions go. | none: Slack stays off |
| `SLACK_CHANNEL_NAME` | The channel's name, for the readers' note. | none |
| `BLUESKY_TERMS`, `HACKERNEWS_TERMS`, `NEWS_TERMS`, `DISCOURSE_TERMS` | Terms for one source only. | the terms |

A minimal `.env`:

```sh
TERMS="acme.io",acmeio
EXCLUDE=acme\s+corporation
SLACK_BOT_TOKEN=xoxb-...
SLACK_CHANNEL_ID=C0123456789
```

Several topics: `TOPICS` names them, comma-separated, and each one reads the same
variables with the prefix `TOPIC_<NAME>_`, where `<NAME>` is the name in upper case
with anything that is not a letter or a digit replaced by `_` (`acme-eu` becomes
`TOPIC_ACME_EU_`). Names use lower-case letters, digits, `-` and `_`. Each topic has
its own tab (default `<Name> mentions`) and its own Slack destination; two topics may
name the same channel. A topic without its own `SLACK_CHANNEL_ID`, `SLACK_WEBHOOK_URL`,
`SLACK_CHANNEL_NAME` or `X_START_TIME` uses the unprefixed one. The unprefixed `TERMS`
and filters are ignored. The monitor goes through the topics in order on every run.
Two topics with their own tabs, posting to one channel:

```sh
TOPICS=acme,globex
TOPIC_ACME_TERMS="acme.io",acmeio
TOPIC_ACME_PATTERN=acme\s*\.?\s*io\b|acmeio
TOPIC_ACME_HEADLINE=\bacme\b
TOPIC_ACME_EXCLUDE=acme\s+corporation
TOPIC_ACME_DOMAIN=acme.io
TOPIC_ACME_SHEET_TAB=All mentions
TOPIC_ACME_SLACK_CHANNEL_ID=C0123456789
TOPIC_ACME_SLACK_CHANNEL_NAME=#mentions
TOPIC_GLOBEX_TERMS=globex
TOPIC_GLOBEX_EXCLUDE=acme\s*\.?\s*io\b|acmeio|globex\s+festival
TOPIC_GLOBEX_SLACK_CHANNEL_ID=C0123456789
TOPIC_GLOBEX_SLACK_CHANNEL_NAME=#mentions
SLACK_BOT_TOKEN=xoxb-...
```

The exclude of `globex` names acme's terms: a post that names both topics is in the
acme tab already and is not repeated. Rows already in the spreadsheet are not removed
when a pattern is added.

## Requirements

- Python 3.12 or newer. The collectors and the Slack sink use the standard library only.
- [uv](https://docs.astral.sh/uv/), which installs the package and its two dependencies
  (`truststore` and `cryptography`, which signs the service account's token) from
  `pyproject.toml` on the first `uv run`; `uv.lock` pins them. `pip install .` works
  too, in a virtual environment.
- A Google spreadsheet and a service account that can edit it (see
  [The spreadsheet](#the-spreadsheet)). `--dry-run` works without them.

## Running

The single command is `buzzpulse` (`python -m buzzpulse` is the same), run from the
directory that holds the `.env`:

```sh
uv run buzzpulse --dry-run          # collect, show the new rows and the Slack messages; write and send nothing
uv run buzzpulse --once             # one run and exit (cron, or a GitHub Actions workflow)
uv run buzzpulse                    # keep running, every 5 minutes
uv run buzzpulse --mark-slack-sent  # mark every row still to send as skipped, without sending, and exit
uv run buzzpulse --style-tabs       # give the monitor's tabs their look again, rewrite the overview, and exit
```

Each run, for each topic, fetches the mentions of the last `--days` days (default 7)
from every collector, plus the X recent search when it is on, reads the topic's tab,
appends what is new at the end and refreshes the metrics of what changed, then sends
to the topic's Slack channel the rows not sent yet and records the time in the tab.
Every topic gets a row in the Log tab. `--no-x` and `--no-slack` turn each step off;
without a credential, the step turns itself off. X is never queried in `--dry-run`,
because every query costs money.

After a pause, the first run finds days of mentions that were never sent. Run it with
`--no-slack` and then `--mark-slack-sent`, or give `--slack-since` a time: posts
earlier than it are marked `skipped` instead of sent.

Each collector also runs on its own, for the first topic of `TOPICS` or the one in
`--topic`, and prints a markdown table:

```sh
uv run -m buzzpulse.collectors.bluesky --since 2026-12-06
uv run -m buzzpulse.collectors.hackernews --topic globex --json out.json
uv run -m buzzpulse.collectors.discourse --forum meta.discourse.org
uv run -m buzzpulse.collectors.x count      # how many posts the query has per day and what it would cost
uv run -m buzzpulse.collectors.x --topic globex count   # same, with the other topic's query
```

The tests run without the network: every collector, the Sheets client and the Slack
sender are tested with `urlopen` or the JSON GET replaced by mocks that answer what the
API would, including the retries, the waits and the errors. The run's own steps use
fakes of the spreadsheet and of Slack (`tests/fakes.py`) that record what the monitor
did, and the clock is frozen where a time is written. The dependency group `dev` holds
pytest, pytest-cov and freezegun:

```sh
uv run pytest           # the suite
uv run pytest --cov     # with the coverage report; under 95% it fails, as in CI
```

The `Tests` workflow runs the suite with coverage on every push to main and every pull
request, on Python 3.12, 3.13 and 3.14, and sends the report to Codecov, where the
coverage badge above comes from.

In Slack, accounts with 1000 followers or more get a standalone message (so they can
have a thread); the rest goes grouped into one message per run. Everything is sent,
except what the topic's exclude pattern drops; the threshold only changes the grouping.
When two topics share a channel every message starts with the topic's name (`globex:
5 new mentions`). Through a Workflow Builder webhook, which renders no bold, an emoji
per source opens each mention (🐦 X, 🦋 Bluesky, 📰 news, 🟠 Hacker News, 🐘 Mastodon,
💬 Discourse) and 📣 marks the accounts with 1000 followers or more.

## Configuration

Copy `.env.example` to `.env` in the directory you run the monitor from (the checkout,
usually) and fill in what you will use. The `.env` is in
`.gitignore` and never enters the repository. The topic variables are in
[Topics](#topics); the rest:

| Variable | Purpose |
| --- | --- |
| `TOPICS` | The names of several topics, comma-separated (see [Topics](#topics)). Unset: one topic, from the unprefixed variables. |
| `GOOGLE_NEWS_EDITIONS` | Google News editions, `hl` or `hl/gl/ceid` (default `en-US`). |
| `BING_NEWS_MARKETS` | Bing News markets (default `en-US`). |
| `MASTODON_INSTANCES` | Instances whose hashtag timelines are read (default `mastodon.social,fosstodon.org,mastodon.online`). |
| `DISCOURSE_FORUMS` | Discourse forums searched (hosts). Empty: the collector stays off. |
| `X_BEARER_TOKEN` | X API. Without it the X collector stays off. |
| `X_START_TIME` | Where the first X scan starts (ISO 8601 UTC, within the last 7 days); with several topics, the default for those without their own. Unset: the previous scan, else 10 minutes before now. |
| `SLACK_WEBHOOK_URL` | Incoming webhook of the app, or a Workflow Builder webhook with a `text` variable (`hooks.slack.com/triggers/...`). The workflow shows the text literally, so those messages go as plain text with the post's URL on its own line, which Slack links. The monitor also sends `header` (the first line) and `body` (the rest): a workflow that declares them can put the header in bold in its message template. |
| `SLACK_USER_TOKEN` or `SLACK_BOT_TOKEN` + `SLACK_CHANNEL_ID` | Alternative to the webhook: `chat.postMessage`. A user token posts as you. With several topics, shared by them unless a topic sets its own. |
| `SLACK_CHANNEL_NAME` | The channel's name, for the readers' note in the spreadsheet. |
| `SPREADSHEET_ID` | The id in the spreadsheet's URL (`docs.google.com/spreadsheets/d/<id>/edit`). |
| `GOOGLE_SERVICE_ACCOUNT_FILE` or `GOOGLE_SERVICE_ACCOUNT_JSON` | The service account's key: the path of the JSON file, or its content (for a CI secret). |
| `SHEET_TAB` | The data tab (default `Mentions`; with several topics, `TOPIC_<NAME>_SHEET_TAB`, default `<Name> mentions`). |
| `SHEET_OVERVIEW_TAB`, `SHEET_LOG_TAB`, `SHEET_STATE_TAB` | The tab with the readers' note, the run log and the X cursor (defaults `Overview`, `Log`, `State`). |
| `TIMEZONE`, `TIMEZONE_LABEL` | IANA zone of the times shown in the spreadsheet (default `UTC`) and its label in the headers (default: the zone's abbreviation, else its name). Date windows stay in UTC. |

A value wrapped in matching quotes loses them; quotes inside a value are kept, so
`TERMS="acme.io",acmeio` works as written, and a value that is a single
quoted term needs outer single quotes: `'"acme cloud"'`.

## The spreadsheet

The monitor writes the spreadsheet as a Google service account, and the spreadsheet
holds everything the monitor remembers. To set it up:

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

What the monitor keeps there:

| Tab | Contents |
| --- | --- |
| one per topic (`SHEET_TAB`) | Row 1 the caption with the time of the last run and the count per source, row 2 the header, from row 3 one row per mention. Columns A:M are for the readers: when it was found and posted, source, author, handle (a link to the profile, or to the outlet's site), followers, likes, reposts, replies, views, score, text and URL. Column N is the mention's key (the link the source gave) and column O when it was sent to Slack, both hidden. |
| `Overview` | A note for the readers (`notes()` in `overview.py`): what runs when, the topics and their terms, what each source searches and keeps, what each column means, the score and the rules. The facts come from the configuration; it is written every run. |
| `Log` | One row per topic per run: when, how long, what the sources returned, what was new, refreshed and sent to Slack, and any error. The newest 3000 rows are kept. |
| `State` | The X cursor per topic (`since_id` and the time of the last scan). Created only when X is on. |

Every tab gets its look when the monitor creates it (`style.py`): the header dark and
frozen, the columns sized, the rows banded, dates and numbers formatted, a filter on the
header; the mention tabs also shade the score and hide columns N and O. The overview tab
is restyled every run with the note. `--style-tabs` applies the look again to the tabs
that exist, which also drops any banding or conditional format added by hand.

Rules of the data tabs, also in the note:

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

Values reach the spreadsheet as `RAW`, so a post that starts with `=` is text, not a
formula. The only formulas are the ones the monitor builds: the score in K3 and the
profile link in the Handle column. They are written with the separators of the
spreadsheet's locale (`;` and `1,5` in `pt_BR`, `,` and `1.5` in `en_US`), which the
monitor reads from the spreadsheet's properties. The Google Sheets API allows 60 writes per minute
per user; a run makes about six per topic.

## Running on GitHub Actions

`.github/workflows/monitor.yml` runs `buzzpulse --once` every 10 minutes. It needs
two repository secrets (*Settings > Secrets and variables > Actions*):

| Secret | Contents |
| --- | --- |
| `MONITOR_ENV` | Your whole `.env`, as is. |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | The content of the service account's key file. |

The workflow writes `MONITOR_ENV` to `.env` and passes the key through the
environment, so nothing about the topics or the credentials is in the repository.
`concurrency` keeps two runs from overlapping. The job's token can only read the
repository (`permissions: contents: read`, nothing at the workflow level), the
checkout does not keep it, and the two actions are pinned to commit hashes, which
`.github/dependabot.yml` keeps current with a weekly pull request. A scheduled run can start minutes late
when GitHub is busy, and a repository with no commits for 60 days has its schedules
disabled until someone touches it. In a public repository the workflow's output is
public: it shows the topic names and the counts, never the mentions or the
credentials. A private repository spends about 2 minutes of Actions time per run,
around 8600 minutes a month at this cadence against the 2000 free ones, so a longer
interval or a public repository (unlimited minutes) is the usual choice.

## Normalized record

Every collector returns the same dictionary per mention:

```
source, url, author, handle, author_followers, text, posted_at,
likes, reposts, comments, views, extra
```

`author_followers` is the author's reach on that source (followers, karma, or `None`
for the press). `extra` holds whatever is specific to the source. The spreadsheet
score is:

```
log10(followers + 1) * 1.5 + log10(engagement + 1) - days / 7
engagement = likes + 2 * replies + 3 * reposts + views / 100
```

## Layout

```
pyproject.toml          the package: metadata, dependencies, the buzzpulse command, pytest, coverage and Bandit
uv.lock                 the pinned dependencies uv installs
src/buzzpulse/          the package, one concept per module
  cli.py                the command: arguments, configuration, the loop (python -m buzzpulse too)
  monitor.py            one run: collect, merge into the tab, send, log
  topics.py             the topics, read from the environment: terms, patterns, tab, channel
  env.py                the .env, list variables and the names of the monitor's tabs
  errors.py             the errors the package raises
  clock.py              the display time zone and the times written to the spreadsheet
  sheets.py             Google Sheets through a service account: tabs, reads, writes
  rows.py               the columns of a tab, a mention as a row, the score
  merge.py              what a run changes in a tab: new rows, refreshed metrics, counts
  tab.py                reading and writing a topic's tab
  delivery.py           the Slack step: which rows go, and the record in column O
  overview.py           the readers' note in the overview tab
  style.py              the look of the tabs: frozen header, widths, banding, formats
  runlog.py, state.py   the Log tab; the State tab with the X cursor
  collectors/           one module per source, each runs on its own and exposes fetch(since, ...);
                        http.py, rss.py, text.py and cli.py are what they share
  sinks/                slack.py sends; slack_messages.py writes the messages
tests/                  pytest, one module per module of the package, without the network: uv run pytest;
                        fakes.py the spreadsheet and Slack in memory, conftest.py the fixtures
.github/workflows/      the scheduled run on GitHub Actions, the tests, the lint, the Bandit scan and the Scorecard analysis
.claude/skills/         review skills: openssf-security, python-peps, python-project-structure,
                        python-design-patterns, python-testing-patterns and conventional-commit

The modules depend in one direction: the command on the run, the run on the tab, the
delivery and the notes, those on the rows, the clock, the sheets, the collectors and the
sinks, and everything on the topics, the environment and the errors. Nothing edits
`sys.path`, every module names its public interface in `__all__`, and the time zone and
the message format are values passed around (`clock.Zone`, `slack_messages.Formatter`),
not module globals.
```

## Security

The code follows the
[OpenSSF Secure Coding Guide for Python](https://github.com/ossf/python-secure-coding-guide)
and the
[Concise Guide for Developing More Secure Software](https://best.openssf.org/Concise-Guide-for-Developing-More-Secure-Software).
What that means here:

- Secrets live only in the `.env` or the environment, never in code or logs. Error
  messages show the API path, not the token. The service account's key signs a
  short-lived token locally and is never sent anywhere; the spreadsheet is the only
  thing it can touch.
- Every network call has a timeout. RSS feeds are read with a size cap and go through
  a parser that refuses `DOCTYPE` and entity declarations, because the expat shipped
  with the macOS Python predates 2.4.1 and blows up on nested entities.
- External text (posts, titles, names) is neutralized before reaching the terminal,
  Slack or the spreadsheet: control characters become spaces, mrkdwn delimiters are
  escaped, URLs are percent-encoded, and the spreadsheet receives values as `RAW`,
  without interpreting formulas. The two formulas the monitor writes are its own.
- Exceptions are specific (`FetchError`, `SlackError`, `ConfigError`) and never pass
  silently: a collector that is down goes to stderr and does not end the run.
- JSON and XML only; no `pickle`, `eval` or subprocess.
- [Bandit](https://bandit.readthedocs.io/) scans the package on every push to `main`,
  every pull request and once a week (`.github/workflows/bandit.yml`): a finding fails
  the job and the report goes to the Security tab. The three checks that are off, and
  why, are in `[tool.bandit]` of `pyproject.toml`: `urlopen` only sees https URLs the
  package builds or reads from its configuration, and the XML parser above refuses what
  `defusedxml` would. The same scan locally:

  ```sh
  uv run --only-group security bandit -c pyproject.toml -r src
  ```

- The repository itself is checked by the
  [OpenSSF Scorecard](https://scorecard.dev/viewer/?uri=github.com/camilamaia/buzzpulse)
  (`.github/workflows/scorecard.yml`), once a week and on every push to `main`. It
  publishes the score behind the badge at the top and sends the report to the
  Security tab.

The skills in `.claude/skills/` guide code review against those rules, against PEPs 8,
20, 257 and 484, and against the project structure and design pattern guides (one
concept per file, explicit `__all__`, single responsibility, no hidden state). The rules
live in `pyproject.toml`, and the `Lint` workflow (`.github/workflows/lint.yml`) runs
them, plus the format check, on every pull request. To run the same two checks without
installing anything in the repository:

```sh
uvx ruff check
uvx ruff format --check
```

## License

[MIT](LICENSE).
