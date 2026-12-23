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

## What a run does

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
