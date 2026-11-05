# Caddy

Caddy is the reverse proxy. It receives every HTTPS request on `100.111.135.58:443`, picks the right app by hostname, and forwards it. It also provides the HTTPS certificates, security headers, compression, and access logs.

Version in use: Caddy 2.11.

## The Caddyfile

The file is [../Caddyfile](../Caddyfile). It has two parts.

### 1. A shared snippet
```
(common) {
	tls internal
	encode zstd gzip
	header {
		Strict-Transport-Security "max-age=2592000"
		X-Content-Type-Options "nosniff"
		?Referrer-Policy "no-referrer"
		?X-Frame-Options "SAMEORIGIN"
		-Server
	}
	log
}
```

| Line | Effect |
|---|---|
| `tls internal` | Certificates come from Caddy's own local CA, not Let's Encrypt. Works for private names but needs `caddy-root.crt` installed on devices |
| `encode zstd gzip` | Compresses responses |
| `Strict-Transport-Security` | Browsers insist on HTTPS for this site for 30 days. Kept short because the CA is private: if the CA ever changes, a long HSTS would lock you out until it expires |
| `X-Content-Type-Options: nosniff` | Stops browsers guessing content types |
| `?Referrer-Policy`, `?X-Frame-Options` | The `?` means "only set if the app didn't set its own", so apps with their own policy (Carbone sets a strict CSP) are not overridden |
| `-Server` | Removes the `Server` header |
| `log` | Writes JSON access logs to the container's output (`docker compose logs caddy`) |

### 2. One block per site
```
carbone.yockey-crop {
	import common
	reverse_proxy host.docker.internal:4000
}
```
`import common` pulls in the snippet. `reverse_proxy` is the destination:

| Destination | Use it for |
|---|---|
| `host.docker.internal:4000` | An app listening on this PC's ports (Carbone, asset-viewer) |
| `pihole:80`, `whoami:80` | Containers in this compose file, by service name |
| `otherstack-web-1:80` | A container in another compose project (needs to share a Docker network) |

## Adding a site

1. Add the name to Pi-hole's `FTLCONF_dns_hosts` (see [pihole.md](pihole.md)) and run `docker compose up -d`.
2. Add a block to the Caddyfile:
   ```
   myapp.yockey-crop {
   	import common
   	reverse_proxy host.docker.internal:5000
   }
   ```
3. Reload:
   ```powershell
   docker exec caddy caddy validate --config /etc/caddy/Caddyfile
   docker exec caddy caddy reload --config /etc/caddy/Caddyfile
   ```

Caddy issues the certificate for the new name automatically the first time it is requested.

## Other useful blocks

**Password-protect an app that has no login of its own** (basic auth):
```
secret.yockey-crop {
	import common
	basic_auth {
		nathan <hash>
	}
	reverse_proxy host.docker.internal:5000
}
```
Make the hash with `docker exec -it caddy caddy hash-password` (it prompts for the password) and paste the result in place of `<hash>`.

**Serve part of a site on a path:**
```
tools.yockey-crop {
	import common
	handle_path /api/* {
		reverse_proxy host.docker.internal:6000
	}
	handle {
		reverse_proxy host.docker.internal:6001
	}
}
```

**An app that serves HTTPS itself (self-signed):**
```
	reverse_proxy https://host.docker.internal:9443 {
		transport http {
			tls_insecure_skip_verify
		}
	}
```
Only use `tls_insecure_skip_verify` for a trusted local upstream.

**Change the headers for one site:** put a `header` block in that site after `import common`. Later lines override the snippet.

## Certificates and the local CA

- Caddy creates a root CA the first time it runs, stored in the `caddy_data` volume at `/data/caddy/pki/authorities/local/`.
- Site certificates are issued from it and renewed automatically. Each is short-lived.
- Devices must trust the **root** (`caddy-root.crt`), not each site's certificate. See the README, section 5.
- Re-export the root:
  ```powershell
  docker cp caddy:/data/caddy/pki/authorities/local/root.crt .\caddy-root.crt
  ```
- The root's private key is in the volume. Treat the volume as a secret. Whoever holds it can create certificates your devices trust.
- Deleting `caddy_data` creates a new CA, and every device then needs the new `caddy-root.crt`.

## Logs

```powershell
docker compose logs -f caddy
docker compose logs --since 10m caddy | Select-String '"status":5'    # recent 5xx errors
```
Each line is JSON with the host, path, status code, duration, and client address. Behind Docker Desktop the client address is often the Docker gateway rather than the real device.

## Security notes

- Caddy listens only on the Tailscale IP, so it's reachable only from the tailnet. Binding is the main access control. Restrict who inside the tailnet can reach it with Tailscale ACLs (see [security.md](security.md)).
- Don't filter by `remote_ip` in the Caddyfile. Docker Desktop NAT rewrites client addresses, so such rules wouldn't match the real devices.
- The container runs with a read-only filesystem, no capabilities except binding ports 80/443, and no privilege escalation.
- Every site in the Caddyfile is open to the whole tailnet unless it has its own login or `basic_auth`.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| Browser certificate warning | The device doesn't trust `caddy-root.crt`, or the browser needs a full restart |
| `502 Bad Gateway` | The app isn't running or the port in the Caddyfile is wrong. `docker compose logs caddy` shows the upstream error |
| Name doesn't resolve | Missing from Pi-hole `dns.hosts`, or the device isn't using Pi-hole |
| Connection refused / timeout | Caddy isn't running (`docker compose ps`), or Tailscale is down so Caddy couldn't bind |
| `caddy reload` says it failed | Fix the error it prints. The old config keeps running |
| The site loads but shows "Not secure" | A mixed-content resource (`http://`) on the page, or a remembered browser exception. See the README troubleshooting |
| Config valid but nothing changed | You edited a different file. The container reads `./Caddyfile` in this folder |
