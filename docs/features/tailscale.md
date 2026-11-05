# Tailscale

```bash
sudo network-utility install tailscale
sudo network-utility install tailscale --authkey tskey-... --hostname myserver --up
network-utility install tailscale --dry-run
```

```powershell
network-utility install tailscale -Up -AuthKey tskey-...
```

| Option | Meaning |
|---|---|
| `--authkey KEY` | Auth key (never echoed) |
| `--hostname NAME` | Device name on the tailnet |
| `--up` | Run `tailscale up` after install |
| `--dry-run` | Preview only |

Without `--up`, run `sudo tailscale up` yourself to log in. Pair with the [Tailscale stack](tailscale-stack.md) for private DNS and HTTPS.
