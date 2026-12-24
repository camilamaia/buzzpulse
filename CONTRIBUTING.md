# Contributing

Thanks for taking the time. Issues and pull requests are welcome, for bugs, a source
that stopped answering, or a collector for a source that is not here yet.

## Set up

You need Python 3.12 or newer and [uv](https://docs.astral.sh/uv/). Clone the
repository and run the tests; uv installs the package and the `dev` group on the first
run:

```sh
git clone https://github.com/camilamaia/buzzpulse.git
cd buzzpulse
uv run pytest
```

To try the monitor against the real sources without writing anywhere, copy
`.env.example` to `.env`, put some terms in it and run `uv run buzzpulse --dry-run`.
The `.env` is in `.gitignore`; keep it, and any service account key, out of commits.

## Before you open a pull request

1. **Tests pass with coverage.** CI runs the suite on Python 3.12, 3.13 and 3.14 and
   fails under 95% coverage, so run it the same way:

   ```sh
   uv run pytest --cov
   ```

   Tests never touch the network. A collector is tested with `urlopen` or the JSON
   GET replaced by a mock that answers what the API would; the run's steps use the
   fakes in `tests/fakes.py`. See [docs/development.md](docs/development.md#tests).

2. **Lint and format are clean.** CI runs both with the ruff that `uv.lock` pins; the
   rules are in `[tool.ruff]` of `pyproject.toml`:

   ```sh
   uv run --only-group lint ruff check
   uv run --only-group lint ruff format --check
   ```

   `ruff format` without `--check` rewrites the files. Docstrings open with a verb.

3. **Bandit finds nothing.** The same scan as the `Bandit` workflow:

   ```sh
   uv run --only-group security bandit -c pyproject.toml -r src
   ```

   A check that is off has its reason in `[tool.bandit]`; add a reason there before
   turning another one off.

4. **The docs say what the code does.** A new variable goes in
   [docs/configuration.md](docs/configuration.md) and in `.env.example`; a change in
   what a collector searches or keeps goes in [docs/sources.md](docs/sources.md); a
   change in a tab, a column or what a run writes goes in
   [docs/spreadsheet.md](docs/spreadsheet.md); a new module goes in the layout in
   [docs/development.md](docs/development.md#layout).
   The overview tab the monitor writes (`overview.py`) describes the sources and the
   columns too, so check it still tells the truth.

5. **The lock file is current.** If you change a dependency in `pyproject.toml`, run
   `uv lock` and commit `uv.lock` with it. CI installs with `--locked`, and the fuzzing
   image installs from it by hash. The image's own packages are pinned by hash too, in
   `.clusterfuzzlite/requirements.txt`, compiled from `requirements.in` with the command
   in that file.

## How the code is organized

One concept per module, every module names its public interface in `__all__`, and the
modules depend in one direction: the command on the run, the run on the tab, the
delivery and the notes, and everything on the topics, the environment and the errors.
Values such as the time zone and the message format are passed around, not kept in
module globals. The layout and the dependency rule are in
[docs/development.md](docs/development.md#layout).

A new collector is one module in `src/buzzpulse/collectors/` that exposes
`fetch(since, ...)`, returns the [normalized record](docs/sources.md#normalized-record),
reuses `http.py`, `rss.py` and `text.py` for what they already do, and runs on its own
through `collectors/cli.py` like the others. Give it a test module of its own and a
section in `docs/sources.md`.

## Security rules

The code follows the OpenSSF secure coding guide for Python; the short version is in
[docs/security.md](docs/security.md). In practice:

- Every network call has a timeout, and RSS goes through the parser that refuses
  `DOCTYPE` and entity declarations.
- External text is neutralized before it reaches the terminal, Slack or the
  spreadsheet, and the spreadsheet receives values as `RAW`.
- Exceptions are specific (`FetchError`, `SlackError`, `ConfigError`) and never pass
  silently.
- No `pickle`, `eval` or subprocess. Secrets are never logged.
- The parsers of external input (the feeds, the text, the messages) have fuzz targets
  in `fuzz/`, which ClusterFuzzLite runs on every pull request; a new kind of input
  gets one too, with a seed in `fuzz/corpus/` (see [docs/fuzzing.md](docs/fuzzing.md)).
- A workflow in `.github/workflows/` pins every action to a commit hash and grants the
  job only the permissions it uses.

The skills in `.claude/skills/` describe these rules and the style guides in detail, for
anyone reviewing with Claude Code.

## Commits

Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/):
`type(scope): description`, in the imperative, with the scope being the module or
area touched. Types are `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`,
`build`, `ci`, `chore` and `revert`. For example:

```
feat(sheets): give every tab its look, link the tabs and describe the Log and State tabs in the overview
fix(sheets): write the formulas with the spreadsheet's locale separators
docs: split the README into the docs folder
```

Commits carry no generated-with lines or AI co-author trailers.

## Reporting a security issue

Please do not open a public issue for a vulnerability. Use GitHub's
[private vulnerability reporting](https://github.com/camilamaia/buzzpulse/security/advisories/new)
for the repository instead. The full policy is in [SECURITY.md](SECURITY.md).

## License

By contributing you agree that your contributions are licensed under the
[MIT License](LICENSE).
