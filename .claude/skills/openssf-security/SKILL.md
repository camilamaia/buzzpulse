---
name: openssf-security
description: Apply the OpenSSF (Open Source Security Foundation) secure coding rules for Python and the OpenSSF Concise Guide for Developing More Secure Software. Use when writing, reviewing, or refactoring Python code in this repo (the buzzpulse package: collectors, sinks, the monitor), when handling secrets, network calls, subprocess, logging, file or archive handling, deserialization, or randomness, when writing or changing a GitHub Actions workflow in .github/workflows (action pinning, token permissions), and when asked about the project's security posture, dependencies, or release hygiene.
---

# OpenSSF security

Two official OpenSSF sources back this skill. Read the matching reference before
writing or reviewing code; do not work from memory.

- `references/python-rules.md`: the 50 rules of the OpenSSF Secure Coding Guide for
  Python (pyscg-0001 to pyscg-0056), grouped by topic, each with its one-line rule and
  the link to the full rule with compliant and non-compliant examples.
  Source: <https://github.com/ossf/python-secure-coding-guide>
- `references/project-practices.md`: the OpenSSF Concise Guide for Developing More
  Secure Software, the project-level checklist (dependencies, CI, secrets, releases).
  Source: <https://best.openssf.org/Concise-Guide-for-Developing-More-Secure-Software>

## When writing or changing code

Run through this list before finishing. Each item names the rule to read for detail.

1. **Untrusted input never reaches an interpreter.** No f-strings or `.format()` built
   from external text used as a template (pyscg-0008). No `shell=True`, no string-built
   commands; prefer `pathlib`/`shutil` over subprocess (pyscg-0009). Parameterized SQL
   only (pyscg-0010).
2. **Validate with allow lists, after canonicalizing.** Normalize encoding and paths
   first, then validate against what is allowed, never against a list of what is
   forbidden (pyscg-0044, pyscg-0045, pyscg-0047).
3. **Secrets come from the environment, never from code.** Read tokens from `.env` or
   the process environment, fail clearly when missing, never commit them (pyscg-0041).
   `.env` stays in `.gitignore`; `.env.example` holds only placeholder values.
4. **Logs are safe.** No tokens, passwords, or personal data in logs (pyscg-0019).
   Strip `\r` and `\n` from external text before logging it; post titles, usernames and
   URLs from the collectors are untrusted (pyscg-0022). Error messages shown outward do
   not leak internals (pyscg-0050).
5. **Exceptions are specific and never silent.** Catch the narrowest type, handle or
   re-raise with `raise ... from err`, no bare `except:` and no `except Exception: pass`
   (pyscg-0014, pyscg-0015, pyscg-0016). No `return`/`break` inside `finally`
   (pyscg-0028). State is restored on failure (pyscg-0052).
6. **Resources are released.** Use `with` for files, sockets, sessions, temp files
   (pyscg-0035, pyscg-0051). Every network call has an explicit timeout.
7. **Deserialization is safe.** Never `pickle.load`, `yaml.load` without `SafeLoader`,
   or `eval` on external data; `json` is fine (pyscg-0023). Archives are checked for path
   traversal and size before extraction (pyscg-0012).
8. **Randomness and crypto use the right module.** `secrets` or `os.urandom` for anything
   security related, never `random` (pyscg-0038).
9. **No `assert` for runtime checks.** Assertions can be disabled with `-O`
   (pyscg-0037). Check return values and `None` explicitly (pyscg-0034, pyscg-0036).
10. **Concurrency is bounded.** Thread pools have a fixed size, tasks can be interrupted,
    and task failures are surfaced (pyscg-0024, pyscg-0025, pyscg-0030).
11. **Regular expressions on untrusted input are anchored and linear.** Follow the OpenSSF
    guide on regular expressions: anchor with `\A` and `\Z` (not `$`, which allows a
    trailing newline), avoid nested quantifiers, and use `re.fullmatch` for validation.
    <https://best.openssf.org/Correctly-Using-Regular-Expressions>
12. **Downloaded code is verified before it runs** (pyscg-0056). Dependencies are pinned
    and come from the expected registry.

## When writing or changing a GitHub Actions workflow

Two rules, with no exception, for every file in `.github/workflows/`. Confirmed by the
owner on 2026-12-22.

1. **Every action is pinned to a full commit hash, never a tag or a branch.** Tags
   move; a hash does not (OpenSSF guide, item 15, and the Scorecard `Pinned-Dependencies`
   check). Write the version as a trailing comment so a reader and Dependabot know what
   the hash is:

   ```yaml
   - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
   ```

   To find the hash of a release tag, resolve the tag through the API, dereferencing an
   annotated tag to its commit, and use the result as is. Do not copy a hash from
   memory or from another project. Never `@main`, `@v7`, or `@v7.0.1` alone:

   ```sh
   gh api repos/<owner>/<repo>/git/ref/tags/<tag> --jq '[.object.type,.object.sha]|join(" ")'
   # if the type is "tag": gh api repos/<owner>/<repo>/git/tags/<sha> --jq .object.sha
   ```

   `.github/dependabot.yml` covers `github-actions` in `/`, so a new workflow is kept
   current without any change there.

2. **The token gets the minimum permission, and only where it is used.** `permissions: {}`
   at the workflow level, always, and an explicit map on each job with only what its
   steps need (Scorecard `Token-Permissions` check). Never `write-all`, `read-all`, or a
   missing `permissions` key. A job that only runs code on a checkout gets
   `contents: read`; a step that needs more (`security-events: write` to upload SARIF,
   `id-token: write` to publish Scorecard results) gets a comment saying which step
   needs it. The checkout does not keep the token: `persist-credentials: false`.

Also, as in the existing workflows: a comment at the top of the file saying what the
workflow does and what it reads, `timeout-minutes` on every job, secrets passed through
`env` and never interpolated into `run:` scripts, and a `concurrency` group when two
runs must not overlap. Models to copy: `mentions.yml` and `scorecard.yml`.

## When reviewing

Report each finding as `pyscg-NNNN` plus the file and line, say what input could trigger
it, and point to the compliant example in the rule. Prefer a fix over a warning.

## When asked about the project's security posture

Use `references/project-practices.md`. For a repo like this one the practices that
matter first are: no secrets in the repo and a secret scanner, dependency pinning plus
vulnerability monitoring (Dependabot or `pip-audit`) with a short cooldown before
upgrades, a `SECURITY.md` with a contact, protected main branch with review, tests
that include negative cases, and a fuzz target in `fuzz/` for every parser of external
input (ClusterFuzzLite runs them; `assert` is allowed there, as in the tests).
