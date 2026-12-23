# Running on GitHub Actions

`.github/workflows/mentions.yml` runs `buzzpulse --once` every 15 minutes, at 7, 22, 37
and 52 past the hour, off the top of the hour when GitHub Actions is busiest. Its
configuration is the `.env`, split in two under *Settings > Secrets and variables >
Actions* by what each line is:

| Where | What |
| --- | --- |
| Variables | Every line that is not a credential, one variable per line with the same name and value: `TOPICS`, the `TOPIC_<NAME>_` terms and filters, the news editions and markets, the Slack channel names, `SPREADSHEET_ID`, the tab names, the time zone. The workflow writes every variable of the repository to a `.env`, so a new one needs no change in it. |
| Secrets | The credentials, in three: `MONITOR_SECRETS`, the lines of the `.env` that are credentials, as they are (`X_BEARER_TOKEN=...` and the Slack webhook or token of each topic, `TOPIC_<NAME>_SLACK_WEBHOOK_URL=...`, or `SLACK_WEBHOOK_URL=...` with one topic); `GOOGLE_SERVICE_ACCOUNT_JSON`, the content of the service account's key file; and `ANTHROPIC_API_KEY`, the key of [the judge](configuration.md#the-judge). The workflow appends `MONITOR_SECRETS` to the `.env` and passes the other two through the environment, so a new topic needs no change in it. A line or a secret that is not set is read as unset: without the key the judge stays off, without the token the X collector stays off. |

A value is read as in the `.env`: one line, with the quoting described in
[Configuration](configuration.md). The split follows what each side can do: a variable
can be read back and edited in the page, which is what the terms and filters need; a
secret cannot. The credential lines share one secret so that the workflow names no
topic and each step receives only the secrets it uses: nothing else of the repository
reaches the job. Variables are not encrypted and the repository's collaborators can
read them (nobody else, in a public repository), so a credential never goes there. The
topic names never appear in the workflow file, and the first step masks them in the
log.

`concurrency` keeps two runs from overlapping. The job's token can only read the
repository (`permissions: contents: read`, nothing at the workflow level), the
checkout does not keep it, and the two actions are pinned to commit hashes, which
`.github/dependabot.yml` keeps current with a weekly pull request.

## Setting it up

In the repository, *Settings > Secrets and variables > Actions*:

1. *Variables > New repository variable*, one per line of your `.env` that is not a
   credential: the name as in the `.env`, the value as it is after the `=` (quotes
   included, the `.env` rules apply). Everything the monitor reads from a variable is
   listed in [Configuration](configuration.md).
2. *Secrets > New repository secret* named `MONITOR_SECRETS`, with the credential lines
   of your `.env` as they are, one per line:

   ```
   X_BEARER_TOKEN=...
   TOPIC_ACME_SLACK_WEBHOOK_URL=https://hooks.slack.com/triggers/...
   TOPIC_GLOBEX_SLACK_WEBHOOK_URL=https://hooks.slack.com/triggers/...
   ```

   Leave out the lines you do not use. A secret cannot be read back, so to change one
   line paste all of them again.
3. A secret `GOOGLE_SERVICE_ACCOUNT_JSON` with the content of the service account's
   key file, and, for the judge, a secret `ANTHROPIC_API_KEY` with its key.

The same with the [GitHub CLI](https://cli.github.com/), from the repository's
directory, with the value on standard input so that it never goes through the shell:

```sh
printf '%s' '"acme.io",acmeio' | gh variable set TOPIC_ACME_TERMS
gh secret set MONITOR_SECRETS < monitor-secrets.txt   # the credential lines
gh secret set GOOGLE_SERVICE_ACCOUNT_JSON < key.json
printf '%s' 'sk-ant-...' | gh secret set ANTHROPIC_API_KEY
```

Then *Actions > Mentions > Run workflow* runs it once; the log shows `***` for each
topic and the counts per source.

## What to expect

- A scheduled run can start minutes late when GitHub is busy, and a schedule in a
  repository created days ago may take a while to fire at all; `workflow_dispatch` is
  the way to run it meanwhile.
- A repository with no commits for 60 days has its schedules disabled until someone
  touches it.
- In a public repository the workflow's output is public: it shows the counts per
  source, with `***` where the monitor prints a topic's name, never the mentions or
  the credentials.
- A private repository spends about 2 minutes of Actions time per run, around 5800
  minutes a month at this cadence against the 2000 free ones, so a longer interval or
  a public repository (unlimited minutes) is the usual choice.
