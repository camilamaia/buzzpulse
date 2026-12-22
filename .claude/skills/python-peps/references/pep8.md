# PEP 8: Style Guide for Python Code

Condensed from <https://peps.python.org/pep-0008/> (van Rossum, Warsaw, Coghlan). The
section names follow the PEP so the full text is easy to find.

## A foolish consistency is the hobgoblin of little minds

Consistency within a project beats the guide, consistency within a module beats the
project, consistency within a function beats the module. Good reasons to ignore a rule:
applying it makes the code less readable, the surrounding code already breaks it, the
code predates the rule, or the code must run on older interpreters.

## Code layout

- **Indentation**: 4 spaces per level. Never tabs, never mixed.
- **Continuation lines** align with the opening delimiter, or use a hanging indent
  with nothing on the first line and an extra level to distinguish from the body:

  ```python
  result = some_function(
      first_argument,
      second_argument,
  )
  ```

- **Maximum line length**: 79 characters for code, 72 for docstrings and comments. A
  team may agree on up to 99 for code if comments and docstrings stay at 72. Wrap long
  lines inside parentheses, brackets, or braces instead of backslashes. Backslashes are
  acceptable for `with` statements on older versions and for `assert`.
- **Binary operators**: break the line before the operator (Knuth style):

  ```python
  income = (gross_wages
            + taxable_interest
            - student_loan_interest)
  ```

- **Blank lines**: two around top-level function and class definitions, one around
  methods inside a class. Blank lines sparingly inside functions to mark logical
  sections. Control-L form feeds are allowed as section markers.
- **Source file encoding**: UTF-8, no encoding declaration needed. Identifiers in
  ASCII, English words where possible.
- **Imports**:
  - one per line (`import os` then `import sys`; `from subprocess import Popen, PIPE`
    is fine),
  - at the top of the file after the module docstring and `__future__` imports, before
    module globals,
  - grouped standard library, related third party, local, with a blank line between
    groups,
  - absolute imports; explicit relative imports are acceptable inside packages,
  - never `from module import *`.
- **Module-level dunder names** (`__all__`, `__version__`) go after the module docstring
  and before imports, except `from __future__` imports which come first.

## String quotes

Single and double quotes are the same; pick one and stick to it within a file. When a
string contains the chosen quote, switch to the other instead of escaping. Triple
double quotes for docstrings (PEP 257).

## Whitespace in expressions and statements

Avoid extraneous whitespace:

- immediately inside parentheses, brackets, or braces: `spam(ham[1], {eggs: 2})`,
- between a trailing comma and a closing parenthesis: `foo = (0,)`,
- before a comma, semicolon, or colon,
- before the open parenthesis of a call or the open bracket of an index: `spam(1)`,
  `dct['key']`,
- more than one space around an assignment to align it with others.

Slices treat the colon as a binary operator with equal spacing on both sides:
`ham[lower + offset : upper + offset]`, `ham[1:9]`.

Surround these with a single space on each side: assignment (`=`, `+=`), comparisons
(`==`, `<`, `in`, `is`), booleans (`and`, `or`, `not`). Add whitespace around the
operators with the lowest priority: `x = x*2 - 1`, `c = (a+b) * (a-b)`.

No spaces around `=` for keyword arguments and unannotated defaults: `f(real=1.0)`.
With an annotation, spaces around `=`: `def f(x: int = 0) -> None`. Function
annotations use the normal colon rule and spaces around `->`.

Compound statements on one line are discouraged: not `if x: do()`, not
`do_one(); do_two()`.

## When to use trailing commas

Mandatory for a one-element tuple `(1,)`. Otherwise use them when each item is on its own
line and the closing bracket is on the next line, so version control diffs stay small.

## Comments

Complete sentences, capitalized first word, two spaces after a period in block comments
is historical and optional. Keep comments up to date; a wrong comment is worse than
none. Block comments are indented with the code and start with `# `. Inline comments
are separated by at least two spaces and are used sparingly; do not state the obvious
(`x = x + 1  # Increment x`).

## Documentation strings

See PEP 257. Write docstrings for all public modules, functions, classes, and methods.
Non-public methods get a comment after the `def` line instead.

## Naming conventions

Overriding principle: names that are part of the public API reflect usage, not
implementation.

| Kind | Style | Example |
| --- | --- | --- |
| Package, module | short `lowercase`, underscores only if they help | `collectors`, `bingnews` |
| Class, exception | `CapWords`; exceptions end in `Error` | `SlackSink`, `CollectorError` |
| Type variable | `CapWords`, short | `T`, `AnyStr` |
| Function, method, variable | `lowercase_with_underscores` | `fetch_posts` |
| Constant | `UPPER_CASE_WITH_UNDERSCORES` at module level | `MAX_RETRIES` |
| First argument | `self` for instance methods, `cls` for class methods | |
| Internal | one leading underscore `_helper` | |
| Keyword clash | one trailing underscore `class_` | |
| Name mangling | two leading underscores, only to avoid subclass clashes | `__slots` |

Never use `l` (lowercase el), `O` (uppercase oh), or `I` (uppercase eye) as single
character names. Function and variable names are lowercase even when wrapping a
`mixedCase` library, unless the surrounding code already uses `mixedCase`.

Public attributes have no leading underscore. If a public attribute later needs logic,
turn it into a property; do not expose getters and setters. Avoid public names that
clash with keywords by appending an underscore.

Design for inheritance: decide whether each attribute is public or non-public; when in
doubt make it non-public, since making it public later is cheap.

Interface names: a module may declare `__all__`. Names the module uses internally but
does not export get a leading underscore.

## Programming recommendations

- Code in a way that does not disadvantage other implementations (PyPy, Jython): do not
  rely on CPython's in-place string concatenation optimization in loops; use
  `''.join(parts)`.
- Comparisons to singletons use `is` / `is not`: `if x is None`. Never `== None`.
  Beware `if x` when you mean `if x is not None` and `x` may be falsy (0, empty list).
- `is not` as one operator: `if x is not None`, not `if not x is None`.
- Implement all six rich comparisons or use `functools.total_ordering`.
- Bind a function to a name with `def`, not `f = lambda x: 2*x`, so tracebacks show the
  name.
- Derive exceptions from `Exception`, not `BaseException`. Design exception hierarchies
  around what the caller does with them. Use exception chaining `raise X from Y`
  deliberately; `raise X from None` only when the original is irrelevant.
- Catch specific exceptions. A bare `except:` catches `SystemExit` and
  `KeyboardInterrupt`; use it only to log and re-raise. `except Exception:` is the
  minimum when you must catch everything else.
- Keep `try` clauses to the minimum amount of code that can raise, so bugs are not
  masked:

  ```python
  try:
      value = collection[key]
  except KeyError:
      return key_not_found(key)
  else:
      return handle_value(value)
  ```

- Use `with` or `try/finally` for resources whose lifetime is local to a block. Context
  managers are entered through dedicated functions or methods when they do more than
  acquire and release.
- Be consistent in return statements: either all branches return an expression or none
  do; write `return None` explicitly where a value is expected.
- Use `''.startswith()` and `''.endswith()` instead of slicing for prefix and suffix
  checks.
- Use `isinstance(obj, int)` for type comparisons, not `type(obj) is int`.
- For sequences (strings, lists, tuples), use the fact that empty ones are false:
  `if not seq:`.
- Do not write string literals that rely on trailing whitespace.
- Do not compare booleans to `True` with `==` or `is`: `if greeting:`.
- Avoid flow-control statements (`return`, `break`, `continue`) inside `finally`, since
  they cancel the active exception (Python 3.14 warns on this).

## Function annotations and variable annotations

Follow PEP 484 and PEP 526 syntax. A single space after the colon, none before:
`code: int`, `class Point: coords: tuple[int, int]`. Spaces around `=` when combining an
annotation with a default. Do not write `x : int`.

Annotations are not required in the standard library's style guide, but when a module
uses them, use them consistently. Type comments (`# type:`) are the legacy form.
