# Security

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

- [ClusterFuzzLite](https://google.github.io/clusterfuzzlite/), the fuzzing of OSS-Fuzz
  on GitHub Actions, runs the fuzz targets of `fuzz/` under
  [Atheris](https://github.com/google/atheris) and AddressSanitizer on every pull
  request that touches the code and once a week (`.github/workflows/clusterfuzzlite.yml`; `.clusterfuzzlite/`
  says how they are built: the base image and the uv image pinned by digest, every
  package installed by hash, no secret in the image). A target takes one kind of
  external input (a search RSS feed, a piece of text, the mentions of a run) and feeds
  it to the code that parses it, with what that code promises stated as assertions: a
  crash, a hang or a broken promise fails the job, with the input that caused it as an
  artifact, and the report goes to the Security tab. The test suite runs each target on
  its seed corpus too. How all of it works, with diagrams, is in [Fuzzing](fuzzing.md).
- The GitHub Actions workflows pin every action to a commit hash and give the job's
  token the least it needs (see [GitHub Actions](github-actions.md)).
- The repository itself is checked by the
  [OpenSSF Scorecard](https://scorecard.dev/viewer/?uri=github.com/camilamaia/buzzpulse)
  (`.github/workflows/scorecard.yml`), once a week and on every push to `main`. It
  publishes the score behind the badge in the README and sends the report to the
  Security tab.

The `openssf-security` skill in `.claude/skills/` guides code review against these
rules; see [Development](development.md#style).
