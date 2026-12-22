# PEP 20: The Zen of Python

By Tim Peters. `python -c "import this"` prints it. <https://peps.python.org/pep-0020/>

Each line is followed by how to apply it when writing or reviewing code.

1. **Beautiful is better than ugly.** Readability is a feature, not polish.
2. **Explicit is better than implicit.** Name the dependency, pass the argument, state
   the encoding. No magic through globals or import side effects.
3. **Simple is better than complex.** The smallest design that solves today's problem.
4. **Complex is better than complicated.** When complexity is required, keep it
   structured and explainable, not tangled.
5. **Flat is better than nested.** Return early, split functions, avoid deep `if` trees
   and nested comprehensions.
6. **Sparse is better than dense.** One statement per line; do not pack tricks into a
   single expression.
7. **Readability counts.** Optimize for the reader, who is usually you in six months.
8. **Special cases aren't special enough to break the rules.** Follow the conventions
   even when a shortcut is tempting.
9. **Although practicality beats purity.** But do not contort code to satisfy a rule
   when the practical choice is clearer. PEP 8 says the same: know when to be
   inconsistent.
10. **Errors should never pass silently.** No bare `except: pass`. Log or raise.
11. **Unless explicitly silenced.** `contextlib.suppress(SpecificError)` with a comment
    saying why is the explicit form.
12. **In the face of ambiguity, refuse the temptation to guess.** Validate input; raise
    on unexpected shapes instead of coercing.
13. **There should be one, and preferably only one, obvious way to do it.** Use the
    idiom the standard library already provides (`pathlib`, `dataclasses`,
    `enumerate`, `zip`, `dict.get`) instead of reinventing it.
14. **Although that way may not be obvious at first unless you're Dutch.** Guido van
    Rossum's humor; read as "learn the idioms".
15. **Now is better than never.** Ship the working version.
16. **Although never is often better than *right* now.** Do not ship the hack that will
    need undoing. YAGNI applies to abstractions too.
17. **If the implementation is hard to explain, it's a bad idea.** Rewrite until the
    docstring is short.
18. **If the implementation is easy to explain, it may be a good idea.** Necessary but
    not sufficient.
19. **Namespaces are one honking great idea, let's do more of those!** Modules and
    classes over prefixes; no `from x import *`.
