# PXE boot server (Ubuntu only)

Installs dnsmasq (DHCP/TFTP), NFS and boot files for network installs.

```bash
sudo network-utility install pxe --interface eth0 --static-ip 192.168.4.139
sudo network-utility install pxe --image custom --custom-iso /path/image.iso --force
sudo network-utility install pxe --image custom --image-url https://example.com/image.iso --force
network-utility install pxe --dry-run
```

| Option | Meaning |
|---|---|
| `--interface IFACE` | Interface to serve on (default `eth0`) |
| `--static-ip IP` | PXE/NFS host IP (default `192.168.4.139`) |
| `--image NAME` | `ubuntu-lts-headless` or `custom` |
| `--custom-iso PATH`, `--image-url URL` | Source for `custom` |
| `--force` | Overwrite an existing image |
| `--dry-run` | Preview only |

## systemd-resolved

When `systemd-resolved` is active, dnsmasq runs DHCP/TFTP-only (`port=0`) to avoid a port-53 clash, uses `bind-dynamic`, and waits for the static IP before starting. To have dnsmasq serve DNS too:

```bash
sudo systemctl disable --now systemd-resolved
sudo rm -f /etc/resolv.conf
sudo ln -s /run/systemd/resolve/resolv.conf /etc/resolv.conf
```

`pxe/setup-pxe.sh` is an older standalone version of this installer, kept for reference.
