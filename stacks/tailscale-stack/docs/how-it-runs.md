# How the stack runs

What starts, in what order, what listens where, and what happens to a request. Read this to understand the moving parts before changing anything.

## Components

| Piece | Where it runs | Job |
|---|---|---|
| Tailscale | Windows service on this PC | Private network (WireGuard), gives this PC the IP `100.111.135.58`, pushes DNS settings to devices |
| Docker Desktop | Windows, WSL2 backend | Runs the containers |
| `pihole` container | Docker | DNS server, ad/tracker blocking, local names |
| `caddy` container | Docker | Reverse proxy, HTTPS termination, security headers |
| `whoami` container | Docker (profile `demo`) | Test app |
| Your apps (Carbone, asset-viewer) | Docker/host on this PC, ports 4000/3005 | The actual services |

Pi-hole and Caddy are published only on the Tailscale IP (`100.111.135.58`). They are not reachable from your LAN or the internet, only from devices on your tailnet.

## Ports

| Address | Port | Owner | Purpose |
|---|---|---|---|
| `100.111.135.58` | 53 TCP/UDP | Pi-hole | DNS for the tailnet |
| `100.111.135.58` | 80 | Caddy | Redirects to HTTPS |
| `100.111.135.58` | 443 | Caddy | HTTPS for every `*.yockey-crop` site |
| `127.0.0.1` | 8080 | Pi-hole | Direct admin UI, this PC only (`http://localhost:8080/admin`) |
| `127.0.0.1` | 8081 | whoami | Demo app, this PC only |

Why not `0.0.0.0:53`? Windows Internet Connection Sharing already holds UDP 53 on all interfaces, and binding to the Tailscale IP keeps DNS off your LAN as well.

## Startup order

1. Windows boots. Tailscale and Docker Desktop start (set both to start with Windows).
2. Docker starts containers with `restart: unless-stopped`. `caddy` waits for `pihole` (`depends_on`).
3. Pi-hole and Caddy bind to `100.111.135.58`. **If Tailscale isn't up yet, the bind fails and the container exits or restarts.** After Tailscale connects, `docker compose up -d` brings them back.
4. Pi-hole loads its blocklists (gravity) from `etc-pihole/`, starts the resolver, and publishes the local names from `FTLCONF_dns_hosts`.
5. Caddy reads the Caddyfile, loads (or creates) its local CA and per-site certificates from the `caddy_data` volume, and starts serving.

## A request, end to end

`https://carbone.yockey-crop` from your laptop (on the tailnet):

1. **Tailscale DNS setting:** the laptop's resolver is `100.111.135.58` (admin console custom nameserver, with Override DNS on).
2. **DNS query:** the laptop asks Pi-hole for `carbone.yockey-crop`. Pi-hole finds it in `dns.hosts` and answers `100.111.135.58`. Other names (`google.com`) are checked against blocklists, then forwarded to the upstream (`1.1.1.1`) with DNSSEC validation.
3. **TCP/TLS:** the laptop connects to `100.111.135.58:443`, WireGuard-encrypted by Tailscale. The TLS handshake names the site (SNI = `carbone.yockey-crop`), and Caddy presents the certificate its local CA issued for that name.
4. **Browser trust check:** the laptop accepts the certificate only if it trusts `caddy-root.crt`.
5. **Routing:** Caddy matches the `Host` header to the `carbone.yockey-crop` block, adds the security headers, and proxies to `host.docker.internal:4000`.
6. **Response:** the app answers, Caddy adds headers and compression, and the browser renders the page.

`http://` on port 80 gets a 308 redirect to `https://`.

## Where state lives

| What | Where | Back it up? |
|---|---|---|
| Pi-hole settings, lists, query database | `etc-pihole/` (bind mount) | Yes |
| Caddy's CA key, certificates | Docker volume `tailscale-stack_caddy_data` | Yes (secret) |
| Caddy runtime config cache | Docker volume `tailscale-stack_caddy_config` | No |
| Your settings | `.env` | Yes (secret) |
| Routing rules | `Caddyfile`, `docker-compose.yml` | In git/OneDrive |

If you lose `caddy_data`, Caddy generates a new CA and you must reinstall `caddy-root.crt` on every device.

## Container runtime profile

| Container | Filesystem | Capabilities | Extra |
|---|---|---|---|
| `caddy` | read-only (`/tmp` tmpfs; `/data`, `/config` volumes) | none, except `NET_BIND_SERVICE` (ports 80/443) | no-new-privileges, 256 MB, 200 pids |
| `pihole` | writable (needs to manage its config) | Docker defaults | no-new-privileges, 512 MB, 200 pids |
| `whoami` | read-only | none | no-new-privileges, 64 MB |

All three rotate logs at 3 files x 10 MB so they can't fill the disk.

## Useful checks

```powershell
docker compose ps                                   # all running?
docker compose logs -f caddy                        # requests and TLS events
docker compose logs -f pihole                       # DNS startup and errors
docker exec pihole pihole status                    # FTL listening on 53?
nslookup carbone.yockey-crop 100.111.135.58         # does Pi-hole answer?
tailscale dns status                                # is the device using Pi-hole?
docker stats --no-stream pihole caddy               # memory/CPU vs the limits
```
