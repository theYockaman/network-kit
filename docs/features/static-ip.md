# Static IP

| OS | Mechanism |
|---|---|
| Ubuntu | netplan config for one interface |
| macOS | `networksetup` on a network service (e.g. Wi-Fi) |
| Windows | PowerShell network cmdlets (elevated) |

```bash
# Ubuntu: preview, then apply
network-utility install static-ip --interface eth0 --address 192.168.4.139/24 --gateway 192.168.4.1
sudo network-utility install static-ip --interface eth0 --address 192.168.4.139/24 --gateway 192.168.4.1 --apply
```

```powershell
# Windows
network-utility install static-ip -Interface Ethernet -Address 192.168.1.50/24 -Gateway 192.168.1.1 -Nameservers 1.1.1.1,8.8.8.8
```

Without `--apply` (Ubuntu) nothing is changed. Applying over SSH can drop your session if the address is wrong.
