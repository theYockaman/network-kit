# Changelog

## Unreleased

### Added
- `tailscale-stack`: Pi-hole (DNS) + Caddy (HTTPS reverse proxy) for a tailnet, in `stacks/tailscale-stack/`, with installers for Ubuntu, macOS and Windows.
- `network-utility install ssh` and `install python` CLI/menu entries (scripts existed but were not wired up).
- Documentation under `docs/`, `LICENSE`, `CONTRIBUTING.md`, `Makefile`, CI workflow, `.gitattributes`/`.editorconfig`.
- Tests for the tailscale-stack installer.

### Changed
- Repository layout: per-OS folders (`ubuntu/`, `macos/`, `windows/`), shared stacks in `stacks/`, docs in `docs/`.

## Earlier
- Static IP, PXE boot server, Tailscale and NordVPN installers for Ubuntu.
