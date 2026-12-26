# network-kit

Set up common network services from one command or menu: static IPs, a PXE boot server,
Tailscale, NordVPN, SSH, Python, and a private DNS + HTTPS stack (Pi-hole + Caddy) for your
tailnet. Python, standard library only; runs on Linux, macOS and Windows. It replaces the old Bash
and PowerShell `network-utility`, with the same commands.

Every installer is safe to re-run, and every one takes `--dry-run`, which prints exactly what it
would run and write and changes nothing.

| Installer                          | Linux (Ubuntu/Debian) | macOS             | Windows              |
| ---------------------------------- | :-------------------: | :---------------: | :------------------: |
| `static-ip`                        | netplan               | `networksetup`    | PowerShell (elevated) |
| `pxe` (PXE boot server)            | ✅                    | –                 | –                    |
| `tailscale`                        | official script       | Homebrew          | winget               |
| `tailscale-stack` (Pi-hole + Caddy) | ✅ (installs Docker) | ✅ (Docker Desktop) | ✅ (Docker Desktop) |
| `nordvpn`                          | apt, logs in          | Homebrew          | winget               |
| `ssh`, `python`                    | ✅                    | –                 | –                    |

## Install

```bash
uv tool install git+https://github.com/theYockaman/network-kit
# or
pipx install git+https://github.com/theYockaman/network-kit
```

Needs Python 3.11 or later. On Linux and macOS the steps that need root run with `sudo` (you'll be
asked for your password); on Windows, run `static-ip` from an elevated terminal.
`network-kit delete` uninstalls it again.

## Usage

```bash
network-kit                       # interactive menu (in a terminal; otherwise prints help)
network-kit help
network-kit install static-ip --interface eth0 --address 192.168.4.139/24 --gateway 192.168.4.1 --apply
network-kit install pxe --interface eth0 --static-ip 192.168.4.139 --dry-run
network-kit install pxe --clone --proxy-dhcp --interface eth0 --static-ip 192.168.4.139   # also save and copy computers
network-kit install tailscale --authkey --up          # asks for the auth key without echoing it
network-kit install tailscale-stack                   # Pi-hole + Caddy on your Tailscale IP
network-kit install nordvpn                           # asks for the token without echoing it
network-kit install ssh
network-kit install python
network-kit install <name> --help                     # that installer's options
network-kit delete                                    # uninstall network-kit
```

| Command                            | What it does                                                    | Guide |
| ---------------------------------- | --------------------------------------------------------------- | ----- |
| `install static-ip [...]`          | Static IPv4 address, or back to DHCP (macOS, Windows)            | [static-ip](docs/features/static-ip.md) |
| `install pxe [...]`                | Network boot server (Linux): install an OS and, with `--clone`, save a computer as an image and copy it to new builds | [pxe](docs/features/pxe.md) |
| `install tailscale [...]`          | Install Tailscale, optionally `tailscale up`                     | [tailscale](docs/features/tailscale.md) |
| `install tailscale-stack [...]`    | Pi-hole DNS + Caddy HTTPS for your tailnet (Docker Compose)      | [tailscale-stack](docs/features/tailscale-stack.md) |
| `install nordvpn [token]`          | Install NordVPN; on Linux log in, autoconnect and meshnet        | [nordvpn](docs/features/nordvpn.md) |
| `install ssh` / `install python`   | OpenSSH server + firewall rule / Python 3, pip and `~/venv` (Linux) | [ssh-python](docs/features/ssh-python.md) |
| `menu` (or no command)             | Pick an installer from a numbered menu; asks for the values it needs |  |
| `delete`                           | Uninstall network-kit (`uv tool uninstall` or `pip uninstall`)   |       |

| Option            | Meaning                                                                         |
| ----------------- | ------------------------------------------------------------------------------- |
| `-n`, `--dry-run` | Print every command and file (secrets masked) without changing anything. Before the command or after the installer name |
| `-y`, `--yes`     | `static-ip`: don't ask before changing the network                              |
| `-h`, `--help`    | Help; after `install <name>`, that installer's options and defaults             |
| `-v`, `--version` | Show the version                                                                |

Every change is printed as `+ <command>` before it runs, and files as a here-document with their
content. Secrets (the Tailscale auth key, NordVPN token and Pi-hole password) are masked as `****`
everywhere, and are never put on a command line where it can be avoided. Missing values are asked
for when you run it in a terminal; in a script they are an error. Exit codes: `0` success, `1`
error, `2` bad options.

More: [architecture](docs/architecture.md) · [troubleshooting](docs/troubleshooting.md) ·
[changelog](CHANGELOG.md).

### As a library

```python
from network_kit import Runner, StaticIpOptions, install_static_ip
from network_kit.installers import render_netplan

print(render_netplan("eth0", "192.168.4.139/24", "192.168.4.1", ["8.8.8.8"]))

runner = Runner(dry_run=True, sudo=True)  # print the plan only
options = StaticIpOptions(interface="eth0", address="10.0.0.5/24", gateway="10.0.0.1")
print(install_static_ip(options, runner=runner, platform="linux"))
```

## Development

Needs [uv](https://docs.astral.sh/uv/). It installs the right Python (pinned in `.python-version`)
on first use.

```bash
uv sync                    # create .venv with the package and dev tools
uv run scripts/check.py    # format, lint, types, tests, build, then install the wheel and use it
```

| Command                                    | What it does                                                        |
| ------------------------------------------ | ------------------------------------------------------------------- |
| `uv run pytest`                            | Run tests and doctests (`--cov` for a coverage report)              |
| `uv run mypy`                              | Type-check (strict)                                                 |
| `uv run ruff check .`                      | Lint (`--fix` to auto-fix)                                          |
| `uv run ruff format .`                     | Format (`--check` to only check)                                    |
| `uv build`                                 | Build the wheel and sdist into `dist/`                              |
| `uv run scripts/check.py`                  | Everything above, then install the wheel in a fresh venv and use it |
| `uv run network-kit install <name> --dry-run` | Try an installer from your checkout without changing anything    |

The tests never change your machine: installers run against a fake runner that answers the
"is it installed?" questions from the test and records the commands instead of running them, and
a fixture fails any test that tries to start a real program. `HOME` points at a temporary folder.

## Project layout

```
src/network_kit/
  __init__.py         main import: network_kit
  cli.py              CLI: run() holds the logic, main() is the console script
  runner.py           Runner: echoes and runs commands and file writes, or only echoes (dry run)
  platforms.py        detect_platform, InstallError, UnsupportedPlatformError
  installers/         one module per installer, plus the render_* functions for their files
    static_ip.py  pxe.py (menus in _pxe_boot.py)  tailscale.py  tailscale_stack.py  nordvpn.py  ssh.py  python_venv.py
  stacks/tailscale-stack/   docker-compose.yml, Caddyfile, .env.example and docs (package data)
  __main__.py         python -m network_kit
  py.typed            tells type checkers the package ships types
docs/                 feature guides, architecture, troubleshooting
tests/                pytest tests, one file per module; fakes.py holds the fake Runner
scripts/check.py      runs every check and smoke-tests the built wheel
pyproject.toml        metadata, dependencies and tool settings (Ruff, mypy, pytest, coverage)
uv.lock               locked dev tool versions; commit it
.github/              Dependabot, PR template, issue templates
AGENTS.md             conventions for AI coding agents
CLAUDE.md             Claude Code entry point (imports AGENTS.md)
.claude/skills/       Claude Code skills: add-api, add-cli-command, release
TEMPLATE_VERSION      the package-template version this package started from
```

## Releasing

You publish releases from your own machine. There is no release workflow.

1. Once: make a PyPI API token and set it as `UV_PUBLISH_TOKEN` (or pass `--token` to
   `uv publish`).
2. Move the **Unreleased** entries in `CHANGELOG.md` under the new version and today's date.
3. `uv version --bump patch` (or `minor` / `major`), commit, then `git tag "v$(uv version --short)"`.
4. `uv run scripts/check.py`. It rebuilds `dist/` from the tagged version and tests the wheel.
5. `uv publish`. A PyPI version can never be uploaded twice.
6. `git push --follow-tags`, then `gh release create vX.Y.Z dist/* --notes "<the changelog section>"`.

In Claude Code, `/release patch` walks through this and asks before publishing.

## License

[MIT](LICENSE)
