# Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `network-kit: command not found` | The uv or pipx tool folder isn't on your `PATH`: run `uv tool update-shell` (or `pipx ensurepath`) and open a new terminal |
| `install ...: Aborted: not confirmed` | `static-ip` asks before changing anything. In a script, pass `--yes` |
| `install ...: missing ...` | A required value wasn't given and there is no terminal to ask in. Pass it as an option |
| `... is not supported on macos` / `windows` | `pxe`, `ssh` and `python` need Linux (apt) |
| Windows: `requires an elevated (Administrator) terminal` | Open PowerShell or Terminal with **Run as administrator** for `static-ip` |
| PXE: dnsmasq fails to start | Port 53 is held by `systemd-resolved`. The installer uses DHCP/TFTP-only mode; see the [PXE guide](features/pxe.md) |
| Static IP: lost connection after apply | Preview first (`--dry-run`, or omit `--apply`) and keep console access. Your old files are in `/etc/netplan/backup-<timestamp>/` |
| tailscale-stack: "Tailscale is not connected" | Run `sudo tailscale up` (or `network-kit install tailscale --up`), then retry |
| tailscale-stack: port 53 already in use | Another DNS server is bound to the Tailscale IP. Find it with `ss -lntup` and grep for `:53` |
| tailscale-stack: browser certificate warning | Install `caddy-root.crt` on the device; see the [stack README](../src/network_kit/stacks/tailscale-stack/README.md) section 5 |
| tailscale-stack: what is the Pi-hole password? | `PIHOLE_PASSWORD` in `.env` in the install folder (`sudo grep PIHOLE_PASSWORD /opt/tailscale-stack/.env` on Linux) |
| Names do not resolve on other devices | Add Pi-hole's Tailscale IP as a global nameserver in the Tailscale admin console |
| The old `network-utility` command is still there | It was installed by the old Bash installer. Remove it with `sudo rm -rf /usr/local/bin/network-utility /usr/local/lib/network-utility` |
