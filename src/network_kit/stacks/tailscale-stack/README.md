# Private DNS + HTTPS for your tailnet (Pi-hole + Caddy)

Pi-hole is the DNS server for your Tailscale network. It answers for your own names (`*.yockey-crop`). Caddy sits in front of your apps, so each one has a clean HTTPS address with no port number.

| URL | Goes to |
|---|---|
| https://pihole.yockey-crop/admin | Pi-hole admin UI |
| https://carbone.yockey-crop | Host app on port 4000 |
| https://asset-viewer.yockey-crop | Host app on port 3005 |
| https://whoami.yockey-crop | Demo app (`--profile demo`) |

**More detail:** [how it runs](docs/how-it-runs.md) | [Pi-hole](docs/pihole.md) | [Caddy](docs/caddy.md) | [security](docs/security.md)

---

## 1. How it works

```
 Any tailnet device
   |  1. "what is carbone.yockey-crop?"
   v
 Pi-hole  (100.111.135.58:53)         <- DNS. Knows the names, answers with this PC's Tailscale IP
   |  2. "100.111.135.58"
   v
 Device connects to 100.111.135.58:443 and asks for host "carbone.yockey-crop"
   v
 Caddy    (100.111.135.58:80/443)     <- Reverse proxy. Picks the app by hostname, adds HTTPS
   |  3. forwards the request
   v
 App      (host.docker.internal:4000)
```

- **Pi-hole** only does DNS. It maps names to one IP (this PC's Tailscale IP).
- **Caddy** only does routing and HTTPS. It matches the hostname in the request to a block in the [Caddyfile](Caddyfile).
- **Tailscale** only tells devices to use Pi-hole for DNS (admin console setting) and carries the traffic.
- **Caddy never touches DNS.** The two meet at the hostname only.

---

## 2. Files

| File | Purpose |
|---|---|
| [docker-compose.yml](docker-compose.yml) | Runs Pi-hole, Caddy, and the optional `whoami` demo app |
| [Caddyfile](Caddyfile) | Routing rules: name -> app, plus HTTPS from Caddy's local CA |
| [.env](.env) | Your settings (timezone, password, Tailscale IP, domain). Git-ignored |
| [.env.example](.env.example) | Template for `.env` |
| `caddy-root.crt` | Public root certificate of Caddy's local CA, exported by the installer (git-ignored). Install it on devices (section 5) |
| `etc-pihole/` | Pi-hole data, created at runtime. Git-ignored |
| [.gitignore](.gitignore) | Keeps `.env` and `etc-pihole/` out of git |
| [docs/how-it-runs.md](docs/how-it-runs.md) | Startup order, ports, request flow, where state lives |
| [docs/pihole.md](docs/pihole.md) | Pi-hole settings, blocklists, upstreams, backup, updating |
| [docs/caddy.md](docs/caddy.md) | Caddyfile explained, adding sites, certificates, logs |
| [docs/security.md](docs/security.md) | What's hardened, secrets, Tailscale ACLs, updates, backups, checklist |

Settings in `.env`:

| Variable | Meaning |
|---|---|
| `TZ` | Timezone |
| `PIHOLE_PASSWORD` | Pi-hole admin password. **Still `change-me`. Change it.** |
| `PIHOLE_UPSTREAMS` | Upstream DNS servers (default Cloudflare `1.1.1.1;1.0.0.1`) |
| `TAILSCALE_IP` | This PC's Tailscale IP (`tailscale ip -4`). Pi-hole and Caddy bind only here |
| `LOCAL_DOMAIN` | Domain suffix for your names (`yockey-crop`) |
| `PIHOLE_UI_PORT` / `DEMO_APP_PORT` | Localhost-only ports for direct access |
| `PIHOLE_IMAGE` / `CADDY_IMAGE` / `WHOAMI_IMAGE` | Container images, pinned by digest. Update deliberately (see [docs/security.md](docs/security.md)) |

---

## 3. Setup from scratch

**Prerequisites:** Docker Desktop, Tailscale installed and logged in on this PC.

1. Copy `.env.example` to `.env` and edit it. Set a real `PIHOLE_PASSWORD` and check `TAILSCALE_IP`.
2. Start the stack from this folder:
   ```powershell
   docker compose up -d
   docker compose --profile demo up -d     # optional: also starts the whoami demo
   ```
3. Test DNS against Pi-hole directly:
   ```powershell
   nslookup carbone.yockey-crop 100.111.135.58     # should return 100.111.135.58
   nslookup doubleclick.net 100.111.135.58         # ad domain: should return 0.0.0.0
   ```
4. **Tailscale admin console** (https://login.tailscale.com/admin/dns): do this or other devices will not use Pi-hole.
   1. Nameservers -> **Add nameserver** -> **Custom** -> `100.111.135.58`
   2. Turn on **Override DNS servers**
   3. Optional: add a fallback nameserver such as `1.1.1.1` (see Risks)
5. Install the certificate on each device (section 5), then open `https://carbone.yockey-crop`.

---

## 4. Day-to-day: adding apps and reloading

### Add an app
Two edits, since DNS and routing are separate:

1. **Pi-hole (name):** add `;${TAILSCALE_IP} <name>.${LOCAL_DOMAIN}` to `FTLCONF_dns_hosts` in `docker-compose.yml`.
2. **Caddy (route):** add a block to the Caddyfile:
   ```
   myapp.yockey-crop {
       tls internal
       reverse_proxy host.docker.internal:5000    # app running on this PC
       # reverse_proxy myservice:80               # or a container on this compose network
   }
   ```
3. Apply both:
   ```powershell
   docker compose up -d
   docker exec caddy caddy reload --config /etc/caddy/Caddyfile
   ```

If you do only one edit, the name will either not resolve (missing DNS entry) or not route (missing Caddy block).

### Reload after editing the Caddyfile
```powershell
docker exec caddy caddy validate --config /etc/caddy/Caddyfile   # check for mistakes first
docker exec caddy caddy reload --config /etc/caddy/Caddyfile     # apply with no downtime
docker compose restart caddy                                     # if reload misbehaves
```
A failed reload keeps the old config running.

### Viewing Caddy
Caddy has no web UI. Look at it with:
```powershell
docker compose logs -f caddy        # live request log (Ctrl+C to stop)
docker compose ps                   # is it running?
docker exec -it caddy sh            # shell inside the container
docker exec caddy wget -qO- http://localhost:2019/config/    # running config as JSON
```
In Docker Desktop, open Containers -> `caddy` for the Logs and Exec tabs.

### Maintenance
```powershell
docker compose pull; docker compose up -d     # update images
docker compose logs -f pihole                 # Pi-hole logs
docker compose down                           # stop (data kept)
```

---

## 5. Trusting the certificate

Caddy signs certs with its own local CA (`tls internal`), so every device shows a warning until it trusts `caddy-root.crt`. Tailscale can't push this for you; it has to be installed per device.

### Windows (Brave, Chrome, Edge)
These browsers use the Windows certificate store.

Current user only (no admin needed; click **Yes** on the security prompt):
```powershell
Import-Certificate -FilePath "caddy-root.crt" -CertStoreLocation Cert:\CurrentUser\Root
```
All users (PowerShell as Administrator):
```powershell
Import-Certificate -FilePath "caddy-root.crt" -CertStoreLocation Cert:\LocalMachine\Root
```
Fully quit and reopen the browser afterward.

Check or remove it:
```powershell
Get-ChildItem Cert:\CurrentUser\Root, Cert:\LocalMachine\Root | Where-Object Subject -like "*Caddy Local Authority*"
Get-ChildItem Cert:\CurrentUser\Root | Where-Object Subject -like "*Caddy Local Authority*" | Remove-Item
```

### Other devices

| Device | How |
|---|---|
| macOS | `sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain caddy-root.crt` |
| iPhone / iPad | AirDrop or download the file, install the profile, then Settings -> General -> About -> Certificate Trust Settings -> turn on |
| Android | Settings -> Security -> Install a certificate (some apps ignore user CAs) |
| Linux | Copy to `/usr/local/share/ca-certificates/`, run `update-ca-certificates` |
| Firefox (any OS) | Uses its own store: import it there, or set `security.enterprise_roots.enabled` |
| Many devices | Group Policy or Intune (Trusted Root CA), or an MDM profile |

### Re-export the cert
```powershell
docker cp caddy:/data/caddy/pki/authorities/local/root.crt .\caddy-root.crt
```
Keep the CA's private key (in the `caddy_data` volume) private. Anyone with it could create certs your devices trust.

### Avoiding per-device installs
A real certificate needs nothing installed. Buy a cheap domain (for example `yockey-crop.com`) and have Caddy get Let's Encrypt certs through the **DNS-01 challenge**, which works for names that only resolve privately. Pi-hole keeps serving the names, so nothing becomes public. It needs a Caddy build with your DNS provider's plugin (Cloudflare is easiest) and an API token. This is the better choice once you have several devices.

---

## 6. Tailnet name and Tailscale DNS

- **Renaming the tailnet** (`brumby-halfmoon.ts.net` -> `yockey-crop.ts.net`): admin console -> DNS -> **Tailnet name** -> **Rename tailnet**. You can only pick from Tailscale's generated list (use **Regenerate**); you can't type a custom name. The old name stops working, every `*.ts.net` hostname changes, and certs are reissued.
- **`*.yockey-crop` and the tailnet name are unrelated.** The first is your own local domain via Pi-hole. The second is Tailscale's `*.ts.net` name for MagicDNS.
- **MagicDNS** is left on. Turning it off stops `*.ts.net` names, including the existing Tailscale Services `carbone.<tailnet>.ts.net` and `asset-viewer.<tailnet>.ts.net` (they proxy to localhost:4000 and :3005). You'd then reach devices by Tailscale IP.
- **DNS can't map a name to a port.** That's why Caddy exists here. Tailscale Services (`tailscale serve --service`) also do it, with a `ts.net` name.
- **Don't run `tailscale serve --https=443`** while Caddy is running. Both want port 443 on the Tailscale IP.

---

## 7. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `Could not resolve host: carbone.yockey-crop` | The device isn't using Pi-hole. Check the custom nameserver and **Override DNS servers** (section 3, step 4), then run `tailscale dns status` (resolvers should list `100.111.135.58`) and `Clear-DnsClientCache`. |
| Browser says **Not secure** but "Certificate is valid" | Brave remembers an old "Proceed anyway" choice. Try a private window. If it shows a padlock there, click the lock -> Site settings -> Reset permissions, then fully restart the browser. Also check DevTools (F12) -> Console for "Mixed Content". |
| Certificate warning / `ERR_CERT_AUTHORITY_INVALID` | That device doesn't trust the CA yet (section 5), or the browser wasn't fully restarted. |
| Bare `carbone.yockey-crop` becomes a web search | Type `https://` explicitly the first time. |
| Port 53 already in use | Windows Internet Connection Sharing holds UDP 53 on all interfaces. The stack binds only to the Tailscale IP to avoid it. On Linux, set `DNSStubListener=no` in `/etc/systemd/resolved.conf`. |
| Pi-hole or Caddy won't start | Tailscale must be running, since they bind to the Tailscale IP. Check `tailscale status`, then `docker compose up -d`. |
| `pihole.yockey-crop/` returns 404 | Use `/admin` (`https://pihole.yockey-crop/admin`). |
| An app returns 502 | The app isn't running on its port, or the port in the Caddyfile is wrong. |
| DNS works on the PC but not another device | Check that the other device is on the tailnet and that **Override DNS servers** is on. Pi-hole is set to accept queries from all interfaces (`FTLCONF_dns_listeningMode=all`). |

---

## 8. Risks and notes

- **Single point of failure:** this PC is the DNS server. If it sleeps or Docker stops, every tailnet device loses DNS. Keep the PC awake, and add a fallback nameserver (for example `1.1.1.1`) in Tailscale DNS. Ad blocking is bypassed whenever a device uses the fallback.
- **Changing `FTLCONF_dns_hosts`** makes Pi-hole's Local DNS records page read-only. The compose file is the source of truth.
- **The password** in `.env` is a placeholder. Change it, then run `docker compose up -d`.
- **The `.crt` file is public**, but the CA's private key must stay in the `caddy_data` volume.
- **Plain HTTP on port 80** redirects to HTTPS. Traffic over Tailscale is also encrypted by WireGuard.
- **Hardening is on by default:** DNSSEC and rate limiting in Pi-hole; security headers, a read-only filesystem and dropped capabilities in Caddy; `no-new-privileges`, resource limits, log rotation and pinned images on all containers. Details and optional extras are in [docs/security.md](docs/security.md).
- **This folder is in OneDrive.** `.env` (your password) and `etc-pihole/` (DNS query history) sync to the cloud. See the Secrets section of [docs/security.md](docs/security.md).

---

## 9. Reference: Tailscale's built-in HTTPS (not used here)

Tailscale can issue real HTTPS certs for `*.ts.net` names without installing a CA, as long as **MagicDNS** and **HTTPS Certificates** are enabled in the admin console:

```powershell
tailscale serve --bg --https=443 http://127.0.0.1:8080       # one app per HTTPS port
tailscale serve status
tailscale serve --https=443 off
```

For a separate hostname per container, run a `tailscale/tailscale` sidecar and share its network with the app (`network_mode: service:ts-app`). Its `serve.json` is `{"TCP":{"443":{"HTTPS":true}},"Web":{"${TS_CERT_DOMAIN}:443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:80"}}}}}`. Add `tailscale funnel` for public access.

This stack uses Pi-hole + Caddy instead so you get `yockey-crop` names. The trade-off is a private CA you must install on each device.
