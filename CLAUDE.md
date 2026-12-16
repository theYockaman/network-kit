# Claude Code

@AGENTS.md

`AGENTS.md` above holds the conventions shared with other agents and is the source of truth: when a
convention changes, update it, not this file.

## Skills

Project skills live in `.claude/skills/`. Use them for these jobs instead of improvising:

- `/add-api`: add a function or class to the public API, or add a new subpackage.
- `/add-cli-command`: add a command to the CLI. Delete this skill if the package has no CLI.
- `/release`: prepare and publish a release. It only runs when asked, and asks before publishing.

## Done means

1. `uv run scripts/check.py` passes. Show the result. If it fails, fix the cause; never loosen a
   Ruff rule, test or mypy setting to get it green.
2. Tests for the change are in the same commit.
3. `README.md` matches the code: usage examples, the commands table and the project layout.
4. User-visible changes have a line under **Unreleased** in `CHANGELOG.md`.
5. Say what you didn't do or couldn't verify.

## Git and pull requests

- Never commit to `main`. Work on a branch named for the change (`feature/<name>`,
  `fix/<name>`), push it and open a pull request when asked. **Never approve or merge it**: the
  owner reviews and merges.
- Stage the files you changed by name. Never commit build output, coverage or installed packages.
- A pull request says what changed, the checks you ran with their results, and what's not done.
- Don't commit, push, tag or publish unless asked.

## Ask first

- Adding a runtime dependency.
- Removing or renaming a public export (a breaking change).
- Publishing, tagging or pushing a release.
