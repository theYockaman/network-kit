# Contributing

1. Fork and clone the repo, then `uv sync` (install [uv](https://docs.astral.sh/uv/) first).
2. Make a branch: `git checkout -b my-change`.
3. Make your change and add tests in `tests/`.
4. Run `uv run scripts/check.py`. It must pass. Never run an installer for real to try a change:
   use `uv run network-kit install <name> --dry-run`, and test with `tests/fakes.py`.
5. Add a line under **Unreleased** in `CHANGELOG.md` if users will notice the change.
6. Open a pull request.
