# Contributing

## Layout

| Path | What lives there |
|---|---|
| `ubuntu/` | CLI (`bin/`), installers (`lib/install/`), system installer (`install.sh`), tests |
| `macos/`, `windows/` | Per-OS CLIs and the tailscale-stack installers |
| `stacks/` | Docker Compose stacks shared by every OS |
| `docs/` | Project documentation (feature guides, architecture, troubleshooting) |

## Adding an installer

1. Create `ubuntu/lib/install/<name>.sh`. Support `--help` and `--dry-run`, and make it safe to re-run.
2. Add an `install_<name>` function in `ubuntu/bin/network-utility`, a menu entry, a case in `run_command`, and a line in `show_help`.
3. Add a test in `ubuntu/tests/` and a page in `docs/features/<name>.md`.
4. Update `CHANGELOG.md`.

## Checks

```bash
make check    # shellcheck + tests (requires shellcheck)
```

Shell scripts use LF line endings (enforced by `.gitattributes`) and `set -euo pipefail`.
Never commit `.env` files, Pi-hole data (`etc-pihole/`) or auth keys.
