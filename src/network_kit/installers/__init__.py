"""One module per ``network-kit install <name>`` installer.

Each ``install_*`` function takes a :class:`~network_kit.Runner` and the target
:data:`~network_kit.Platform`, makes every change through the runner (so a dry run shows them all
and changes nothing), and returns a summary for the user. What an installer writes is built by a
pure ``render_*`` function, so it can be checked without touching the system.
"""

from ._pxe_boot import BootEntry, render_grub_cfg, render_pxelinux_cfg
from .nordvpn import NordVpnOptions, install_nordvpn
from .pxe import (
    PxeOptions,
    boot_entries,
    install_pxe,
    render_dnsmasq_conf,
    render_exports,
    render_images_export,
    render_pxelinux_menu,
)
from .python_venv import install_python
from .ssh import install_ssh
from .static_ip import (
    StaticIpOptions,
    install_static_ip,
    netmask,
    render_netplan,
    static_ip_defaults,
    windows_dhcp_script,
    windows_static_ip_script,
)
from .tailscale import TailscaleOptions, install_tailscale, tailscale_up_command
from .tailscale_stack import (
    TailscaleStackOptions,
    default_stack_dir,
    install_tailscale_stack,
    render_env,
    stack_files,
)

__all__ = [
    "BootEntry",
    "NordVpnOptions",
    "PxeOptions",
    "StaticIpOptions",
    "TailscaleOptions",
    "TailscaleStackOptions",
    "boot_entries",
    "default_stack_dir",
    "install_nordvpn",
    "install_pxe",
    "install_python",
    "install_ssh",
    "install_static_ip",
    "install_tailscale",
    "install_tailscale_stack",
    "netmask",
    "render_dnsmasq_conf",
    "render_env",
    "render_exports",
    "render_grub_cfg",
    "render_images_export",
    "render_netplan",
    "render_pxelinux_cfg",
    "render_pxelinux_menu",
    "stack_files",
    "static_ip_defaults",
    "tailscale_up_command",
    "windows_dhcp_script",
    "windows_static_ip_script",
]
