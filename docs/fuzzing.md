# Fuzzing

How the fuzz testing of this repository works: what fuzzing is, how the fuzzer decides
what to try, what a target looks like, what runs on every pull request, what the first
runs found, and how to run it on your machine or add a target.

## The problem it solves

A normal test says "for this input, I expect this output". It covers the inputs
someone thought of. The monitor reads RSS feeds from Google News and Bing, JSON from
several APIs and text written by strangers, and nobody can list in advance every odd
shape a feed can take: an exotic encoding, a date with sixty digits, a link with a stray
`[` in its host.

Fuzzing (fuzz testing) turns the test around: a program generates the inputs, millions
of them, stranger and stranger, and watches whether the code under test breaks. Breaking
means raising an exception that was not expected, hanging, eating memory, or going
against a promise the code makes.

## The loop

The fuzzer starts from a few real examples (the seed corpus), changes them a little
(the mutation), runs the target and looks at what happened. An input that made the code
go somewhere new is kept and mutated further. An input that broke the code is saved as
is, so the failure can be reproduced.

```mermaid
flowchart LR
  seed["Seed corpus<br/>a real feed, a real post"] --> mut["Mutation<br/>flip bytes, duplicate, cut, insert"]
  mut --> run["Run the target<br/>test_one_input(data)"]
  run -->|"no error, nothing new"| mut
  run -->|"no error, but a new path<br/>in the code"| keep["Keep the input<br/>in the corpus"]
  keep --> mut
  run -->|"exception, hang,<br/>broken promise"| crash["Crash<br/>the exact input is saved"]
  classDef bad stroke:#d33,fill:#fdecec,color:#000
  classDef good stroke:#2a8,fill:#e8f7f0,color:#000
  class crash bad
  class keep good
```

This runs thousands of times per second. In the local runs that preceded the
integration, the feed target reached 34,000 executions per second.

## How the fuzzer knows where to look

Flipping bytes at random would be slow. The trick of [libFuzzer](https://llvm.org/docs/LibFuzzer.html),
the engine behind this, is to be guided by coverage: the code under test is
instrumented to report each time a branch (an `if`, an arm of a `try`/`except`, a loop
iteration) runs for the first time. An input that lights a new branch is interesting
and goes into the corpus, even though it broke nothing. The next mutations start from
it.

So the fuzzer learns the structure of the input on its own: that `<item>` opens a
section, that `pubDate` is read as a date, that `encoding=` changes the parser. In
seconds it reaches inputs a person would take hours to think of.

```mermaid
flowchart TB
  subgraph target["The target, instrumented by Atheris"]
    direction LR
    a[parse_xml] --> b{"declared<br/>encoding?"}
    b -->|utf-8| c[ET.fromstring]
    b -->|UTF-7| d["expat raises<br/>ValueError"]
    c --> e["normalize<br/>of each item"]
    e --> f{"pubDate<br/>parses?"}
    f -->|yes| g[record]
    f -->|no| h[ValueError]
  end
  fz[libFuzzer] -.->|"every new branch touched<br/>is a signal"| target
  classDef bad stroke:#d33,fill:#fdecec,color:#000
  class d bad
```

In Python the instrumentation is done by [Atheris](https://github.com/google/atheris),
a library from Google: `atheris.instrument_all()` rewrites the bytecode of the loaded
modules so they report coverage to libFuzzer. The program stays the same; it only gains
the sensors.

## A fuzz target

A target is a small file with one function that takes `bytes` and hands them to the
real code. What makes a target good is being clear about what counts as a bug. The
three targets in `fuzz/` say it in their docstring and in `assert`s.

```python
def test_one_input(data: bytes) -> None:
    """Parse the feed and normalize its items as both collectors would."""
    try:
        root = parse_xml(data)
    except FetchError:
        return  # the parser may refuse: that is its contract, not a bug
    for item in root.findall("./channel/item"):
        try:
            googlenews.normalize(item, "US:en", PATTERN)
            bingnews.normalize(item, "en-US", PATTERN)
        except (ValueError, OverflowError):
            continue  # a malformed item: the collector fails for the run, the monitor logs it


def main() -> None:
    atheris.instrument_all()  # the coverage sensors
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()  # hand control to libFuzzer
```

Any other exception, a hang, memory growing without end or a false `assert` is a bug:
the fuzzer stops and writes the exact input to a `crash-<hash>` file.

| Target | Input | Goes through | Promises checked |
| --- | --- | --- | --- |
| `fuzz_rss_feed` | The body of a search RSS feed | `rss.parse_xml`, `googlenews.normalize`, `bingnews.normalize` | The parser returns the root or raises `FetchError`. No other exception escapes it. |
| `fuzz_text` | One piece of external text (a post, a title, a link) | `one_line`, `strip_html`, `status_text`, `excerpt`, `safe_url`, `title_key`, `_from_b64` | No control character, length within the limit, the excerpt on one line, the URL without Slack delimiters, the title key made of words and single spaces. |
| `fuzz_slack_messages` | Lines: the run's settings, then eleven lines per mention | `slack_messages.normalize`, `build_messages` | Every mention appears exactly once; the link preview only on standalone messages (accounts at the threshold or above); no empty message. |

Each target has a seed corpus in `fuzz/corpus/<target>/`: a Google News feed and a
Bing feed as they really come, a Mastodon status in HTML, two Slack runs. The fuzzer
starts from them instead of from nothing.

The test suite runs each target too, on its seeds and on a few hostile inputs, without
Atheris (`tests/test_fuzz_targets.py`), so a refactor that breaks a target shows up in
`uv run pytest` and not only in the fuzzing job. The `assert` statement is allowed in
`fuzz/`, as in the tests (`[tool.ruff.lint.per-file-ignores]` in `pyproject.toml`).

## What is in the repository

```mermaid
flowchart LR
  subgraph repo[buzzpulse]
    direction TB
    cfl[".clusterfuzzlite/<br/>project.yaml · Dockerfile · build.sh · requirements.txt"]
    fz["fuzz/<br/>fuzz_rss_feed.py · fuzz_text.py · fuzz_slack_messages.py<br/>corpus/ with the seeds"]
    wf[".github/workflows/clusterfuzzlite.yml"]
    tst["tests/test_fuzz_targets.py<br/>each target on its seeds, without Atheris"]
  end
```

- `.clusterfuzzlite/` tells [ClusterFuzzLite](https://google.github.io/clusterfuzzlite/)
  how to build the targets: the language (`python`), the Docker image and the script
  that compiles each target with `compile_python_fuzzer` and zips its seed corpus next
  to it. The base image of [OSS-Fuzz](https://google.github.io/oss-fuzz/) ships Python
  3.11 and the package needs 3.12, so the Dockerfile installs a 3.12 with uv and puts
  it first in the `PATH`, with Atheris and PyInstaller on it. Both images are pinned by
  digest, every package is installed by hash (`requirements.txt`, and `uv.lock` for the
  package's own dependencies), and `.dockerignore` keeps `.env`, `.git` and `.venv` out
  of the image. Dependabot keeps the digests and the hashes current.
- `.github/workflows/clusterfuzzlite.yml` runs the targets for two minutes on every
  pull request that touches the code, the fuzzing or the dependencies (a docs-only pull
  request skips it) and for an hour every Monday, as the section
  [What happens on a pull request](#what-happens-on-a-pull-request) shows.

## From a target to an executable

libFuzzer needs one binary per target that the OSS-Fuzz runner image can execute. The
`build.sh` installs the package and calls `compile_python_fuzzer` for each
`fuzz/fuzz_*.py`, which uses [PyInstaller](https://pyinstaller.org/) to bundle the
interpreter, the package and the target into one file.

```mermaid
flowchart LR
  img["Image<br/>base-builder-python<br/>+ Python 3.12 via uv"] --> pip["pip3 install<br/>the package, from uv.lock by hash"]
  pip --> cpf["compile_python_fuzzer<br/>fuzz/fuzz_rss_feed.py"]
  cpf --> pyi["PyInstaller --onefile<br/>interpreter + buzzpulse + target"]
  pyi --> bin["/out/fuzz_rss_feed.pkg<br/>29 MB"]
  pyi --> wrap["/out/fuzz_rss_feed<br/>a script that preloads<br/>sanitizer_with_fuzzer.so"]
  seeds["fuzz/corpus/fuzz_rss_feed/"] --> zip["/out/fuzz_rss_feed_seed_corpus.zip"]
```

The same happens for the other two targets. The preloaded `.so` brings libFuzzer and
AddressSanitizer (a detector of memory errors in native code, here expat and the C
extensions) into the process.

## What happens on a pull request

```mermaid
sequenceDiagram
  autonumber
  participant GH as GitHub Actions
  participant B as build_fuzzers (action)
  participant R as run_fuzzers (action)
  participant S as Security tab
  GH->>B: pull request opened
  B->>B: docker build with .clusterfuzzlite/Dockerfile
  B->>B: build.sh: 3 targets + corpus into /out
  B-->>GH: /out
  GH->>R: mode code-change, 120 s
  R->>R: libFuzzer runs each target from its seeds
  alt no crash
    R-->>GH: green job
  else crash
    R-->>GH: red job, the input saved as an artifact
    R->>S: results.sarif (upload-sarif)
  end
```

Every Monday the same job runs in batch mode for an hour. The corpus each run leaves
behind goes up as an artifact and the next run starts from it, so the two minutes of a
pull request begin where the last hour stopped instead of at the seeds; the build
itself is always from scratch. The job's token can only read the repository and its workflow runs,
plus write to the Security tab for the SARIF (Static Analysis Results Interchange
Format, the report format the tab reads); no secret of the monitor is available to it.

## What the fuzzer found

Before the integration was opened as a pull request, everything ran locally (Docker,
an emulated amd64 image). In under a second the feed target found the first problem;
after 266,000 executions, the second.

**A declared encoding expat cannot read** (fixed). A feed that declares
`encoding="UTF-7"` makes expat raise `ValueError` ("multi-byte encodings are not
supported"); an encoding that does not exist raises `LookupError`. `parse_xml` only
turned the two parse errors into `FetchError`, so the parser's contract (the root, or
`FetchError`) leaked.

```mermaid
flowchart LR
  in["#60;?xml encoding=#34;UTF-7#34;?#62;"] --> p[parse_xml]
  p --> ex[expat]
  ex -->|before| v["ValueError escapes<br/>to the collector"]
  ex -->|after| f["FetchError:<br/>invalid XML: multi-byte encodings"]
  classDef bad stroke:#d33,fill:#fdecec,color:#000
  classDef good stroke:#2a8,fill:#e8f7f0,color:#000
  class v bad
  class f good
```

The fix is one line, `except (ExpatError, ParseError, ValueError, LookupError)`, with
two regression cases in `tests/test_collectors.py`.

**A date too far** (a follow-up). A `pubDate` with a sixty-digit year makes
`parsedate_to_datetime` raise `OverflowError`, not `ValueError`. The monitor already
catches any error of one collector and records it in the Log tab, so this does not end
the run; it ends that collector for that run. The target tolerates this class of error
in its item stage, and the cleanup is for another change: `normalize` raising
`FetchError` for a malformed item, and a helper for the stray `[` that `urlparse`
refuses.

After the fix, the three targets ran 150 seconds each with no crash: 5.2 million
executions on the feed, 1 million on the text, 322,000 on the Slack messages.

## Where the Scorecard comes in

The Fuzzing check of the [OpenSSF Scorecard](https://scorecard.dev/) is what started
this. It runs nothing: it looks for evidence that the project is fuzzed. Two signals
count here, and both now exist.

```mermaid
flowchart LR
  sc[Scorecard] --> q1{"Is there a<br/>.clusterfuzzlite/Dockerfile?"}
  sc --> q2{"Does a .py file<br/>import atheris?"}
  sc --> q3{"Is the repository<br/>in the OSS-Fuzz list?"}
  q1 -->|yes| ok["Fuzzing: 10/10"]
  q2 -->|yes| ok
  q3 -->|"no, and it does not need to be"| x["does not count"]
  classDef good stroke:#2a8,fill:#e8f7f0,color:#000
  class q1,q2 good
```

OSS-Fuzz itself only takes projects with a large user base. ClusterFuzzLite is the
same infrastructure running on the repository's own GitHub Actions, and the Scorecard
recognizes it.

## Running it locally

You need Docker and a checkout of [OSS-Fuzz](https://github.com/google/oss-fuzz), whose
helper builds the image of `.clusterfuzzlite/`, checks the targets and runs one. The
images are amd64, so on an Apple Silicon Mac Docker has to be told to use that
platform:

```sh
export DOCKER_DEFAULT_PLATFORM=linux/amd64
python infra/helper.py build_fuzzers --external /path/to/buzzpulse
python infra/helper.py check_build --external /path/to/buzzpulse
python infra/helper.py run_fuzzer --external /path/to/buzzpulse fuzz_rss_feed -- -max_total_time=60
```

A crash leaves a `crash-<hash>` file in `build/out/<project>/` of the OSS-Fuzz checkout;
the bytes in it are the input, and `test_one_input(open(path, "rb").read())` in a
Python shell reproduces it without the fuzzer.

## Adding a target

A new kind of external input (a new collector's response, a new format of a cell)
gets a target of its own:

1. `fuzz/fuzz_<what>.py`, with `test_one_input(data: bytes)` and `main()` like the
   three existing ones. The docstring says what the input is and what counts as a bug;
   the promises go in `assert`s. The function must not touch the network: stub what
   would (see `no_lookup` in `fuzz_slack_messages.py`).
2. One or two real inputs in `fuzz/corpus/fuzz_<what>/`.
3. Its line in the `TARGETS` of `tests/test_fuzz_targets.py`, which also checks that
   every target has a seed.

The `build.sh` picks up every `fuzz/fuzz_*.py` on its own.

## Glossary

| Term | Meaning |
| --- | --- |
| fuzz target | A function that takes bytes and hands them to the real code; what the fuzzer calls millions of times. |
| corpus | The inputs the fuzzer keeps because each one exercises something different. It starts with the seeds. |
| libFuzzer | The fuzzing engine of the LLVM project: it mutates inputs, measures coverage and saves crashes. |
| Atheris | The bridge between Python and libFuzzer: it instruments the bytecode and exposes `Setup` and `Fuzz`. |
| AddressSanitizer | A detector of memory errors in native code (here expat and the C extensions). In pure Python it rarely speaks, but it comes for free. |
| OSS-Fuzz | Google's service that fuzzes widely used open source projects, for free, on its infrastructure. |
| ClusterFuzzLite | The same infrastructure packaged to run in a project's own CI, on GitHub Actions. |
| SARIF | Static Analysis Results Interchange Format, the report format the GitHub Security tab reads; Bandit, the Scorecard and now the fuzzer write it. |
