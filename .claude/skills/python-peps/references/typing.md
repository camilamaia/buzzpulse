# Type hints: PEP 484 and the PEPs that extend it

Primary sources:

- PEP 484 Type Hints <https://peps.python.org/pep-0484/>
- PEP 526 Variable Annotations <https://peps.python.org/pep-0526/>
- PEP 563 Postponed Evaluation of Annotations <https://peps.python.org/pep-0563/>
- PEP 585 Builtin generics (`list[int]`) <https://peps.python.org/pep-0585/>
- PEP 604 Union as `X | Y` <https://peps.python.org/pep-0604/>
- PEP 586 Literal, PEP 589 TypedDict, PEP 591 Final, PEP 544 Protocol, PEP 673 Self,
  PEP 612 ParamSpec, PEP 695 type parameter syntax (3.12).
- The typing spec that consolidates them: <https://typing.python.org/en/latest/spec/>

## Version gate for this repo

The `buzzpulse` package requires Python 3.10 or newer (`requires-python` in
`pyproject.toml`; `truststore` 0.9 is what sets the floor). That gives:

| Feature | PEP | Needs |
| --- | --- | --- |
| `list[str]`, `dict[str, int]`, `tuple[int, ...]` | 585 | 3.9 at runtime |
| `X \| None` in annotations | 604 | 3.10 at runtime; the modules also use `from __future__ import annotations` |
| `X \| Y` inside `isinstance` or at runtime | 604 | 3.10, available; the code still writes `isinstance(x, (A, B))` |
| `typing.Self` | 673 | 3.11, or `typing_extensions`: not available |
| `match` statement | 634 | 3.10, available but unused so far |
| `class Foo[T]:` syntax | 695 | 3.12, not available |

Every module that uses modern annotation syntax starts with
`from __future__ import annotations` (PEP 563). It makes annotations strings, so they
are never evaluated at runtime and forward references need no quotes.

## PEP 484 essentials

- Annotate public function signatures: parameters and return type. `-> None` for
  functions that return nothing.
- `Optional[X]` and `X | None` mean the same thing; PEP 484 requires the `None` to be
  explicit, so `def f(x: int = None)` is wrong. Write `x: int | None = None`.
- `Any` disables checking for that value. Use it only at the boundary with untyped data
  and narrow immediately.
- Prefer abstract collection types for parameters and concrete ones for returns:
  `Iterable[str]` or `Sequence[str]` in, `list[str]` out. Import them from
  `collections.abc` (PEP 585), not from `typing`.
- `Mapping[str, Any]` for read-only dicts in parameters; `dict[str, Any]` when the
  function mutates or returns it.
- `Callable[[int, str], bool]` from `collections.abc`.
- Type aliases are plain assignments at module level: `Row = dict[str, object]`. Mark
  them `TypeAlias` (PEP 613) when the right side could be mistaken for a value.
- Generic functions use `TypeVar`: `T = TypeVar("T")`.
- `@overload` describes functions whose return type depends on argument types; the
  implementation comes last without `@overload`.
- `cast(T, value)` is a no-op at runtime; use it to tell the checker something it cannot
  infer, with a comment saying why.
- `# type: ignore[code]` with the error code, never a bare `# type: ignore`.
- Stub files `.pyi` hold annotations for modules you cannot edit.

## PEP 526 variable annotations

```python
count: int = 0
names: list[str] = []
timeout: float  # declared, assigned later
```

Class-level annotations without a value declare instance attributes for checkers and
`dataclasses`. `ClassVar[int]` marks a class attribute. `Final` (PEP 591) marks a
constant: `MAX_RETRIES: Final = 3`.

## Useful constructs from the later PEPs

- `Literal["asc", "desc"]` (PEP 586) for a fixed set of string or int values.
- `TypedDict` (PEP 589) for JSON-shaped dicts with known keys, such as API responses:

  ```python
  class Post(TypedDict):
      id: str
      text: str
      url: str
      followers: int
  ```

  Use `total=False` or `NotRequired[...]` (PEP 655) for optional keys.
- `Protocol` (PEP 544) for structural typing: any object with a `fetch(days: int) ->
  list[Post]` method satisfies a `Collector` protocol without inheriting from it.
- `@dataclass` (PEP 557) for plain records with annotations; `frozen=True` when the
  record should not change; `slots=True` from 3.10.
- `TypeGuard[T]` (PEP 647) for functions that narrow a type for the checker.

## Style (from PEP 8 and PEP 484)

- `x: int`, not `x : int`; spaces around `=` when there is both an annotation and a
  default: `def f(x: int = 0) -> None:`.
- Keep annotations readable; if a signature does not fit on one line, put each
  parameter on its own line with a trailing comma.
- Annotate incrementally. A module with a few annotated functions is fine; a module
  where annotations are wrong is not. Run `mypy` or `pyright` when adding them.
