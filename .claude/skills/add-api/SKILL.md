---
name: add-api
description: Add a function, class or type to the package's public API with tests and docs, or add a new subpackage. Use when adding or changing anything users import.
argument-hint: '<what to add>'
---

# Add to the public API

Task: $ARGUMENTS

## Decide where it goes

- Core feature of the package: a module in `src/<package>/` (e.g. `parser.py`), exported from
  `src/<package>/__init__.py`.
- A new installer: a module in `src/<package>/installers/` with an options dataclass, pure
  `render_*` functions for any file it writes, and `install_<name>(options, *, runner, platform)`
  that makes every change through the `Runner`. Export it from `installers/__init__.py` and the
  main `__init__.py`, and follow the Safety section of `AGENTS.md`.
- A separate import path (e.g. `<package>.http`): a new subpackage; see below.

Check the existing `__all__` lists first so you don't duplicate an export.

## Write it

- Follow `AGENTS.md`: full type hints (mypy strict), relative imports inside the package, a
  docstring on every public name (first line says what it does; an `Example:` doctest when the
  use isn't obvious).
- Add the name to `__all__` in its module and in every `__init__.py` that re-exports it.
- Validate arguments at the boundary and raise `ValueError` / `TypeError` with a clear message.
- No runtime dependency without asking first.

## Test it

Add or extend `tests/test_<module>.py`, importing from the public API. Cover the normal case,
edge cases (empty input, limits) and every error path (`pytest.raises(..., match=...)`). Use
`parametrize` for tables of cases. Async code: `asyncio.run(...)` in the test, tiny or zero
delays, never real network calls.

## New subpackage

1. Create `src/<package>/<name>/__init__.py` with a module docstring and a non-empty `__all__`.
2. Mention it in `README.md` (usage and project layout).

`scripts/check.py` imports every public subpackage from the built wheel, so nothing else needs
registering.

## Finish

- Add a usage example to `README.md` if it's a headline feature.
- Add a line under **Unreleased** in `CHANGELOG.md` (Added / Changed). Flag renamed or removed
  exports as breaking.
- Run `uv run scripts/check.py` and show the result.
