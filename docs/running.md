# Running

The single command is `buzzpulse` (`python -m buzzpulse` is the same), run from the
directory that holds the `.env`:

```sh
uv run buzzpulse --dry-run          # collect, show the new rows and the Slack messages; write and send nothing
uv run buzzpulse --once             # one run and exit (cron, or a GitHub Actions workflow)
uv run buzzpulse                    # keep running, every 5 minutes
uv run buzzpulse --mark-slack-sent  # mark every row still to send as skipped, without sending, and exit
uv run buzzpulse --style-tabs       # give the monitor's tabs their look again, rewrite the overview, and exit
```

## The flags

| Flag | What it does | Default |
| --- | --- | --- |
| `--once` | One run over every topic, then exit. What cron and the GitHub Actions workflow call. | keep running |
| `--dry-run` | Collect and show the caption, the 15 best new rows by score, what the judge dropped and the Slack messages; write and send nothing. X is never queried, because every query costs money. Works without a spreadsheet. | off |
| `--interval` | Seconds between runs, when running in a loop. | `300` |
| `--days` | The search window: the collectors fetch the mentions of the last `--days` days, and the caption and the log count the rows posted within it. | `7` |
| `--x-interval` | Seconds between X queries, in a loop: the other sources run every `--interval`, X at most this often. | `600` |
| `--no-x` | Do not query X, even with `X_BEARER_TOKEN` set. | X on when the token is set |
| `--no-slack` | Do not post to Slack; the spreadsheet is still updated. | Slack on when a credential is set |
| `--slack-since` | A time in `TIMEZONE` (`2026-12-08T12:00`); posts earlier than it are marked `skipped` in column O instead of sent. | everything pending is sent |
| `--mark-slack-sent` | Mark every row still to send as `skipped`, for every topic, without sending; then exit. | |
| `--style-tabs` | Give the monitor's tabs their look again, rewrite the overview, exit. See [The look of the tabs](spreadsheet.md#the-look-of-the-tabs). | |

Each step turns itself on when its credential is in the `.env`: X with
`X_BEARER_TOKEN`, Slack with a webhook or a token and a channel, the judge with
`ANTHROPIC_API_KEY`. Without the spreadsheet variables only `--dry-run` runs.

## What a run does

Each run goes through the topics in order, and for each one:

```mermaid
flowchart LR
    A["1. Collect<br/>every source, the last 7 days;<br/>X from its cursor"] --> B["2. Set aside<br/>the EXCLUDE matches and<br/>what was dropped before"]
    B --> C["3. Merge<br/>new rows vs. known rows,<br/>by key"]
    C --> D["4. Judge<br/>a model reads the new ones;<br/>not about the topic: dropped tab"]
    D --> E["5. Write the tab<br/>caption, new rows,<br/>refreshed metrics, formulas"]
    E --> F["6. Slack<br/>the rows with no sent time;<br/>the time goes to column O"]
    F --> G["7. Log<br/>one row for the topic"]
```

Then the readers' note in the overview tab is rewritten. A collector, a topic or a
step that fails does not stop the others: the error goes to the topic's row in the
Log tab and the next run tries again. What each step writes, column by column, is in
[The spreadsheet](spreadsheet.md#a-mentions-path-through-a-run); what the judge is told
is in [Configuration](configuration.md#the-judge).

In a loop, the run repeats every `--interval` seconds; X is queried every
`--x-interval` seconds at most, since every post read is paid. Ctrl-C stops it (exit
code 130).

After a pause, the first run finds days of mentions that were never sent. Run it with
`--no-slack` and then `--mark-slack-sent`, or give `--slack-since` a time: posts
earlier than it are marked `skipped` instead of sent.

## One collector at a time

Each collector also runs on its own, for the first topic of `TOPICS` or the one in
`--topic`, and prints a markdown table:

```sh
uv run -m buzzpulse.collectors.bluesky --since 2026-12-06
uv run -m buzzpulse.collectors.hackernews --topic globex --json out.json
uv run -m buzzpulse.collectors.discourse --forum meta.discourse.org
uv run -m buzzpulse.collectors.x count      # how many posts the query has per day and what it would cost
uv run -m buzzpulse.collectors.x --topic globex count   # same, with the other topic's query
```

## What goes to Slack

In Slack, accounts with 1000 followers or more get a standalone message (so they can
have a thread); the rest goes grouped into one message per run. Everything is sent,
except what the topic's exclude pattern drops; the threshold only changes the grouping.
When two topics share a channel every message starts with the topic's name (`globex:
5 new mentions`). Through a Workflow Builder webhook, which renders no bold, an emoji
per source opens each mention (🐦 X, 🦋 Bluesky, 📰 news, 🟠 Hacker News, 🐘 Mastodon,
💬 Discourse) and 📣 marks the accounts with 1000 followers or more.

The Slack variables are in [Configuration](configuration.md). To run the monitor on a
schedule without a machine of your own, see [GitHub Actions](github-actions.md).
