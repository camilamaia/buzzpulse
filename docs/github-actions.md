# Running on GitHub Actions

`.github/workflows/mentions.yml` runs `buzzpulse --once` every 15 minutes, at 7, 22, 37 and
52 past the hour, off the top of the hour when GitHub Actions is busiest. It needs
three repository secrets (*Settings > Secrets and variables > Actions*):

| Secret | Contents |
| --- | --- |
| `MONITOR_ENV` | Your whole `.env`, as is. |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | The content of the service account's key file. |
| `ANTHROPIC_API_KEY` | The key of [the judge](configuration.md#the-judge). Leave it out of `MONITOR_ENV`: a variable already in the environment wins over the `.env`, and a secret of its own is rotated without touching the rest. Unset: the judge stays off. |

The workflow writes `MONITOR_ENV` to `.env` and passes the keys through the
environment, so nothing about the topics or the credentials is in the repository.
`concurrency` keeps two runs from overlapping. The job's token can only read the
repository (`permissions: contents: read`, nothing at the workflow level), the
checkout does not keep it, and the two actions are pinned to commit hashes, which
`.github/dependabot.yml` keeps current with a weekly pull request.

## What to expect

- A scheduled run can start minutes late when GitHub is busy, and a schedule in a
  repository created days ago may take a while to fire at all; `workflow_dispatch` is
  the way to run it meanwhile.
- A repository with no commits for 60 days has its schedules disabled until someone
  touches it.
- In a public repository the workflow's output is public: it shows the topic names and
  the counts, never the mentions or the credentials.
- A private repository spends about 2 minutes of Actions time per run, around 5800
  minutes a month at this cadence against the 2000 free ones, so a longer interval or
  a public repository (unlimited minutes) is the usual choice.
