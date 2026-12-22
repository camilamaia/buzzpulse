---
name: python-peps
description: Write Python that follows the PEPs (Python Enhancement Proposals), mainly PEP 8 style, PEP 20 Zen of Python, PEP 257 docstrings, and the typing PEPs (484, 526, 563, 585, 604). Use when writing, reviewing, refactoring, or formatting any Python file in this repo, when choosing between two designs, when adding type hints or docstrings, or when asked whether code is "pythonic" or PEP-compliant.
---

# Python PEPs

The PEPs are the standard; this file is the short form. Read the matching reference
before writing the code, not after.

- `references/pep8.md`: layout, imports, naming, and the programming recommendations
  of PEP 8. <https://peps.python.org/pep-0008/>
- `references/pep257.md`: docstring conventions. <https://peps.python.org/pep-0257/>
- `references/typing.md`: type hints across PEP 484, 526, 563, 585, 604, 586, 589, 591,
  544, 673, with what works on the Python version this repo targets.
- `references/pep20.md`: the Zen of Python with a note on how to apply each line.
  <https://peps.python.org/pep-0020/>

## Rules that apply every time

1. **Consistency with the file beats the guide.** PEP 8 opens with it: when the existing
   module does something one way, match it. Do not reformat lines you are not changing.
2. **Layout.** 4-space indentation, no tabs. Lines of at most 79 characters (72 for
   docstrings and comments). Two blank lines around top-level definitions, one between
   methods. Break long lines inside parentheses, and break before binary operators.
3. **Imports.** At the top of the file, one module per line, grouped as standard library,
   third party, local, with a blank line between groups. Absolute imports. No
   `from x import *`.
4. **Naming.** `lowercase_with_underscores` for functions, methods, variables, and
   modules. `CapWords` for classes and exceptions (suffix `Error`). `UPPER_CASE` for
   module constants. One leading underscore for internal names. Never `l`, `O`, or `I`
   as single-letter names.
5. **Comparisons.** `is None` and `is not None`, never `== None`. `if seq:` instead of
   `if len(seq) > 0`. `isinstance(x, T)` instead of `type(x) == T`. No `== True`.
6. **Exceptions.** Catch specific types; bare `except:` only to re-raise. Keep `try`
   blocks to the smallest span that can fail. Derive custom exceptions from `Exception`.
7. **Resources.** `with` for files, sockets, locks, and sessions.
8. **Functions.** Use `def`, not a named `lambda`. Be consistent in returns: if any
   branch returns a value, every branch returns one, with an explicit `return None`.
   Mutable default arguments are never used; default to `None` and create inside.
9. **Strings.** f-strings (PEP 498) for interpolation of values you control. Use
   `.startswith()` and `.endswith()` instead of slicing. Pick one quote style per file.
10. **Docstrings** on every public module, class, and function, following PEP 257:
    triple double quotes, one-line summary in the imperative ("Return", not "Returns"),
    blank line, details. Everything in this repo is written in English: docstrings,
    comments, messages, help strings and documentation.
11. **Type hints** on public function signatures (PEP 484): `list[str]`, `X | None`,
    `collections.abc` for callables and sequences. The modules keep
    `from __future__ import annotations` (PEP 563) so forward references need no quotes;
    on Python 3.12 the same syntax also works at runtime.
12. **Zen checks** (PEP 20) when choosing between designs: explicit over implicit, flat
    over nested, errors never pass silently, one obvious way, and "if the implementation
    is hard to explain, it's a bad idea".

## Tooling

When a formatter or linter is available, run it instead of formatting by hand:
`ruff format` and `ruff check` cover PEP 8 and most of the recommendations; `mypy` or
`pyright` check the type hints. Do not add configuration files the user did not ask for.
`ruff format` follows Black style (88 columns); if the repo adopts it, 88 replaces 79.

## Repo-specific notes

- The code is the `buzzpulse` package under `src/`, declared in `pyproject.toml`, which
  is the single source of truth for the dependencies (`uv.lock` pins them) and for the
  Python floor, 3.12. Do not use syntax newer than 3.12 (no PEP 696 defaults for type
  parameters, no `copy.replace()`).
- Imports between modules are absolute (`from buzzpulse.topics import cli_topic`) and
  nothing edits `sys.path`. A collector runs with `uv run -m buzzpulse.collectors.<source>`
  and the monitor with `uv run buzzpulse`.
- `truststore.inject_into_ssl()` runs at the start of `main()` in `cli.py`, not at
  import time, so the import block stays in PEP 8 order with no `# noqa: E402`.
- UTC is `datetime.UTC` (3.11), not `timezone.utc`.
- Every module names its public interface in `__all__`, and one module holds one
  concept (see the `python-project-structure` and `python-design-patterns` skills).
