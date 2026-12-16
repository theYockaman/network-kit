# Static IP

| OS      | Mechanism                                                         | Needs                |
| ------- | ----------------------------------------------------------------- | -------------------- |
| Linux   | A netplan file for one interface (`/etc/netplan/01-pxe-static.yaml`) | `sudo`             |
| macOS   | `networksetup` on a network service (e.g. `Wi-Fi`)                | `sudo`               |
| Windows | The NetTCPIP PowerShell cmdlets on an interface alias             | An elevated terminal |

```bash
# Linux: preview, then write the netplan file, then apply it
network-kit install static-ip --interface eth0 --address 192.168.4.139/24 --gateway 192.168.4.1 --dry-run
network-kit install static-ip --interface eth0 --address 192.168.4.139/24 --gateway 192.168.4.1 --apply

# macOS
network-kit install static-ip --service Wi-Fi --address 192.168.1.50/24 --gateway 192.168.1.1 --nameservers 1.1.1.1,8.8.8.8
network-kit install static-ip --service Wi-Fi --dhcp

# Windows (elevated)
network-kit install static-ip --interface Ethernet --address 192.168.1.50/24 --gateway 192.168.1.1
network-kit install static-ip --interface Ethernet --dhcp
```

| Option                     | Meaning                                                    | Default                                     |
| -------------------------- | ---------------------------------------------------------- | ------------------------------------------- |
| `--interface`, `--service` | Interface (Linux, Windows) or network service (macOS)      | `eth0` / `Wi-Fi` / `Ethernet`               |
| `--address ADDR/CIDR`      | IPv4 address with prefix length                            | Linux `192.168.4.139/24`; required elsewhere |
| `--gateway IP`             | IPv4 default gateway                                       | Linux `192.168.4.1`; required elsewhere     |
| `--nameservers CSV`        | DNS servers, comma-separated                               | `8.8.8.8` (none on macOS)                   |
| `--file PATH`              | netplan file to write (Linux)                              | `/etc/netplan/01-pxe-static.yaml`           |
| `--apply`                  | Run `netplan apply` after writing (Linux)                  | off                                         |
| `--dhcp`                   | Switch back to DHCP (macOS, Windows)                       | off                                         |
| `-y`, `--yes`              | Don't ask before changing anything                         | ask                                         |
| `-n`, `--dry-run`          | Show the commands and the file without changing anything   |                                             |

The address, gateway and DNS servers are checked before anything changes. In a terminal, a missing
address or gateway is asked for; in a script it is an error.

On Linux the existing `/etc/netplan/*.yaml` files are first copied to
`/etc/netplan/backup-<timestamp>/`. Without `--apply` nothing takes effect until you run
`sudo netplan apply`. Applying over SSH can drop your session if the address is wrong, so preview
with `--dry-run` first and keep console access.
