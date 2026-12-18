---
name: release
description: Release a new version to PyPI from this machine - move changelog entries under a version, bump and tag, build and check, publish, push and create the GitHub release. Publishing only happens on explicit go-ahead.
argument-hint: '<patch|minor|major>'
disable-model-invocation: true
---

# Release

Bump: $ARGUMENTS (if empty, suggest one from the changelog and ask).

There is no release workflow: you publish from this machine. A PyPI version can never be
re-uploaded, so stop and ask before step 5.

## 1. Check the state

- `git status` is clean and the branch is `main` and up to date with its remote.
- A PyPI token is set in `UV_PUBLISH_TOKEN` (check that the variable exists; never print it). If
  not, ask the owner to set it; never handle the token yourself.
- `CHANGELOG.md` has entries under **Unreleased**. If it's empty, list the commits since the last
  tag (`git log $(git describe --tags --abbrev=0)..HEAD --oneline`, or all commits if there is no
  tag) and draft entries for the user to confirm.
- Pick the bump with semver: breaking change → major (minor while below 1.0), new feature →
  minor, fix only → patch.

## 2. Update the changelog

Move the **Unreleased** entries under `## [x.y.z] - YYYY-MM-DD` (today's date), and leave an empty
`## [Unreleased]` above it.

## 3. Bump and tag

```bash
uv version --bump <patch|minor|major>   # updates pyproject.toml and uv.lock
git commit -am "vX.Y.Z"
git tag "v$(uv version --short)"
```

Don't edit the version by hand.

## 4. Verify

Run `uv run scripts/check.py`. It rebuilds `dist/` for the new version and tests the wheel. Stop
if it fails (delete the tag with `git tag -d vX.Y.Z` before fixing).

## 5. Ask, then publish

Show the version, the changelog section, the commits being released and the files in `dist/`.
Only after an explicit yes:

```bash
uv publish
git push --follow-tags
gh release create vX.Y.Z dist/* --title vX.Y.Z --notes "<the changelog section>"
```

Then show the package page: `https://pypi.org/project/<name>/`.
