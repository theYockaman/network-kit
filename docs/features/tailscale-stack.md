# Tailscale stack (Pi-hole + Caddy)

Private DNS for names like `app.yockey-crop` and HTTPS in front of your apps, reachable only over your tailnet. The stack lives in [`stacks/tailscale-stack/`](../../stacks/tailscale-stack/README.md); its full docs are in [`stacks/tailscale-stack/docs/`](../../stacks/tailscale-stack/docs/).

**Prerequisites:** Docker, and Tailscale connected (`tailscale ip -4` works).

| OS | Command |
|---|---|
| Ubuntu | `sudo network-utility install tailscale-stack [--password PW] [--dir PATH]` |
| macOS | `bash macos/install-tailscale-stack.sh [--dir PATH] [--password PW]` |
| Windows | `.\windows\install-tailscale-stack.ps1 [-Dir PATH] [-Password PW]` |

Each installer copies the stack to a target folder (`/opt/tailscale-stack` on Ubuntu, `~/tailscale-stack` elsewhere), builds `.env` from `.env.example` with your Tailscale IP and a random Pi-hole password (printed once), and runs `docker compose up -d`. An existing `.env` is never overwritten.

Stop it: `sudo network-utility install tailscale-stack --uninstall` (Ubuntu), or `docker compose down` in the target folder.

## Customising

The domain and app list live in `Caddyfile` and in `docker-compose.yml` (`FTLCONF_dns_hosts`), and default to `yockey-crop`. Edit both together; see [caddy.md](../../stacks/tailscale-stack/docs/caddy.md).

## More

[How it runs](../../stacks/tailscale-stack/docs/how-it-runs.md) · [Pi-hole](../../stacks/tailscale-stack/docs/pihole.md) · [Caddy](../../stacks/tailscale-stack/docs/caddy.md) · [Security](../../stacks/tailscale-stack/docs/security.md)
