# Architecture

```
ubuntu/bin/network-utility     dispatcher: whiptail menu or `install <name>` CLI
   ├─ sources lib/utils.sh     exit_program, delete_app
   └─ runs    lib/install/<name>.sh    one self-contained script per feature
macos/bin/network-utility      bash dispatcher (networksetup, Homebrew)
windows/network-utility.ps1    PowerShell dispatcher (winget)
stacks/tailscale-stack/        Docker Compose project, OS-independent
*/install-tailscale-stack.*    per-OS installers: render .env, run `docker compose up -d`
```

## Path resolution (Ubuntu)

The CLI looks for installers in `/usr/local/lib/network-utility/install/` first, then falls back to the repo-relative `ubuntu/lib/install/`. It works both installed and from a checkout.

## Conventions

- One installer per feature; idempotent; `set -euo pipefail`.
- Installers take flags rather than prompting, so the menu and the CLI share one code path.
- Secrets (`.env`, auth keys, Pi-hole data) are generated at install time and never committed.
- Shell scripts use LF endings; PowerShell uses CRLF (see `.gitattributes`).

## Tailscale stack data flow

```
device -> Pi-hole (name -> Tailscale IP) -> Caddy (name -> app, HTTPS)
```

Details: [stack docs](../stacks/tailscale-stack/docs/how-it-runs.md).
