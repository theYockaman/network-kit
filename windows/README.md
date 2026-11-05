# Windows

- `network-utility.ps1`: CLI and menu (`static-ip`, `tailscale`, `nordvpn`)
- `install.ps1`: installs the command to your user PATH (run elevated)
- `install-tailscale-stack.ps1 [-Dir $HOME\tailscale-stack] [-Password PW]`: Pi-hole + Caddy stack (needs Docker Desktop and Tailscale)

If scripts are blocked: `powershell -ExecutionPolicy Bypass -File .\script.ps1`. See [docs/](../docs/installation.md).
