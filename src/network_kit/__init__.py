"""network-kit: set up network services from one command, on Linux, macOS and Windows.

Static IPs, a PXE boot server, Tailscale, NordVPN, SSH, Python, and a Pi-hole + Caddy stack for a
tailnet.
"""

from .installers import (
    NordVpnOptions,
    PxeOptions,
    StaticIpOptions,
    TailscaleOptions,
    TailscaleStackOptions,
    install_nordvpn,
    install_pxe,
    install_python,
    install_ssh,
    install_static_ip,
    install_tailscale,
    install_tailscale_stack,
)
from .platforms import (
    InstallError,
    Platform,
    UnsupportedPlatformError,
    detect_platform,
)
from .runner import CommandError, Runner

__all__ = [
    "CommandError",
    "InstallError",
    "NordVpnOptions",
    "Platform",
    "PxeOptions",
    "Runner",
    "StaticIpOptions",
    "TailscaleOptions",
    "TailscaleStackOptions",
    "UnsupportedPlatformError",
    "detect_platform",
    "install_nordvpn",
    "install_pxe",
    "install_python",
    "install_ssh",
    "install_static_ip",
    "install_tailscale",
    "install_tailscale_stack",
]
