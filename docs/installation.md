# Installation

## Ubuntu / Debian

One line:

```bash
sudo curl -s https://raw.githubusercontent.com/theYockaman/network-utility/main/ubuntu/install.sh | sudo bash
```

Manual:

```bash
git clone https://github.com/theYockaman/network-utility.git
cd network-utility
sudo bash ubuntu/install.sh
```

The installer clones the repo to `/opt/github/network-utility`, copies files, and removes the clone. Re-running upgrades in place.

| From | To |
|---|---|
| `ubuntu/bin/network-utility` | `/usr/local/bin/` |
| `ubuntu/lib/*` | `/usr/local/lib/network-utility/` |
| `stacks/tailscale-stack` | `/usr/local/lib/network-utility/tailscale-stack` |

## macOS

```bash
curl -fsSL https://raw.githubusercontent.com/theYockaman/network-utility/main/macos/install.sh | bash
```

Supports `static-ip` (via `networksetup`), `tailscale` and `nordvpn` (via Homebrew).

## Windows

In an elevated PowerShell:

```powershell
irm https://raw.githubusercontent.com/theYockaman/network-utility/main/windows/install.ps1 | iex
```

Installs a `network-utility` command (PowerShell script plus a `.cmd` shim on your user PATH). Supports `static-ip`, `tailscale` and `nordvpn` (via winget). Open a new terminal afterwards.

## Tailscale stack on macOS / Windows

Run from a clone of the repo. Needs Docker Desktop and a connected Tailscale.

```bash
bash macos/install-tailscale-stack.sh
```
```powershell
.\windows\install-tailscale-stack.ps1
```

See [features/tailscale-stack.md](features/tailscale-stack.md).

## Uninstall

```bash
network-utility delete
```

Removes the command and its library files. It does not undo what installers configured (netplan files, dnsmasq, Tailscale, running containers).
