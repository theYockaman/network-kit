# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed

- Rebuilt as a Python package on [package-template](https://github.com/theYockaman/package-template)
  0.2.0, replacing the Bash (`ubuntu/`, `macos/`) and PowerShell (`windows/`) `network-utility`.
  The command is now `network-kit`, one CLI for Linux, macOS and Windows, with the same commands
  (`install static-ip|pxe|tailscale|tailscale-stack|nordvpn|ssh|python`, `delete`, `help`,
  `exit`/`quit`), the same installer options and the same defaults.
- Install with `uv tool install git+https://github.com/theYockaman/network-kit` (or pipx) instead
  of `curl … | sudo bash` / `install.sh` / `install.ps1`. Nothing is copied to `/usr/local`.
- Root: network-kit runs as your user and prefixes the steps that need root with `sudo` (none when
  already root, so `sudo network-kit …` still works). The tailscale-stack installer used to expect
  the whole run under `sudo`.
- The menu (no command, or `menu`) is a numbered terminal menu instead of whiptail, which is no
  longer installed. It lists only the installers this OS supports (`tailscale-stack` is now in the
  macOS and Windows menus too) and ends after `delete`. With no command and no terminal, the help
  is printed instead of installing whiptail.
- Every installer takes `--dry-run` and shows the full plan: each command, and each file as a
  here-document with its content (secrets masked). Before, `static-ip --dry-run` printed only the
  netplan YAML, `pxe --dry-run` hid the files it writes, and `nordvpn`, `ssh` and `python` had no
  dry run.
- Windows options are the same as on Linux and macOS: `--interface`, `--address`, `--gateway`,
  `--nameservers`, `--dhcp`, `--dry-run`, `--yes`, `--up`, `--authkey`, `--hostname` replace
  `-Interface`, `-Address`, `-Gateway`, `-Nameservers`, `-Dhcp`, `-DryRun`, `-Yes`, `-Up`,
  `-AuthKey`, `-Hostname`. On macOS `--service` still works (it is the same as `--interface`).
- `static-ip` checks the address (IPv4 with a prefix length of 1–32), gateway, DNS servers and,
  on Linux, the interface name before changing anything, on every OS (only macOS and Windows
  checked the address before). DNS servers may be written with spaces (`1.1.1.1, 8.8.8.8`).
  `--dhcp` on Linux is an error instead of being ignored. On Windows the address cmdlets run as one
  PowerShell script. In a terminal, a missing `--address` or `--gateway` (macOS, Windows) is asked
  for.
- `pxe`: the environment variable overrides (`NETWORK_INTERFACE`, `STATIC_IP`, `DHCP_RANGE_START`,
  `DHCP_RANGE_END`, `GATEWAY_IP`, `DNS_SERVER`, `TFTP_ROOT`, `NFS_ROOT`, `ISO_MOUNT`,
  `EXPORTS_FILE`, `DNSMASQ_CONF`, `UBUNTU_LTS_VERSION`) are now options: `--dhcp-start`,
  `--dhcp-end`, `--gateway`, `--dns`, `--tftp-root`, `--nfs-root`, `--iso-mount`,
  `--exports-file`, `--dnsmasq-conf`, `--ubuntu-version`. `--image` accepts only
  `ubuntu-lts-headless` or `custom` (anything else used to mean `custom`). Options and local ISOs
  are checked before any change, and the ISO is found and downloaded before the served image is
  deleted, so a missing ISO no longer leaves the server without one.
- `tailscale`: the auth key reaches `tailscale up` through a private temporary file
  (`--authkey file:<path>`) instead of the command line. `--authkey` with no value asks for it
  without echo. On macOS the app's CLI is used when `tailscale` isn't on the `PATH`.
- `tailscale-stack`: one installer for all three OSes (replacing `ubuntu/lib/install/`,
  `macos/install-tailscale-stack.sh` and `windows/install-tailscale-stack.ps1`), with `--dir`,
  `--password` and `--uninstall` everywhere. The stack files ship inside the package. The
  generated Pi-hole password is no longer printed: it is `PIHOLE_PASSWORD` in `.env` (mode 600).
  `--password` with no value asks for it without echo.
- `nordvpn`: the token is asked for before anything is installed (it was asked after the
  packages), and a dry run doesn't ask. The apt key is downloaded with `sudo wget -qO <file>`
  instead of `wget | sudo tee`. The token is masked in all output.
- `python` prints the full path of the virtual environment in the activation hint.
- `delete` uninstalls the package (`uv tool uninstall` or `pip uninstall`) instead of removing
  `/usr/local/bin/network-utility` and `/usr/local/lib/network-utility`.
- `network-kit install <name> --help` lists that installer's options with this OS's defaults.

### Added

- `pxe --clone`: save a computer's disk as an image on the server and copy it to other computers
  (Clonezilla), from the network boot menu. With `--images-dir`, `--image-clients`,
  `--clonezilla-version` and `--clonezilla-iso`. The menu then starts the computer's own disk by
  default.
- `pxe --proxy-dhcp`: run next to a router's DHCP server instead of handing out addresses.
- `pxe`: 64-bit UEFI computers can boot, with Secure Boot on. Before, only BIOS was configured.
- `boot_entries`, `BootEntry`, `render_pxelinux_cfg`, `render_grub_cfg` and
  `render_images_export` in `network_kit.installers`.
- `menu`, `--version`, and `-n`/`--dry-run` before the command (applies to the menu too).
- A Python API: `install_static_ip`, `install_pxe`, `install_tailscale`,
  `install_tailscale_stack`, `install_nordvpn`, `install_ssh`, `install_python`, their option
  classes, `Runner`, and pure `render_*` functions for every file written (netplan YAML, dnsmasq
  drop-in, pxelinux menu, NFS exports, the stack's `.env`).
- Tests for every installer's commands on each OS, the rendered files against the text the Bash
  scripts wrote, the CLI and menu, and secret masking. A fixture fails any test that would run a
  real program.

### Fixed

- `pxe`: computers couldn't boot from the server. The menu's kernel and initrd were never copied to
  the TFTP folder, nor was `ldlinux.c32`; `pxelinux` wasn't installed; the Ubuntu boot parameters
  were wrong; and dnsmasq wasn't restarted to read its new config. `tftpd-hpa` is no longer
  installed, and is turned off if present, because it competes with dnsmasq for the TFTP port.
- `pxe`: an ISO that can't be network booted is now refused before the served image is deleted.
- `pxe`: the ISO lookup fallbacks (releases page, cdimage) built broken URLs, because the Bash
  captured its own progress message along with the file name.
- `pxe --dry-run` no longer stops with "ISO not found" when the ISO would be downloaded.
- `tailscale-stack`: Pi-hole passwords containing `|`, `&` or `\` broke the `sed` that wrote
  `.env`; they are now written as given (line breaks are rejected).

### Removed

- The Bash and PowerShell scripts (`ubuntu/`, `macos/`, `windows/`) and their installers.
- `pxe/setup-pxe.sh`, the older standalone PXE script (nginx + HTTP autoinstall templates), which
  the CLI never used. `install pxe` is the supported PXE setup.
- `Makefile`, the shellcheck/compose/PowerShell CI workflow (GitHub Actions is off; run
  `uv run scripts/check.py`), and `docs/installation.md` and `docs/usage.md` (now in the README).

## Bash and PowerShell version (never released)

### Added

- `tailscale-stack`: Pi-hole (DNS) + Caddy (HTTPS reverse proxy) for a tailnet, in `stacks/tailscale-stack/`, with installers for Ubuntu, macOS and Windows.
- `network-utility install ssh` and `install python` CLI/menu entries (scripts existed but were not wired up).
- Documentation under `docs/`, `LICENSE`, `CONTRIBUTING.md`, `Makefile`, CI workflow, `.gitattributes`/`.editorconfig`.
- Tests for the tailscale-stack installer.

### Changed

- Repository layout: per-OS folders (`ubuntu/`, `macos/`, `windows/`), shared stacks in `stacks/`, docs in `docs/`.

## Earlier

- Static IP, PXE boot server, Tailscale and NordVPN installers for Ubuntu.
