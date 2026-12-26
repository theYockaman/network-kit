# Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `network-kit: command not found` | The uv or pipx tool folder isn't on your `PATH`: run `uv tool update-shell` (or `pipx ensurepath`) and open a new terminal |
| `install ...: Aborted: not confirmed` | `static-ip` asks before changing anything. In a script, pass `--yes` |
| `install ...: missing ...` | A required value wasn't given and there is no terminal to ask in. Pass it as an option |
| `... is not supported on macos` / `windows` | `pxe`, `ssh` and `python` need Linux (apt) |
| Windows: `requires an elevated (Administrator) terminal` | Open PowerShell or Terminal with **Run as administrator** for `static-ip` |
| PXE: dnsmasq fails to start | Port 53 is held by `systemd-resolved`. The installer uses DHCP/TFTP-only mode; see the [PXE guide](features/pxe.md) |
| PXE: devices lose internet, or get the wrong gateway | This server is handing out addresses next to your router. Re-run with `--proxy-dhcp`, then reconnect the devices |
| PXE: the computer doesn't find the server | Use a cable, pick the IPv4 network entry in its boot menu, and check `journalctl -u dnsmasq` on the server for its request |
| PXE: `can't be network booted` | The ISO isn't an Ubuntu live ISO (or Clonezilla live, for `--clonezilla-iso`), or an older version left an incomplete image: re-run with `--force` |
| PXE: Clonezilla can't mount the images | The computer is outside `--image-clients`, or a firewall blocks NFS; see the [PXE guide](features/pxe.md) |
| PXE: copying stops because the disk is too small | The new disk must be at least as large as the saved one |
| Static IP: lost connection after apply | Preview first (`--dry-run`, or omit `--apply`) and keep console access. Your old files are in `/etc/netplan/backup-<timestamp>/` |
| tailscale-stack: "Tailscale is not connected" | Run `sudo tailscale up` (or `network-kit install tailscale --up`), then retry |
| tailscale-stack: port 53 already in use | Another DNS server is bound to the Tailscale IP. Find it with `ss -lntup` and grep for `:53` |
| tailscale-stack: browser certificate warning | Install `caddy-root.crt` on the device; see the [stack README](../src/network_kit/stacks/tailscale-stack/README.md) section 5 |
| tailscale-stack: what is the Pi-hole password? | `PIHOLE_PASSWORD` in `.env` in the install folder (`sudo grep PIHOLE_PASSWORD /opt/tailscale-stack/.env` on Linux) |
| Names do not resolve on other devices | Add Pi-hole's Tailscale IP as a global nameserver in the Tailscale admin console |
| The old `network-utility` command is still there | It was installed by the old Bash installer. Remove it with `sudo rm -rf /usr/local/bin/network-utility /usr/local/lib/network-utility` |
