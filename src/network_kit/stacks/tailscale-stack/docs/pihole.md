# Pi-hole

Pi-hole is the DNS server for the tailnet. It does four jobs here:

1. Answers for your local names (`*.yockey-crop`).
2. Blocks ads, trackers and known-bad domains with blocklists.
3. Forwards everything else to an upstream resolver (`1.1.1.1`), validating DNSSEC.
4. Logs queries so you can see what your devices are doing.

Version in use: Pi-hole v6 (core 6.5, FTL 6.8, web 6.6.1). v6 setting names differ from v5.

## How settings are applied

In `docker-compose.yml`, any `FTLCONF_<section>_<key>` environment variable sets the matching `pihole.toml` setting (`dns.dnssec` becomes `FTLCONF_dns_dnssec`). **A setting made by environment variable is read-only in the web UI.** The compose file is the source of truth for those. Anything not set there can be changed in the UI.

Check a value inside the running container:
```powershell
docker exec pihole pihole-FTL --config dns.dnssec
```

## Settings used here

| Variable | Value | Why |
|---|---|---|
| `FTLCONF_dns_listeningMode` | `all` | Needed to answer queries from `100.x` tailnet addresses. Safe because the port is bound only to the Tailscale IP |
| `FTLCONF_dns_upstreams` | `1.1.1.1;1.0.0.1` | Where non-blocked, non-local queries go |
| `FTLCONF_dns_dnssec` | `true` | Rejects forged answers for domains that support DNSSEC |
| `FTLCONF_dns_domainNeeded` | `true` | Plain names (no dots) are never sent upstream |
| `FTLCONF_dns_bogusPriv` | `true` | Reverse lookups for private ranges are never sent upstream |
| `FTLCONF_dns_rateLimit_count` / `_interval` | `1000` / `60` | A client sending more than 1000 queries in 60 s is rate limited |
| `FTLCONF_dns_hosts` | `IP name;IP name;...` | Local DNS records (the `*.yockey-crop` names) |
| `FTLCONF_webserver_api_password` | from `.env` | Admin login |

## Local names

Edit `FTLCONF_dns_hosts` in `docker-compose.yml`. Entries are separated by `;`, each `IP hostname`:
```yaml
FTLCONF_dns_hosts: "${TAILSCALE_IP} app.${LOCAL_DOMAIN};${TAILSCALE_IP} other.${LOCAL_DOMAIN}"
```
Then `docker compose up -d` (a recreate is needed). Every name points at the Tailscale IP, and Caddy routes by name. Add the matching block in the [Caddyfile](../Caddyfile) (see [caddy.md](caddy.md)).

## Blocklists

Pi-hole ships with one default list. To add more: web UI -> **Lists** -> add the URL -> **Update Gravity**. Or from the terminal after adding them:
```powershell
docker exec pihole pihole -g          # rebuild gravity (download and apply all lists)
```
Reasonable additions: OISD (`https://small.oisd.nl`) for general coverage, or the Hagezi lists for stricter blocking. More lists means more false positives, so add one at a time.

Gravity updates itself weekly.

## Allow and deny

```powershell
docker exec pihole pihole allow example.com          # allow a domain that's wrongly blocked
docker exec pihole pihole deny ads.example.com       # block a domain
docker exec pihole pihole --regex '^ads[0-9]+\.example\.com$'   # block by pattern
docker exec pihole pihole -q doubleclick.net         # which list blocks this?
docker exec pihole pihole -t                         # live query log
```
When an app breaks, find the blocked domain in the Query Log, then allow it.

## Groups and per-client rules

Web UI -> **Groups** and **Clients**. Put devices in groups with different lists, for example a stricter group for kids' devices and an unfiltered group for a work laptop. Clients appear by their Tailscale IP (`100.x.x.x`).

## Upstream resolvers

Default is Cloudflare in plain DNS over UDP/TCP 53. Options, safest last:

| Option | Trade-off |
|---|---|
| Plain upstreams (current) | Simple. Your ISP can see which domains you look up |
| DNS-over-HTTPS or TLS proxy container (for example `cloudflared`) | Hides lookups from the ISP, trusts Cloudflare instead |
| **Unbound** (recursive resolver container) | No third-party resolver sees everything, at the cost of a bit of latency |

To add one, run it as another compose service and set `FTLCONF_dns_upstreams` to its address (for example `unbound#53`). I haven't tested these options in this stack.

## Privacy

Pi-hole logs every query by default. Privacy level (`FTLCONF_misc_privacylevel`) is currently `0` (log everything). Raise it to hide clients or domains:

| Level | Effect |
|---|---|
| 0 | Show everything |
| 1 | Hide domains |
| 2 | Hide domains and clients |
| 3 | Anonymous mode (statistics only) |

## Admin UI access

- From any tailnet device: `https://pihole.yockey-crop/admin`
- From this PC only: `http://localhost:8080/admin`
- The login is the password in `.env`. Change it there, then `docker compose up -d`. Use a long random one.
- Session timeout is 30 minutes (`webserver.session.timeout`).

## Backup and restore

- **Teleporter (settings only):** web UI -> **Settings** -> **Teleporter** -> **Export**. Import on a new install to restore.
- **Whole state:** copy the `etc-pihole/` folder while the container is stopped:
  ```powershell
  docker compose stop pihole
  Copy-Item -Recurse .\etc-pihole ..\backup-etc-pihole-$(Get-Date -Format yyyyMMdd)
  docker compose start pihole
  ```

## Updating

Images are pinned by digest in `.env` (`PIHOLE_IMAGE`). To update:
```powershell
docker pull pihole/pihole:latest
docker image inspect pihole/pihole:latest --format '{{index .RepoDigests 0}}'   # copy the digest into PIHOLE_IMAGE in .env
docker compose up -d pihole
```
Read the release notes first, since v6 point releases sometimes rename settings. Take a backup before updating.

## Troubleshooting

| Symptom | Check |
|---|---|
| Container restarts at boot | Tailscale wasn't up yet. `tailscale status`, then `docker compose up -d` |
| `nslookup ... 100.111.135.58` times out | `docker exec pihole pihole status`; confirm `listeningMode` is `all`; `docker compose logs pihole` |
| A site or app is broken | Find the blocked domain in the Query Log and run `pihole allow <domain>` |
| DNS is slow for the first lookup | Normal after a restart (cache is empty), or the upstream is slow |
| Settings changed in the UI revert | They're set by an environment variable, so edit the compose file |
| `pihole.yockey-crop` shows 404 at `/` | Use `/admin` |
