# Architecture

```
network-kit (console script)
  └─ cli.run(argv)                 parses the command, asks for missing values in a terminal,
     │                             runs the menu; returns (exit code, output), never prints
     └─ installers/<name>.py       one module per `install <name>`; builds the plan per OS
          ├─ render_*()            pure functions for every file written (netplan YAML,
          │                        dnsmasq, boot menus, NFS exports, the stack's .env)
          └─ Runner                every command and file write goes through it
               ├─ run / write / mkdir / copy_tree / chmod / powershell   (changes)
               └─ capture / which / exists / glob / is_admin / url_*     (read-only questions)
stacks/tailscale-stack/            package data: Docker Compose stack, deployed by
                                   `install tailscale-stack`
```

## Dry run

`Runner(dry_run=True)` echoes every change as `+ <command>` (files as a here-document with their
content, secrets masked) and does nothing. Read-only questions still run, so the plan matches the
machine: whether Tailscale is installed, whether `/etc/dnsmasq.conf` exists, whether
`systemd-resolved` is active.

## sudo and elevation

Commands that need root are marked `sudo=True`. On Linux and macOS the default runner prefixes
them with `sudo` unless already root; root-only files are written with `sudo tee`. Windows has no
`sudo`: `static-ip` checks for an elevated terminal instead.

## Platforms

`detect_platform()` maps `sys.platform` to `linux`, `macos` or `windows`. Each installer takes the
platform as an argument, so tests can plan a Linux install on any machine. Installers that only
work on one OS raise `UnsupportedPlatformError`.

## Secrets

The Tailscale auth key reaches `tailscale up` through a private temporary file
(`--authkey file:<path>`). The Pi-hole password is only written to `.env` (mode 600). The NordVPN
token has to be an argument of `nordvpn login`; it is masked in the output. Every secret is listed
in `secrets=` so the runner masks it as `****`.

## PXE boot flow

```
new computer -> DHCP (address: router or dnsmasq; boot file: dnsmasq)
  BIOS: pxelinux.0 -> pxelinux.cfg/default     UEFI: bootx64.efi (shim) -> grubx64.efi -> grub/grub.cfg
  -> kernel + initrd over TFTP -> installer or Clonezilla over NFS (read-only)
     -> Clonezilla reads and writes disk images over NFS (/srv/pxe-images)
```

Both menus are rendered from the same `BootEntry` list (`installers/_pxe_boot.py`).

## Tailscale stack data flow

```
device -> Pi-hole (name -> Tailscale IP) -> Caddy (name -> app, HTTPS)
```

Details: [stack docs](../src/network_kit/stacks/tailscale-stack/docs/how-it-runs.md).
