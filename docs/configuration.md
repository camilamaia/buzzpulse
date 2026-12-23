# Configuration

Copy `.env.example` to `.env` in the directory you run the monitor from (the checkout,
usually) and fill in what you will use. The `.env` is in `.gitignore` and never enters
the repository.

A value wrapped in matching quotes loses them; quotes inside a value are kept, so
`TERMS="acme.io",acmeio` works as written, and a value that is a single
quoted term needs outer single quotes: `'"acme cloud"'`.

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

### Several topics

`TOPICS` names them, comma-separated, and each one reads the same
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

## Everything else

| Variable | Purpose |
| --- | --- |
| `TOPICS` | The names of several topics, comma-separated (see [Several topics](#several-topics)). Unset: one topic, from the unprefixed variables. |
| `SOURCES_OFF` | Sources the monitor does not read, comma-separated, by the name the tabs show: `bluesky`, `hackernews`, `googlenews`, `bingnews`, `mastodon`, `discourse`, `x`. A name that is not one of these stops the monitor at start. Their rows stay in the tab. Empty: every source is read. |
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
| `GOOGLE_SERVICE_ACCOUNT_FILE` or `GOOGLE_SERVICE_ACCOUNT_JSON` | The service account's key: the path of the JSON file, or its content (for a CI secret). See [The spreadsheet](spreadsheet.md). |
| `SHEET_TAB` | The data tab (default `Mentions`; with several topics, `TOPIC_<NAME>_SHEET_TAB`, default `<Name> mentions`). |
| `SHEET_OVERVIEW_TAB`, `SHEET_LOG_TAB`, `SHEET_STATE_TAB` | The tab with the readers' note, the run log and the X cursor (defaults `Overview`, `Log`, `State`). |
| `TIMEZONE`, `TIMEZONE_LABEL` | IANA zone of the times shown in the spreadsheet (default `UTC`) and its label in the headers (default: the zone's abbreviation, else its name). Date windows stay in UTC. |
