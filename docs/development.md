# Development

How to set up, what to check before a pull request and how to write commits are in
[CONTRIBUTING.md](../CONTRIBUTING.md). This file is the reference it points to.

## Tests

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
coverage badge in the README comes from.

The fuzz targets in `fuzz/` are the other kind of test: each one takes one kind of
external input (a search RSS feed, a piece of text, the mentions of a run), feeds it to
the code that parses it and states what that code promises as assertions.
[ClusterFuzzLite](https://google.github.io/clusterfuzzlite/) runs them under
[Atheris](https://github.com/google/atheris) and AddressSanitizer on every pull request
that touches the code and once a week (`.github/workflows/clusterfuzzlite.yml`); the suite runs each one on
its seed corpus (`fuzz/corpus/`) and a few hostile inputs, without Atheris, in
`tests/test_fuzz_targets.py`. How fuzzing works, how to run it on your machine and how
to add a target are in [Fuzzing](fuzzing.md).

## Style

The lint rules live in `[tool.ruff]` of `pyproject.toml`: the `E`, `F`, `W`, `N`, `B`,
`D`, `UP`, `BLE` and `S` rule sets at 100 columns, with `S310` and `S314` off for the
reasons `[tool.bandit]` gives for the same checks, `assert` and docstrings not required
in the tests, and `.claude` excluded so the skills keep quoting code as it is. The
`Lint` workflow (`.github/workflows/lint.yml`) runs the rules and the format check on
every push to main and every pull request, with the ruff that `uv.lock` pins in the
`lint` dependency group. The same two checks, without installing anything in the
repository:

```sh
uvx ruff check
uvx ruff format --check
```

`uvx ruff format` rewrites the files; docstrings open with a verb, as PEP 257 asks.

The skills in `.claude/skills/` guide code review against the
[security rules](security.md), against PEPs 8, 20, 257 and 484, and against the
project structure and design pattern guides (one concept per file, explicit
`__all__`, single responsibility, no hidden state).

## Layout

```
pyproject.toml          the package: metadata, dependencies, the buzzpulse command, pytest, coverage, Bandit and ruff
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
  judge.py              the model that reads each new mention and says whether it is about the topic
  dropped.py            the dropped tab of a topic: what the judge left out, with the reason
  delivery.py           the Slack step: which rows go, and the record in column O
  overview.py           the readers' note in the overview tab
  style.py              the look of the tabs: frozen header, widths, banding, formats
  runlog.py, state.py   the Log tab; the State tab with the X cursor
  collectors/           one module per source, each runs on its own and exposes fetch(since, ...);
                        http.py, rss.py, text.py and cli.py are what they share
  sinks/                slack.py sends; slack_messages.py writes the messages
tests/                  pytest, one module per module of the package, without the network: uv run pytest;
                        fakes.py the spreadsheet and Slack in memory, conftest.py the fixtures
fuzz/                   the fuzz targets, one per kind of external input, and corpus/ with a seed corpus per target
.clusterfuzzlite/       how ClusterFuzzLite builds the targets: the image (pinned by digest), the build script, the language, the packages of the image pinned by hash
docs/                   this documentation
.github/workflows/      the scheduled run on GitHub Actions, the tests, the lint, the Bandit scan, the fuzzing and the Scorecard analysis
.claude/skills/         review skills: openssf-security, python-peps, python-project-structure,
                        python-design-patterns, python-testing-patterns and conventional-commit
```

The modules depend in one direction: the command on the run, the run on the tab, the
delivery and the notes, those on the rows, the clock, the sheets, the collectors and the
sinks, and everything on the topics, the environment and the errors. Nothing edits
`sys.path`, every module names its public interface in `__all__`, and the time zone and
the message format are values passed around (`clock.Zone`, `slack_messages.Formatter`),
not module globals.

```mermaid
flowchart TD
    cli["cli.py<br/>the command"] --> monitor["monitor.py<br/>one run"]
    monitor --> collectors["collectors/<br/>one module per source"]
    monitor --> judge["judge.py"]
    monitor --> merge["merge.py<br/>what changes in a tab"]
    monitor --> tab["tab.py"]
    monitor --> dropped["dropped.py"]
    monitor --> delivery["delivery.py<br/>the Slack step"]
    monitor --> runlog["runlog.py"]
    monitor --> state["state.py"]
    monitor --> overview["overview.py<br/>the readers' note"]
    tab --> rows["rows.py<br/>the columns and the score"]
    merge --> rows
    delivery --> rows
    delivery --> sinks["sinks/<br/>Slack and its messages"]
    tab --> look["style.py<br/>the look of the tabs"]
    dropped --> look
    runlog --> look
    state --> look
    overview --> look
    look --> sheets["sheets.py<br/>the Sheets API"]
    tab --> sheets
    delivery --> sheets
    rows --> clock["clock.py<br/>the time zone"]
```

A module in the diagram only imports modules below it. `overview.py` also reads the
collectors' settings (editions, markets, instances, forums) and the judge's model, to
write them in the note.
