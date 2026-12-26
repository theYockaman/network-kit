# Agent notes

Guidance for any AI agent working in this repo: a typed Python package published as
`network-kit` (imported as `network_kit`): a CLI and library that set up static IPs, a PXE boot
server, Tailscale, NordVPN, SSH, Python and a Pi-hole + Caddy stack, on Linux, macOS and Windows.
Standard library only.

## Setup and verification

- [uv](https://docs.astral.sh/uv/) manages Python, the virtual environment and the lockfile.
  Python >= 3.11 (`.python-version` pins the development version). Install with `uv sync`.
- Verify every change with `uv run scripts/check.py` (format, lint, mypy, tests, build, then a
  smoke test of the built wheel in a fresh venv). Don't say a change works until it passes. Run
  `uv run ruff format .` first if only formatting fails.
- Faster loops while working: `uv run pytest`, `uv run mypy`, `uv run ruff check .`. Finish with
  `uv run scripts/check.py`.

## Safety

These installers change a machine's network, packages and services. Treat that as the main risk
in this repo.

- **Never run an installer for real while developing**, on your machine or anyone else's. Try
  the CLI only with `--dry-run` (`uv run network-kit install <name> --dry-run ...`), and test
  installers with `tests/fakes.py`'s `FakeRunner`.
- Every command and file write goes through `Runner` (`run`, `write`, `mkdir`, `copy_tree`,
  `chmod`, `powershell`), so `--dry-run` shows exactly what would happen and changes nothing.
  Never call `subprocess`, `open(..., "w")`, `shutil` or `os` file functions from an installer.
- Questions about the machine (`which`, `exists`, `glob`, `capture`, `is_admin`, `url_exists`,
  `fetch_text`) also go through `Runner`, and must be read-only: they run even in a dry run.
- Tests must never touch the real system. `tests/conftest.py` fails any test that starts a
  program other than this Python and points `HOME` at a temp folder; keep it that way. Plan other
  OSes by passing `platform=`, not by running on them.
- Check input before the first change (addresses, interface names, required options), so a bad
  value never leaves a half-configured machine.
- Secrets (Tailscale auth key, NordVPN token, Pi-hole password) are never printed: list them in
  `secrets=` so the runner masks them, and keep them off command lines where the program allows
  it (`Runner.secret_file`, stdin, files with mode 600).
- Ask before changing the network (`static-ip` confirms unless `--yes`); never assume `--yes` in
  the menu or in tests that run without a dry run.

## Layout

- `src/network_kit/installers/<name>.py`: one module per `install <name>`. Each has an
  `<Name>Options` dataclass (defaults are the old Bash scripts'), pure `render_*` functions for
  the files it writes, and `install_<name>(options, *, runner, platform) -> str` that makes the
  changes through the runner and returns a summary. `_packages.py` holds the apt, Homebrew and
  winget steps, and `_pxe_boot.py` the PXE boot menus.
- `src/network_kit/stacks/tailscale-stack/`: package data (compose file, Caddyfile,
  `.env.example`, docs), read with `importlib.resources`. Never add a real `.env` there.
- `src/network_kit/runner.py`: `Runner` echoes each change as `+ <command>` (files as a
  here-document), then makes it, unless `dry_run`. `sudo=True` on a call means "needs root"; the
  runner prefixes `sudo` when it was made with `sudo=True` (Linux and macOS, not root).
- `src/network_kit/platforms.py`: `detect_platform`, `InstallError`, `UnsupportedPlatformError`.
- `src/network_kit/cli.py`: all CLI logic in `run(argv, runner=, prompt=, platform=) -> (code,
  out)`. It never prints or exits itself. Per-installer options are argparse parsers that raise
  instead of exiting. `main()` is the console script; `__main__.py` lets `python -m network_kit`
  work.
- `tests/test_<module>.py`: one pytest file per module. `tests/fakes.py` has `FakeRunner` (probes
  answered from its arguments, side effects recorded, even with `dry_run=False`) and `Prompter`
  (scripted answers).
- `docs/`: feature guides, architecture and troubleshooting.
- `scripts/check.py`: runs every check, then installs the built wheel as a user would and imports
  each public subpackage and runs each console script.

## Code conventions

- Type hints on everything; mypy runs in `--strict` mode over `src`, `tests` and `scripts`.
- Relative imports inside the package (`from ..runner import Runner`), so renaming the package
  doesn't break them.
- Every public module has an `__all__` listing its public names. A name not in `__all__`, or
  starting with `_`, is private.
- Every public function and class gets a docstring whose first line says what it does (Ruff
  enforces Google-style docstrings). Add an `Example:` section with a doctest for anything
  non-obvious; pytest runs doctests, so they must stay correct.
- Prefer small, pure functions. Use `__slots__` and `_private` attributes in classes. Raise
  `InstallError` for anything the user must fix; the CLI turns it into exit code 1.
- Linux and macOS paths are `PurePosixPath`, so plans render the same on any machine.
- Tests cover each installer's exact command list per OS, the rendered files against the text the
  Bash scripts produced, and the error paths. Use `pytest.mark.parametrize` for tables of cases.
- Ruff formatting: double quotes, 100-column lines.

## Public API and subpackages

- Public API is what `__init__.py` and `installers/__init__.py` export in `__all__`.
- Adding a subpackage: create `src/network_kit/<name>/__init__.py` with a non-empty `__all__`.
  `scripts/check.py` imports every public subpackage of the built wheel and fails if one exports
  nothing.
- Removing or renaming an export is a breaking change: note it in `CHANGELOG.md` under
  **Unreleased** and plan a major version bump (minor while below 1.0).

## CLI

- Add an installer: a module in `installers/`, a parser in `_parsers()` and a `case` in
  `_do_install()` in `cli.py`, a row in `INSTALLERS` (menu) and `HELP`, and a page in
  `docs/features/`. Return `(code, message)`; never call `sys.exit` or `print` in `run`.
- Bad options exit 2, unknown commands and installer errors exit 1.
- `--version` reads the installed version with `importlib.metadata.version`, so it always
  matches `pyproject.toml`.
- The console script is declared in `[project.scripts]` in `pyproject.toml`.

## Dependencies

- Keep `dependencies` in `pyproject.toml` empty unless there is a real need; tools go in the
  `dev` dependency group (`uv add --dev <tool>`). Ask before adding a runtime dependency.
- Prefer the standard library (`argparse`, `pathlib`, `ipaddress`, `importlib.resources`, etc.).
- Commit `uv.lock`, and run `uv lock` after editing dependencies (`uv sync --locked` fails
  otherwise).
- mypy is installed from source (`no-binary-package` in `pyproject.toml`) because Windows Smart
  App Control blocks its compiled wheels. Keep it that way.

## Changelog and releases

- User-visible changes get a line under **Unreleased** in `CHANGELOG.md` (Keep a Changelog
  sections: Added, Changed, Fixed, Removed).
- Releases are published locally (there is no release workflow): changelog, `uv version --bump
  <patch|minor|major>`, commit and tag, `uv run scripts/check.py`, `uv publish`,
  `git push --follow-tags`, GitHub release. The `release` skill has the steps. Never publish, tag
  or push without the owner's go-ahead.
