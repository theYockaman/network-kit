# PXE boot server (Linux)

Installs dnsmasq (DHCP + TFTP), an NFS server and a pxelinux menu that boots one image. Needs
Ubuntu or Debian (apt) and `sudo`.

```bash
network-kit install pxe --dry-run
network-kit install pxe --interface eth0 --static-ip 192.168.4.139
network-kit install pxe --image custom --custom-iso /path/image.iso --force
network-kit install pxe --image custom --image-url https://example.com/image.iso --force
```

| Option                   | Meaning                                                      | Default                      |
| ------------------------ | ------------------------------------------------------------ | ---------------------------- |
| `--interface IFACE`      | Interface to serve DHCP and TFTP on                          | `eth0`                       |
| `--static-ip IP`         | This server's IP, used for the NFS root in the boot menu     | `192.168.4.139`              |
| `--image NAME`           | `ubuntu-lts-headless` or `custom`                            | `ubuntu-lts-headless`        |
| `--base-iso PATH`        | Local ISO for the Ubuntu image (else it is downloaded)       |                              |
| `--custom-iso PATH`      | Local ISO for `--image custom`                               |                              |
| `--image-url URL`        | Download the ISO from this URL                               |                              |
| `--ubuntu-version VER`   | Ubuntu LTS release to download                               | `24.04`                      |
| `--force`                | Replace an image that is already served                      | keep it                      |
| `--dhcp-start`, `--dhcp-end` | DHCP range                                               | `192.168.4.50`–`192.168.4.150` |
| `--gateway IP`, `--dns IP` | Router and DNS server handed to clients                    | `192.168.4.139`, `8.8.8.8`   |
| `--tftp-root`, `--nfs-root`, `--iso-mount`, `--exports-file`, `--dnsmasq-conf` | Paths | `/srv/tftp`, `/srv/nfs/pxe`, `/mnt/iso`, `/etc/exports.d/pxe.exports`, `/etc/dnsmasq.conf` |
| `-n`, `--dry-run`        | Show every command and file without changing anything        |                              |

What it does: installs `dnsmasq tftpd-hpa nfs-kernel-server syslinux-common rsync curl`, backs up
`/etc/dnsmasq.conf`, writes `/etc/dnsmasq.d/pxe.conf`, copies `pxelinux.0`, downloads (or takes)
the ISO, extracts it to `<nfs-root>/ubuntu-lts` or `<nfs-root>/custom`, writes
`<tftp-root>/pxelinux.cfg/default` and the NFS export, then enables dnsmasq, tftpd-hpa and
nfs-kernel-server. Re-run it with other options to switch the served image.

Without `--image-url` or `--base-iso`, the Ubuntu ISO is looked up at releases.ubuntu.com, then on
the releases page, then on cdimage.ubuntu.com.

## systemd-resolved

When `systemd-resolved` is active, dnsmasq runs DHCP/TFTP-only (`port=0`) to avoid a port-53
clash, uses `bind-dynamic`, and the installer waits up to 30 s for the static IP before starting
the services. To have dnsmasq serve DNS too:

```bash
sudo systemctl disable --now systemd-resolved
sudo rm -f /etc/resolv.conf
sudo ln -s /run/systemd/resolve/resolv.conf /etc/resolv.conf
```
