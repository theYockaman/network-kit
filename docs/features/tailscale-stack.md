# Tailscale stack (Pi-hole + Caddy)

Private DNS for names like `app.yockey-crop` and HTTPS in front of your apps, reachable only over
your tailnet. The stack's files ship inside the package, in
[`src/network_kit/stacks/tailscale-stack/`](../../src/network_kit/stacks/tailscale-stack/README.md);
its full docs are in
[`src/network_kit/stacks/tailscale-stack/docs/`](../../src/network_kit/stacks/tailscale-stack/docs/).

**Prerequisites:** Docker (installed with apt on Linux if missing; Docker Desktop or colima on
macOS, Docker Desktop on Windows) and Tailscale connected (`tailscale ip -4` works).

```bash
network-kit install tailscale-stack --dry-run
network-kit install tailscale-stack                    # random Pi-hole password
network-kit install tailscale-stack --password         # asks for the password, hidden
network-kit install tailscale-stack --dir ~/stack
network-kit install tailscale-stack --uninstall        # docker compose down; data is kept
```

| Option              | Meaning                                                                | Default                                          |
| ------------------- | ---------------------------------------------------------------------- | ------------------------------------------------ |
| `--dir PATH`        | Install folder                                                         | `/opt/tailscale-stack` (Linux), `~/tailscale-stack` |
| `--password [PW]`   | Pi-hole admin password. Give the flag alone to be asked without echo    | random, 24 letters and digits                    |
| `--uninstall`       | Stop the stack (`docker compose down`); its folder and data stay       |                                                  |
| `-n`, `--dry-run`   | Show every command and file (password masked) without changing anything |                                                 |

It copies the stack to the folder, writes `.env` from `.env.example` with your Tailscale IP and the
Pi-hole password (mode 600 on Linux and macOS), and runs `docker compose up -d`. An existing `.env`
is never overwritten, so re-running only updates the compose file, Caddyfile and docs. On Linux the
steps run with `sudo`.

The password is never printed. Read it from the folder when you need it:

```bash
sudo grep PIHOLE_PASSWORD /opt/tailscale-stack/.env
```

## Customising

The domain and app list live in `Caddyfile` and in `docker-compose.yml` (`FTLCONF_dns_hosts`) in
the install folder, and default to `yockey-crop`. Edit both together; see
[caddy.md](../../src/network_kit/stacks/tailscale-stack/docs/caddy.md).

## More

[How it runs](../../src/network_kit/stacks/tailscale-stack/docs/how-it-runs.md) ·
[Pi-hole](../../src/network_kit/stacks/tailscale-stack/docs/pihole.md) ·
[Caddy](../../src/network_kit/stacks/tailscale-stack/docs/caddy.md) ·
[Security](../../src/network_kit/stacks/tailscale-stack/docs/security.md)
