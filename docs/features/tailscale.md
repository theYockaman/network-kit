# Tailscale

```bash
network-kit install tailscale
network-kit install tailscale --authkey --hostname myserver --up   # asks for the key, hidden
network-kit install tailscale --dry-run
```

| OS      | Installs with                                                   |
| ------- | --------------------------------------------------------------- |
| Linux   | Tailscale's official script (`curl -fsSL https://tailscale.com/install.sh \| sh`) |
| macOS   | `brew install --cask tailscale`                                 |
| Windows | `winget install --id Tailscale.Tailscale`                       |

It is skipped when Tailscale is already installed.

| Option              | Meaning                                                                  |
| ------------------- | ------------------------------------------------------------------------ |
| `--authkey [KEY]`   | Auth key for `tailscale up`. Give the flag alone to be asked without echo |
| `--hostname NAME`   | Device name on the tailnet                                               |
| `--up`              | Run `tailscale up` after installing (`sudo` on Linux)                    |
| `-n`, `--dry-run`   | Show the commands without running them                                   |

The auth key is never printed or put on a command line: it is written to a private temporary file
and passed as `tailscale up --authkey file:<path>`, then the file is deleted. Passing the key as
`--authkey KEY` still leaves it in your shell history, so prefer the prompt.

Without `--up`, run `sudo tailscale up` yourself to log in. Pair with the
[Tailscale stack](tailscale-stack.md) for private DNS and HTTPS.
