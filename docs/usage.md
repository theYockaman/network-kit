# Usage

## Interactive menu

Run `network-utility` with no arguments and pick an item. You are prompted for the values it needs.

## CLI

```
network-utility install <name> [options]
network-utility delete
network-utility help
```

| `<name>` | Platforms | Main options |
|---|---|---|
| `static-ip` | all | Ubuntu: `--interface --address --gateway --apply`. macOS: `--service --address --gateway --nameservers`. Windows: `-Interface -Address -Gateway -Nameservers` |
| `pxe` | Ubuntu | `--interface --static-ip --image --custom-iso --image-url --force` |
| `tailscale` | all | `--authkey --hostname --up` (Windows: `-Up -AuthKey`) |
| `tailscale-stack` | Ubuntu | `--dir --password --uninstall --dry-run` |
| `nordvpn` | all | optional token argument |
| `ssh`, `python` | Ubuntu | none |

Run `network-utility install <name> --help` for the exact options on your platform, and use `--dry-run` (`-DryRun` on Windows) to preview.

## Exit codes

`0` success, `1` runtime error, `2` bad arguments.
