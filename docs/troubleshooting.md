# Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `whiptail: command not found` | `sudo apt install whiptail`, or use the CLI form |
| PXE: dnsmasq fails to start | Port 53 is held by `systemd-resolved`. The installer uses DHCP/TFTP-only mode; see the [PXE guide](features/pxe.md) |
| Static IP: lost connection after apply | Preview first (omit `--apply`) and keep console access. Revert via `/etc/netplan/` |
| tailscale-stack: "Tailscale is not connected" | Run `sudo tailscale up`, then retry |
| tailscale-stack: port 53 already in use | Another DNS server is bound to the Tailscale IP. Find it with `ss -lntup` and grep for `:53` |
| tailscale-stack: browser certificate warning | Install `caddy-root.crt` on the device; see the [stack README](../stacks/tailscale-stack/README.md) section 5 |
| Names do not resolve on other devices | Add Pi-hole's Tailscale IP as a global nameserver in the Tailscale admin console |
| Scripts fail with a `\r` error | CRLF line endings. Run `git config core.autocrlf input` and re-checkout |
| Windows: script blocked | `powershell -ExecutionPolicy Bypass -File .\script.ps1` |
