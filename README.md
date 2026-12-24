# buzzpulse

[![Tests](https://github.com/camilamaia/buzzpulse/actions/workflows/tests.yml/badge.svg)](https://github.com/camilamaia/buzzpulse/actions/workflows/tests.yml)
[![Lint](https://github.com/camilamaia/buzzpulse/actions/workflows/lint.yml/badge.svg)](https://github.com/camilamaia/buzzpulse/actions/workflows/lint.yml)
[![Coverage](https://codecov.io/gh/camilamaia/buzzpulse/branch/main/graph/badge.svg)](https://codecov.io/gh/camilamaia/buzzpulse)
[![Bandit](https://github.com/camilamaia/buzzpulse/actions/workflows/bandit.yml/badge.svg)](https://github.com/camilamaia/buzzpulse/actions/workflows/bandit.yml)
[![ClusterFuzzLite](https://github.com/camilamaia/buzzpulse/actions/workflows/clusterfuzzlite.yml/badge.svg)](https://github.com/camilamaia/buzzpulse/actions/workflows/clusterfuzzlite.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/camilamaia/buzzpulse/badge)](https://scorecard.dev/viewer/?uri=github.com/camilamaia/buzzpulse)

Monitor of mentions of a topic across social networks, forums and the press. A topic is
a set of search terms with its filters and destinations: a brand, a product, a
competitor, a person, an event. You put the terms in the `.env`; the monitor collects
everything that matches them in the last few days, keeps one record per mention with
the author's follower count and the post's engagement, computes a reach score and
delivers it to a Google Sheets tab and a Slack channel. Other things with the same
name are left out by a regex, and, with an Anthropic API key, by a model that reads
each new mention and says whether it is about the topic or just uses the word.

The spreadsheet is also the monitor's memory: what was already seen, what was already
sent to Slack, the X cursor and a log of every run live in it, so the monitor needs no
disk and runs anywhere, including a GitHub Actions workflow. Nothing about a topic
lives in the code, and the same checkout follows one topic or several, each with its
own tab.

```mermaid
flowchart TB
    subgraph sources ["Sources the monitor queries"]
        direction LR
        BS["Bluesky API"]
        HN["Hacker News<br/>Algolia API"]
        GN["Google News RSS"]
        BN["Bing News RSS"]
        MA["Mastodon<br/>hashtag timelines"]
        DI["Discourse search"]
        X["X API v2, paid"]
    end
    M["buzzpulse<br/>one run every few minutes"]
    sources <-->|"the topic's terms, last 7 days;<br/>posts and articles back"| M
    M -->|"every mention found"| E["EXCLUDE regex<br/>other things with the name"]
    E -->|"new"| J["The judge<br/>a Claude model, with an Anthropic key"]
    E -->|"already in the tab:<br/>metrics refreshed"| T
    subgraph sheets ["Google Sheets"]
        direction TB
        T["the topic's tab<br/>one row per mention"]
        D["the dropped tab<br/>with the reason"]
        O["Log, State, Overview"]
    end
    J -->|"about the topic"| T
    J -->|"not about it"| D
    T -->|"rows not sent yet"| SL["Slack channel"]
    T -.->|"what was seen, what was sent"| M
    M -.-> O
```

## What it produces

A tab per topic, one row per mention, with the score shaded and the handle linked to
the profile. Row 1 says when the monitor last ran and what it found:

![A mention tab in Google Sheets, with the caption, the dark header and eight rows from X, Bluesky, Hacker News, the press, Mastodon and Discourse](docs/images/spreadsheet.png)

In Slack, accounts with 1000 followers or more get a message of their own, with the
link preview, so each one can have a thread:

![The Slack channel after one run: four standalone messages, one per account with 1000 followers or more](docs/images/slack-standalone.png)

The rest arrives grouped, once per run: the accounts under 1000 followers and the
outlets, which have no follower count. The grouped message lists the mentions from the
largest account down, keeps 140 characters of each text and shows no link preview. Past
15 mentions it is split into parts (`15 new mentions, part 1/2`). Everything is sent;
the threshold only decides the grouping.

![The grouped message of the same run: seven mentions from X, Mastodon, Bluesky, Hacker News, Discourse and two outlets](docs/images/slack-grouped.png)

## Sources

| Source | How | Key | Reach |
| --- | --- | --- | --- |
| Bluesky | public API (searchPosts, getProfiles) | no | author's followers |
| Hacker News | Algolia API, stories and comments | no | author's karma |
| Google News | search RSS, the editions you list | no | the outlet |
| Bing News | search RSS, the markets you list | no | the outlet |
| Mastodon | public hashtag timelines on the instances you list | no | author's followers |
| Discourse | `/search.json` of the forums you list | no | views of the thread |
| X | API v2 recent search, paid per post read | `X_BEARER_TOKEN` | author's followers |

What each one searches, keeps and counts is in [docs/sources.md](docs/sources.md).

## Quick start

You need Python 3.12 or newer and [uv](https://docs.astral.sh/uv/), which installs
the package and its dependencies on the first `uv run`. A Google spreadsheet and
a service account that can edit it come next (see
[docs/spreadsheet.md](docs/spreadsheet.md)); `--dry-run` works without them.

Copy `.env.example` to `.env` and put the terms in it. The smallest `.env` that posts
to Slack:

```sh
TERMS="acme.io",acmeio
EXCLUDE=acme\s+corporation
SLACK_BOT_TOKEN=xoxb-...
SLACK_CHANNEL_ID=C0123456789
```

Add `ABOUT` (what the topic is, in a sentence) and `ANTHROPIC_API_KEY` to have a model
read each new mention and leave out the ones that only use the word; see
[Configuration](docs/configuration.md#the-judge).

Then, from the directory that holds the `.env`:

```sh
uv run buzzpulse --dry-run   # collect, show the new rows and the Slack messages; write and send nothing
uv run buzzpulse --once      # one run and exit (cron, or a GitHub Actions workflow)
uv run buzzpulse             # keep running, every 5 minutes
```

## Documentation

- [Sources](docs/sources.md): what each collector searches, filters, counts as reach
  and engagement, and the normalized record and score they all produce.
- [Configuration](docs/configuration.md): every `.env` variable, one topic or
  several, the Slack and spreadsheet settings.
- [Running](docs/running.md): the command and its flags, what a run does, running one
  collector on its own, what goes to Slack.
- [The spreadsheet](docs/spreadsheet.md): the service account setup, each tab column
  by column (mentions, dropped, Overview, Log, State), a mention's path through a run,
  what is safe to edit by hand, how to rescue or block a mention.
- [GitHub Actions](docs/github-actions.md): the scheduled workflow, its variables and secrets.
- [Development](docs/development.md): the tests, the lint and format checks and the
  layout of the package.
- [Security](docs/security.md): how the code applies the OpenSSF guides.
- [Fuzzing](docs/fuzzing.md): what fuzzing is, how the targets and the ClusterFuzzLite job
  work, what the first runs found.

The index of the folder is [docs/README.md](docs/README.md). To change the code, start
with [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE).
