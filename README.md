# network-utility

Set up common network services from one command or menu: static IPs, a PXE boot server, Tailscale, NordVPN, and a private DNS + HTTPS stack for your tailnet. Installers are idempotent, so they are safe to re-run.

| Feature | Ubuntu / Debian | macOS | Windows |
|---|:-:|:-:|:-:|
| Interactive menu + CLI (`network-utility`) | ✅ | ✅ | ✅ |
| Static IP | ✅ netplan | ✅ `networksetup` | ✅ |
| Tailscale | ✅ | ✅ Homebrew | ✅ winget |
| NordVPN | ✅ | ✅ Homebrew | ✅ winget |
| PXE boot server | ✅ | – | – |
| SSH server, Python | ✅ | – | – |
| Tailscale stack (Pi-hole + Caddy) | ✅ | ✅ script | ✅ script |

## Quick start

**Ubuntu / Debian**
```bash
sudo curl -s https://raw.githubusercontent.com/theYockaman/network-utility/main/ubuntu/install.sh | sudo bash
```

**macOS**
```bash
curl -fsSL https://raw.githubusercontent.com/theYockaman/network-utility/main/macos/install.sh | bash
```

**Windows (elevated PowerShell)**
```powershell
irm https://raw.githubusercontent.com/theYockaman/network-utility/main/windows/install.ps1 | iex
```

Then run `network-utility` for the menu, or `network-utility help` for the CLI. More options: [docs/installation.md](docs/installation.md).

## Commands

| Command | Purpose | Guide |
|---|---|---|
| `install static-ip` | Static IP address | [static-ip](docs/features/static-ip.md) |
| `install pxe` | PXE/TFTP/NFS boot server (Ubuntu) | [pxe](docs/features/pxe.md) |
| `install tailscale` | Tailscale VPN | [tailscale](docs/features/tailscale.md) |
| `install tailscale-stack` | Pi-hole DNS + Caddy HTTPS for your tailnet (Docker) | [tailscale-stack](docs/features/tailscale-stack.md) |
| `install nordvpn` | NordVPN | [nordvpn](docs/features/nordvpn.md) |
| `install ssh` / `install python` | OpenSSH server / Python 3 + venv (Ubuntu) | [ssh-python](docs/features/ssh-python.md) |
| `delete` | Remove network-utility | [usage](docs/usage.md) |

Installers accept `--help` and, where noted in the guides, `--dry-run` (`-DryRun` on Windows).

## Repository layout

```
network-utility/
├── ubuntu/            CLI, installers, system installer, tests
├── macos/             macOS CLI + tailscale-stack installer
├── windows/           Windows CLI + tailscale-stack installer (PowerShell)
├── stacks/
│   └── tailscale-stack/   Docker Compose stack, with its own docs/
├── pxe/               Standalone PXE script (legacy)
└── docs/              Project documentation
```

How the pieces fit: [docs/architecture.md](docs/architecture.md).

## Documentation

[Installation](docs/installation.md) · [Usage](docs/usage.md) · [Architecture](docs/architecture.md) · [Troubleshooting](docs/troubleshooting.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

## Testing

```bash
make test     # all suites in ubuntu/tests
make check    # shellcheck + tests
```

## Requirements

- Ubuntu/Debian: Bash 4+, sudo, whiptail (auto-installed)
- macOS: Homebrew
- Windows: elevated PowerShell, winget
- Tailscale stack: Docker and a connected Tailscale on any OS

## License

MIT, see [LICENSE](LICENSE).
