# Security

What protects this stack, what is still open, and how to tighten it further. Items marked **applied** are in the running config and were tested. Items marked **optional** are not applied.

## Threat model

This is a private DNS and HTTPS proxy for your own tailnet. The realistic risks are:

| Risk | Who | Main defense |
|---|---|---|
| Someone on your LAN or the internet reaching Pi-hole or Caddy | Outsiders | Ports are bound to the Tailscale IP only |
| A tailnet device that shouldn't reach these services | A shared or compromised device | Tailscale ACLs (optional, below) |
| An open DNS resolver being abused | Internet | Not reachable from the internet, and rate limiting is on |
| Stolen CA key | Anyone with the `caddy_data` volume | Keep the volume private, back up securely |
| A vulnerable container image | Attackers via an app | Pinned images, updated deliberately, reduced privileges |
| Forged DNS answers | Network attacker upstream | DNSSEC validation |
| This PC being off | You | Nothing to defend, but DNS fails (see Availability) |

This stack does not protect against a compromised device that is allowed on your tailnet, a compromised Windows account on this PC, or the apps behind Caddy having their own vulnerabilities.

## What is applied

### Network exposure
- **Applied:** Pi-hole (53) and Caddy (80/443) bind to `100.111.135.58` only, so nothing listens on your LAN or the internet. The admin UI and demo ports are on `127.0.0.1` only.
- **Applied:** Caddy has no published admin API (it's inside the container, not mapped to a port).
- Check it yourself:
  ```powershell
  netstat -ano | findstr "100.111.135.58"        # Pi-hole and Caddy listeners
  docker ps --format "{{.Names}}: {{.Ports}}" | findstr "pihole caddy whoami"
  ```

### Pi-hole
- **Applied:** DNSSEC validation (`dns.dnssec`).
- **Applied:** `domainNeeded` and `bogusPriv`, so local and private lookups never leave the network.
- **Applied:** rate limit of 1000 queries per 60 s per client.
- **Applied:** `listeningMode: all` is limited in practice by the port binding.
- **Not applied:** admin password in `.env` is still a placeholder. See Secrets.

### Caddy
- **Applied:** HTTPS everywhere, with HTTP redirected to HTTPS.
- **Applied:** `Strict-Transport-Security` (30 days), `X-Content-Type-Options: nosniff`, and default `Referrer-Policy` / `X-Frame-Options` (the app's own values win).
- **Applied:** `Server` header removed.
- **Applied:** JSON access logging.

### Containers
- **Applied:** `no-new-privileges` on all three.
- **Applied:** Caddy and whoami run with a read-only root filesystem and `cap_drop: ALL` (Caddy adds back only `NET_BIND_SERVICE`).
- **Applied:** memory and process limits, so a runaway container can't take down the PC.
- **Applied:** log rotation (3 x 10 MB).
- **Applied:** images pinned by digest in `.env`.
- Pi-hole keeps a writable filesystem and Docker's default capabilities, because it manages its own config and starts as root before dropping privileges. I haven't tested a stricter profile for it.

## Secrets

| Secret | Where | Handling |
|---|---|---|
| Pi-hole admin password | `.env` (`PIHOLE_PASSWORD`) | Set a long random value. `.env` is in `.gitignore`. Anyone who can read the file can read the password |
| Caddy CA private key | `caddy_data` volume | Never copy it off the machine unencrypted. It lets its holder create certificates your devices trust |
| `caddy-root.crt` | the project folder | Public. Safe to share with your own devices |

**The folder is in OneDrive.** `.env` and `etc-pihole/` sync to the cloud with it. If that's not acceptable, move the stack folder out of OneDrive, or exclude `.env` and `etc-pihole/` from sync. Be careful with the query database in `etc-pihole/`, since it records your devices' DNS history.

Generate a strong password:
```powershell
-join ((48..57)+(65..90)+(97..122) | Get-Random -Count 24 | ForEach-Object {[char]$_})
```
Put it in `.env`, then `docker compose up -d`.

## Optional: restrict who can reach it (Tailscale ACLs)

By default every device on your tailnet can reach everything. To limit access to DNS and the proxy to your own devices, edit the tailnet policy in the admin console (Access controls). A minimal grant-based example:

```jsonc
{
  "tagOwners": { "tag:dns": ["autogroup:admin"] },
  "grants": [
    // everyone in the tailnet may use DNS and the HTTPS proxy on the tagged host
    { "src": ["autogroup:member"], "dst": ["tag:dns"], "ip": ["tcp:53", "udp:53", "tcp:80", "tcp:443"] },
    // keep your own devices able to reach each other
    { "src": ["autogroup:member"], "dst": ["autogroup:self"], "ip": ["*"] }
  ]
}
```

Notes before you try this:
- Tagging this PC (`tag:dns`) changes how Tailscale identifies it: it becomes a tagged device, no longer owned by your user, and its key doesn't expire.
- A policy that's too tight can cut devices off from DNS, so devices lose name resolution including Tailscale's own. Use the admin console's policy preview or **Tests** to check first, and keep a way to revert.
- Your existing Tailscale Services (`carbone`, `asset-viewer`) have their own access rules. Check them after changing the policy.
- I haven't applied or tested this on your tailnet.

## Optional: Windows firewall

Docker Desktop publishes ports through its own network stack. Binding to the Tailscale IP already limits exposure, so a firewall rule is a second layer. Windows Firewall will also prompt for or block inbound traffic differently for Docker, so test from another tailnet device after any rule change.

## Optional: further hardening

| Item | Effect | Notes |
|---|---|---|
| Real certificate via DNS-01 (own domain) | No private CA, no per-device install, no CA key to protect | Needs a domain and a Caddy build with your DNS provider plugin |
| `basic_auth` on apps with no login | A second gate inside the tailnet | See [caddy.md](caddy.md) |
| Pi-hole privacy level 2 or 3 | Less data stored about what devices look up | `FTLCONF_misc_privacylevel` |
| Unbound upstream | No third-party resolver sees your queries | Extra container |
| Encrypted backups of `etc-pihole/` and `caddy_data` | Recover without losing the CA | See Backups |
| Pi-hole admin only via `localhost:8080` | Removes `pihole.yockey-crop` from the tailnet | Delete its Caddy block and DNS entry |
| Separate DNS host (Raspberry Pi or a VPS) | DNS stays up when this PC sleeps | Bigger change |

## Updating

Images are pinned by digest, so nothing changes until you decide.

1. Back up (below).
2. Pull and read release notes: Pi-hole https://github.com/pi-hole/docker-pi-hole/releases, Caddy https://github.com/caddyserver/caddy/releases.
3. Get the new digest and put it in `.env`:
   ```powershell
   docker pull caddy:2
   docker image inspect caddy:2 --format '{{index .RepoDigests 0}}'      # -> CADDY_IMAGE
   docker pull pihole/pihole:latest
   docker image inspect pihole/pihole:latest --format '{{index .RepoDigests 0}}'   # -> PIHOLE_IMAGE
   docker compose up -d
   ```
4. Verify with the checks in [how-it-runs.md](how-it-runs.md). If something breaks, restore the old digest in `.env` and run `docker compose up -d`.

Update about once a month, or sooner for a security advisory. Also keep Windows, Docker Desktop and Tailscale updated.

## Backups

| What | How |
|---|---|
| Pi-hole | Teleporter export in the UI, or copy `etc-pihole/` while stopped (see [pihole.md](pihole.md)) |
| Caddy CA and certs | `docker run --rm -v tailscale-stack_caddy_data:/data -v ${PWD}:/backup alpine tar czf /backup/caddy_data-backup.tgz -C /data .` |
| Settings | `.env`, `Caddyfile`, `docker-compose.yml` |

The Caddy backup contains the CA private key. Store it encrypted and not in OneDrive unprotected.

Restore the Caddy data:
```powershell
docker compose stop caddy
docker run --rm -v tailscale-stack_caddy_data:/data -v ${PWD}:/backup alpine sh -c "cd /data && tar xzf /backup/caddy_data-backup.tgz"
docker compose start caddy
```
I haven't run the backup or restore commands here. Test them before you depend on them.

## Availability

Everything depends on this PC and Tailscale being up. If either goes down, all tailnet devices lose DNS.

- Add a fallback nameserver (for example `1.1.1.1`) in the Tailscale DNS list. Devices use it when Pi-hole is unreachable, and ad blocking is bypassed while they do.
- Set Windows not to sleep while plugged in.
- Start Tailscale and Docker Desktop with Windows. If Pi-hole or Caddy start before Tailscale, they can fail to bind. `docker compose up -d` fixes it.

## Checklist

- [ ] Changed `PIHOLE_PASSWORD` from `change-me`
- [ ] Decided whether `.env` and `etc-pihole/` should sync to OneDrive
- [ ] Added the custom nameserver and **Override DNS servers** in Tailscale
- [ ] Added a fallback nameserver in Tailscale DNS
- [ ] Installed `caddy-root.crt` on every device that uses the names
- [ ] Made a Pi-hole backup and a `caddy_data` backup
- [ ] Reviewed the Tailscale ACL policy (optional)
- [ ] Scheduled a monthly update check
