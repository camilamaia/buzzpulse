# Documentation

The [README](../README.md) at the root gets you running. The rest is here, one file per
subject:

| File | What it covers |
| --- | --- |
| [sources.md](sources.md) | Each collector: endpoint, terms, filters, reach and engagement, dedupe. The normalized record and the score at the end. |
| [configuration.md](configuration.md) | Every `.env` variable: the topic variables, one topic or several, Slack, the spreadsheet, time zone. |
| [running.md](running.md) | The `buzzpulse` command and its flags, what a run does, running one collector on its own, what goes to Slack. |
| [spreadsheet.md](spreadsheet.md) | The service account setup, what the first run creates, a mention's path through a run, each tab column by column (mentions, dropped, Overview, Log, State), what is safe to edit by hand, rescuing or blocking a mention, the look of the tabs, how values are written, what to do when something looks wrong. |
| [github-actions.md](github-actions.md) | The scheduled workflow, its variables and secrets, and what to expect from GitHub's schedules and minutes. |
| [development.md](development.md) | The tests, the lint and format checks, the layout of the package and how the modules depend on each other. |
| [security.md](security.md) | How the code applies the OpenSSF guides, the Bandit scan, the fuzzing and the Scorecard. |
| [fuzzing.md](fuzzing.md) | What fuzzing is and how it works here: the loop, the coverage guidance, the three targets, the ClusterFuzzLite job, what the first runs found, running it locally, adding a target. |

Where to start, by what you want to do:

- **Follow a topic:** [configuration.md](configuration.md), then
  [spreadsheet.md](spreadsheet.md) for the service account, then
  [running.md](running.md).
- **Read or edit the spreadsheet:** [spreadsheet.md](spreadsheet.md), from
  [the mention tabs](spreadsheet.md#the-mention-tabs) on.
- **Run it on a schedule without a machine:** [github-actions.md](github-actions.md).
- **Tune what a source returns:** [sources.md](sources.md), then the `PATTERN`,
  `HEADLINE` and `EXCLUDE` variables in [configuration.md](configuration.md#topics).
- **Change the code:** [development.md](development.md) and
  [security.md](security.md), plus [CONTRIBUTING.md](../CONTRIBUTING.md) at the root.
- **Understand or extend the fuzzing:** [fuzzing.md](fuzzing.md).
