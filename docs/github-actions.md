# Running on GitHub Actions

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
`.github/dependabot.yml` keeps current with a weekly pull request.

## What to expect

- A scheduled run can start minutes late when GitHub is busy.
- A repository with no commits for 60 days has its schedules disabled until someone
  touches it.
- In a public repository the workflow's output is public: it shows the topic names and
  the counts, never the mentions or the credentials.
- A private repository spends about 2 minutes of Actions time per run, around 8600
  minutes a month at this cadence against the 2000 free ones, so a longer interval or
  a public repository (unlimited minutes) is the usual choice.
