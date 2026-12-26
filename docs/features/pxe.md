# PXE boot server (Linux)

Boots other computers over the network, so you can:

- **install** an OS (Ubuntu Server by default) without a USB stick,
- **save** a finished computer's disk as an image on the server (`--clone`), and
- **copy** that image to new builds (`--clone`).

It installs dnsmasq (DHCP + TFTP), an NFS server and a boot menu for BIOS and 64-bit UEFI
computers. Needs a 64-bit PC (amd64) with Ubuntu or Debian (apt), `sudo`, a static IP
([static-ip](static-ip.md)) and a wired network.

```bash
network-kit install pxe --clone --proxy-dhcp --interface eth0 --static-ip 192.168.4.139 --dry-run
network-kit install pxe --clone --proxy-dhcp --interface eth0 --static-ip 192.168.4.139
network-kit install pxe --image custom --custom-iso /path/image.iso --force
network-kit install pxe --image custom --image-url https://example.com/image.iso --force
```

**Use `--proxy-dhcp` on any network that already has a router.** Without it this server hands out
IP addresses itself, with itself as the gateway, and other devices on the network can lose their
internet connection. Leave it out only on a separate network with no other DHCP server.

| Option                   | Meaning                                                      | Default                      |
| ------------------------ | ------------------------------------------------------------ | ---------------------------- |
| `--interface IFACE`      | Interface to serve DHCP and TFTP on                          | `eth0`                       |
| `--static-ip IP`         | This server's IP, used in the boot menu                      | `192.168.4.139`              |
| `--proxy-dhcp`           | Keep the router's DHCP and only add the boot information     | off                          |
| `--clone`                | Also serve Clonezilla to save and copy disks                 | off                          |
| `--images-dir PATH`      | Where saved images are kept                                  | `/srv/pxe-images`            |
| `--image-clients CIDR`   | Network that may read and write the images                   | the /24 of `--static-ip`     |
| `--clonezilla-version VER` | [Clonezilla live release](https://clonezilla.org/downloads.php) to download | `20261219-stonking` |
| `--clonezilla-iso PATH`  | Local Clonezilla live ISO (amd64)                            | download                     |
| `--image NAME`           | `ubuntu-lts-headless` or `custom`                            | `ubuntu-lts-headless`        |
| `--base-iso PATH`        | Local ISO for the Ubuntu image                               | download                     |
| `--custom-iso PATH`      | Local ISO for `--image custom`                               |                              |
| `--image-url URL`        | Download the ISO from this URL                               |                              |
| `--ubuntu-version VER`   | Ubuntu LTS release to download                               | `24.04`                      |
| `--force`                | Replace the served installer and Clonezilla (never your saved images) | keep them           |
| `--dhcp-start`, `--dhcp-end` | DHCP range (unused with `--proxy-dhcp`)                  | `192.168.4.50`–`192.168.4.150` |
| `--gateway IP`, `--dns IP` | Router and DNS server handed to clients (unused with `--proxy-dhcp`) | `192.168.4.139`, `8.8.8.8` |
| `--tftp-root`, `--nfs-root`, `--iso-mount`, `--exports-file`, `--dnsmasq-conf` | Paths | `/srv/tftp`, `/srv/nfs/pxe`, `/mnt/iso`, `/etc/exports.d/pxe.exports`, `/etc/dnsmasq.conf` |
| `-n`, `--dry-run`        | Show every command and file without changing anything        |                              |

`--image custom` works with Ubuntu live ISOs, which have `casper/vmlinuz` and `casper/initrd`. Other
ISOs, Windows included, are refused; set Windows up once and copy it with `--clone` instead.

Re-run it with other options to switch the served image. Keep `--clone` and `--proxy-dhcp` on each
re-run: the menu and DHCP settings are written from the options you give.

## Copy one computer to new builds

On each computer, open the one-time boot menu (often F12, F11, F10 or Esc) and pick the network
card (PXE, IPv4). With `--clone` the menu is:

| Entry | What it does |
| ----- | ------------ |
| Start from this computer's disk | Default after 20 seconds, so nothing is erased by accident |
| Save this computer's disk as an image | Asks for a name and the disk, then saves it to `--images-dir` |
| Copy a saved image to this computer (ERASES its disk) | Asks for the image and the disk, and confirms before erasing |
| Install ubuntu-lts | The Ubuntu Server installer |
| Clonezilla (all options) | Everything else, such as single partitions |

1. **Set up one computer** with the OS, updates and programs every build should have.
2. **Prepare it** (below), shut it down, and don't start it from its disk again before step 3.
3. Boot it from the network and choose **Save this computer's disk as an image**.
4. Boot each new computer from the network and choose **Copy a saved image to this computer**.
   Partitions are stretched to fill a larger disk.

The new disk must be at least as large as the original one. Shrink the original's partitions and
use a smaller disk for it if your new builds have smaller ones. The new computers must start the
same way as the original (both UEFI or both BIOS).

### Prepare the computer first

A copy is identical, down to the ids that must be unique on a network. Remove them before saving.

**Ubuntu or Debian** (new ones are made on the first start):

```bash
sudo truncate -s 0 /etc/machine-id
sudo rm -f /var/lib/dbus/machine-id && sudo ln -s /etc/machine-id /var/lib/dbus/machine-id
sudo rm -f /etc/ssh/ssh_host_*
printf '[Service]\nExecStartPre=\nExecStartPre=/usr/bin/ssh-keygen -A\nExecStartPre=/usr/sbin/sshd -t\n' |
  sudo install -D -m 644 /dev/stdin /etc/systemd/system/ssh.service.d/new-host-keys.conf
sudo poweroff
```

Then give each copy its own name with `sudo hostnamectl set-hostname <name>`. If Tailscale is on
the original, run `sudo tailscale logout` before saving and log in again on each copy; otherwise
the copies share one identity.

**Windows**: turn off BitLocker and wait until the disk is decrypted, then run
`C:\Windows\System32\Sysprep\sysprep.exe /generalize /oobe /shutdown`. Each copy starts at the
Windows setup screens and needs its own license.

## Security

An image holds everything on the disk, including password hashes, keys and saved logins. NFS has no
password: **every device in `--image-clients` can read, change and delete the images**, and anyone
who can boot from the network can use the menu. Use it on a network you trust, narrow
`--image-clients` if you can, and turn the server off when you're done:

```bash
sudo systemctl disable --now dnsmasq nfs-kernel-server   # off
sudo systemctl enable --now dnsmasq nfs-kernel-server    # on again
```

On the server the images folder belongs to `nobody` with mode 700, so use `sudo` to look in it. Images
aren't backed up; copy the folder somewhere else if you'd miss them.

Secure Boot can stay on: the boot loader is Ubuntu's signed one, and the default Clonezilla release
is Ubuntu-based to match. Debian-based Clonezilla releases (such as `3.3.5-12`) need Secure Boot off.

## What it does

Installs `dnsmasq nfs-kernel-server pxelinux syslinux-common rsync curl`, backs up
`/etc/dnsmasq.conf` and writes `/etc/dnsmasq.d/pxe.conf`. Copies the BIOS boot loader (pxelinux) and
the signed UEFI ones (shim and GRUB, unpacked from their packages but not installed) to the TFTP
root. Downloads (or takes) the ISO, extracts it to `<nfs-root>/ubuntu-lts` or `<nfs-root>/custom`,
and copies its kernel and initrd to the TFTP root; with `--clone`, the same for
`<nfs-root>/clonezilla`, plus the images folder. Writes the boot menus
(`<tftp-root>/pxelinux.cfg/default` for BIOS, `<tftp-root>/grub/grub.cfg` for UEFI) and the NFS
exports, turns off `tftpd-hpa` if it is installed (dnsmasq serves TFTP), and restarts dnsmasq.

Without `--image-url` or `--base-iso`, the Ubuntu ISO is looked up at releases.ubuntu.com, then on
the releases page, then on cdimage.ubuntu.com. The downloads take about 4 GB.

If a firewall is on, allow UDP 67, 69 and 4011, NFS (2049) and rpcbind (111) from your network.
Clonezilla mounts the images with NFS 3, which also uses a changing `mountd` port, so allowing all
traffic from the build network is simplest: `sudo ufw allow from 192.168.4.0/24`.

## systemd-resolved

When `systemd-resolved` is active, dnsmasq runs DHCP/TFTP-only (`port=0`) to avoid a port-53
clash, uses `bind-dynamic`, and the installer waits up to 30 s for the static IP before starting
the services. To have dnsmasq serve DNS too:

```bash
sudo systemctl disable --now systemd-resolved
sudo rm -f /etc/resolv.conf
sudo ln -s /run/systemd/resolve/resolv.conf /etc/resolv.conf
```
