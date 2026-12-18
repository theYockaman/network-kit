"""``install static-ip``: a static IPv4 address.

Linux writes a netplan file, macOS uses ``networksetup`` and Windows the NetTCPIP PowerShell
cmdlets.
"""

from __future__ import annotations

import ipaddress
import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import PurePath, PurePosixPath

from ..platforms import InstallError, Platform
from ..runner import CommandError, Runner

__all__ = [
    "NETPLAN_DIR",
    "NETPLAN_FILE",
    "StaticIpDefaults",
    "StaticIpOptions",
    "install_static_ip",
    "netmask",
    "render_netplan",
    "static_ip_defaults",
    "windows_dhcp_script",
    "windows_static_ip_script",
]

NETPLAN_DIR = PurePosixPath("/etc/netplan")
#: The netplan file the old Bash installer wrote, kept as the default.
NETPLAN_FILE = NETPLAN_DIR / "01-pxe-static.yaml"

_LINUX_INTERFACE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.@-]*$")


@dataclass(frozen=True, slots=True)
class StaticIpDefaults:
    """The values ``install static-ip`` uses when an option is left out, per operating system."""

    interface: str
    address: str | None
    gateway: str | None
    nameservers: tuple[str, ...]


def static_ip_defaults(platform: Platform) -> StaticIpDefaults:
    """The defaults of the old per-OS scripts.

    Linux has a full example network; macOS and Windows need ``--address`` and ``--gateway``.

    Example:
        >>> static_ip_defaults("macos").interface
        'Wi-Fi'
    """
    match platform:
        case "linux":
            return StaticIpDefaults("eth0", "192.168.4.139/24", "192.168.4.1", ("8.8.8.8",))
        case "macos":
            return StaticIpDefaults("Wi-Fi", None, None, ())
        case "windows":
            return StaticIpDefaults("Ethernet", None, None, ("8.8.8.8",))


@dataclass(frozen=True, slots=True)
class StaticIpOptions:
    """What ``install static-ip`` should set.

    Attributes:
        interface: Network interface (Linux), network service such as ``Wi-Fi`` (macOS) or
            interface alias (Windows).
        address: IPv4 address with prefix length, such as ``192.168.4.139/24``. Not used with
            ``dhcp``.
        gateway: IPv4 default gateway. Not used with ``dhcp``.
        nameservers: DNS servers, in order.
        netplan_file: The netplan file to write (Linux).
        apply: Run ``netplan apply`` after writing (Linux; macOS and Windows always apply).
        dhcp: Switch back to DHCP instead (macOS and Windows).
        yes: Don't ask before changing anything.
    """

    interface: str
    address: str = ""
    gateway: str = ""
    nameservers: tuple[str, ...] = ()
    netplan_file: PurePath = NETPLAN_FILE
    apply: bool = False
    dhcp: bool = False
    yes: bool = False


def _interface_address(address: str) -> ipaddress.IPv4Interface:
    if "/" not in address:
        raise InstallError(
            f"--address must include a prefix length, e.g. 192.168.1.50/24: {address}"
        )
    try:
        interface = ipaddress.IPv4Interface(address)
    except ValueError:
        raise InstallError(f"--address is not an IPv4 address with prefix: {address}") from None
    if not 1 <= interface.network.prefixlen <= 32:
        raise InstallError("--address prefix length must be 1-32")
    return interface


def _ipv4(value: str, option: str) -> str:
    try:
        return str(ipaddress.IPv4Address(value))
    except ValueError:
        raise InstallError(f"{option} is not an IPv4 address: {value}") from None


def _nameserver(value: str) -> str:
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        raise InstallError(f"--nameservers has an invalid address: {value}") from None


def netmask(prefix: int) -> str:
    """The dotted netmask for a prefix length, as ``networksetup`` wants it.

    Example:
        >>> netmask(24), netmask(20)
        ('255.255.255.0', '255.255.240.0')
    """
    return str(ipaddress.IPv4Network(f"0.0.0.0/{prefix}").netmask)


def render_netplan(interface: str, address: str, gateway: str, nameservers: Sequence[str]) -> str:
    """The netplan YAML for one interface with a static address, as the Bash installer wrote it.

    Example:
        >>> print(render_netplan("eth0", "10.0.0.5/24", "10.0.0.1", ["1.1.1.1", "8.8.8.8"]), end="")
        network:
          version: 2
          renderer: networkd
          ethernets:
            eth0:
              addresses: [10.0.0.5/24]
              routes:
                - to: default
                  via: 10.0.0.1
              nameservers:
                addresses: [1.1.1.1, 8.8.8.8]
    """
    return (
        "network:\n"
        "  version: 2\n"
        "  renderer: networkd\n"
        "  ethernets:\n"
        f"    {interface}:\n"
        f"      addresses: [{address}]\n"
        "      routes:\n"
        "        - to: default\n"
        f"          via: {gateway}\n"
        "      nameservers:\n"
        f"        addresses: [{', '.join(nameservers)}]\n"
    )


def _ps(value: str) -> str:
    """Quote ``value`` as a PowerShell single-quoted string."""
    return "'" + value.replace("'", "''") + "'"


def windows_static_ip_script(
    interface: str, ip: str, prefix: int, gateway: str, nameservers: Sequence[str]
) -> str:
    """The PowerShell that sets a static address, as the old ``network-utility.ps1`` ran it."""
    alias = _ps(interface)
    lines = [
        "$ErrorActionPreference = 'Stop'",
        f"Set-NetIPInterface -InterfaceAlias {alias} -Dhcp Disabled",
        f"Get-NetIPAddress -InterfaceAlias {alias} -AddressFamily IPv4"
        " -ErrorAction SilentlyContinue | Remove-NetIPAddress -Confirm:$false"
        " -ErrorAction SilentlyContinue",
        f"Remove-NetRoute -InterfaceAlias {alias} -DestinationPrefix '0.0.0.0/0'"
        " -Confirm:$false -ErrorAction SilentlyContinue",
        f"New-NetIPAddress -InterfaceAlias {alias} -IPAddress {_ps(ip)} -PrefixLength {prefix}"
        f" -DefaultGateway {_ps(gateway)} | Out-Null",
    ]
    if nameservers:
        servers = ",".join(_ps(server) for server in nameservers)
        lines.append(
            f"Set-DnsClientServerAddress -InterfaceAlias {alias} -ServerAddresses {servers}"
        )
    return "\n".join(lines)


def windows_dhcp_script(interface: str) -> str:
    """The PowerShell that switches an interface back to DHCP."""
    alias = _ps(interface)
    return "\n".join(
        [
            "$ErrorActionPreference = 'Stop'",
            f"Remove-NetRoute -InterfaceAlias {alias} -DestinationPrefix '0.0.0.0/0'"
            " -Confirm:$false -ErrorAction SilentlyContinue",
            f"Set-NetIPInterface -InterfaceAlias {alias} -Dhcp Enabled",
            f"Set-DnsClientServerAddress -InterfaceAlias {alias} -ResetServerAddresses",
        ]
    )


Confirm = Callable[[str], bool]


def _confirmed(
    options: StaticIpOptions, runner: Runner, question: str, confirm: Confirm | None
) -> None:
    if options.yes or runner.dry_run:
        return
    if confirm is None or not confirm(question):
        raise InstallError("Aborted: not confirmed (pass --yes to skip the question)")


def install_static_ip(
    options: StaticIpOptions,
    *,
    runner: Runner,
    platform: Platform,
    confirm: Confirm | None = None,
    now: Callable[[], float] = time.time,
) -> str:
    """Give an interface a static IPv4 address, or (macOS, Windows) switch it back to DHCP.

    Args:
        options: What to set.
        runner: Runs the commands (or only shows them in a dry run).
        platform: The operating system to configure.
        confirm: Asks a yes/no question. Without it, the change needs ``options.yes``.
        now: The clock, for the netplan backup folder's name.

    Returns:
        A summary for the user.

    Raises:
        InstallError: Bad input, a refused confirmation, or a missing prerequisite.
    """
    if options.dhcp:
        return _dhcp(options, runner=runner, platform=platform)
    if not options.address or not options.gateway:
        raise InstallError("--address (e.g. 192.168.1.50/24) and --gateway are required")
    address = _interface_address(options.address)
    gateway = _ipv4(options.gateway, "--gateway")
    nameservers = tuple(_nameserver(server) for server in options.nameservers)
    match platform:
        case "linux":
            return _linux(options, nameservers, runner=runner, confirm=confirm, now=now)
        case "macos":
            mask = netmask(address.network.prefixlen)
            ip = str(address.ip)
            _confirmed(
                options,
                runner,
                f"Set {options.interface} to {ip} ({mask}) via {gateway}?",
                confirm,
            )
            service = options.interface
            runner.run(["networksetup", "-setmanual", service, ip, mask, gateway], sudo=True)
            if nameservers:
                runner.run(["networksetup", "-setdnsservers", service, *nameservers], sudo=True)
            return f"{service} now uses {ip}/{address.network.prefixlen} via {gateway}."
        case "windows":
            ip = str(address.ip)
            prefix = address.network.prefixlen
            _require_admin(runner)
            _require_adapter(options.interface, runner)
            _confirmed(
                options, runner, f"Set {options.interface} to {ip}/{prefix} via {gateway}?", confirm
            )
            runner.powershell(
                windows_static_ip_script(options.interface, ip, prefix, gateway, nameservers)
            )
            return f"{options.interface} now uses {ip}/{prefix} via {gateway}."


def _linux(
    options: StaticIpOptions,
    nameservers: tuple[str, ...],
    *,
    runner: Runner,
    confirm: Confirm | None,
    now: Callable[[], float],
) -> str:
    if not _LINUX_INTERFACE.match(options.interface):
        raise InstallError(f"--interface is not a valid interface name: {options.interface!r}")
    target = options.netplan_file
    yaml = render_netplan(options.interface, options.address, options.gateway, nameservers)
    runner.say(f"Netplan file target: {target}")
    runner.say(f"Interface: {options.interface}")
    runner.say(f"Address: {options.address}")
    runner.say(f"Gateway: {options.gateway}")
    runner.say(f"Nameservers: {','.join(nameservers)}")
    _confirmed(options, runner, "Write netplan file and (optionally) apply it?", confirm)

    backup = NETPLAN_DIR / f"backup-{int(now())}"
    runner.say(f"Backing up existing netplan files to {backup}")
    runner.mkdir(backup, sudo=True)
    existing = runner.glob(NETPLAN_DIR, "*.yaml")
    if existing:
        try:
            runner.run(["cp", "-a", *existing, backup], sudo=True)
        except CommandError as error:
            runner.say(f"Warning: backup incomplete ({error})")

    runner.say(f"Writing netplan YAML to {target}")
    runner.write(target, yaml, sudo=True)
    if options.apply:
        runner.say("Applying netplan configuration (requires sudo)")
        runner.run(["netplan", "apply"], sudo=True)
        return f"Wrote {target} and ran netplan apply."
    return (
        f"Wrote {target}. Run 'sudo netplan apply' to activate the configuration,"
        " or re-run with --apply."
    )


def _dhcp(options: StaticIpOptions, *, runner: Runner, platform: Platform) -> str:
    match platform:
        case "linux":
            raise InstallError(
                f"--dhcp is not supported on linux: delete {options.netplan_file} and run"
                " 'sudo netplan apply' instead"
            )
        case "macos":
            runner.run(["networksetup", "-setdhcp", options.interface], sudo=True)
            runner.run(["networksetup", "-setdnsservers", options.interface, "empty"], sudo=True)
        case "windows":
            _require_admin(runner)
            runner.powershell(windows_dhcp_script(options.interface))
    return f"{options.interface} now uses DHCP."


def _require_admin(runner: Runner) -> None:
    if not runner.dry_run and not runner.is_admin():
        raise InstallError("This action requires an elevated (Administrator) terminal.")


def _require_adapter(interface: str, runner: Runner) -> None:
    if runner.dry_run:
        return
    code, _ = runner.capture(
        [
            "powershell",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            f"Get-NetAdapter -Name {_ps(interface)} -ErrorAction Stop | Out-Null",
        ]
    )
    if code != 0:
        _, names = runner.capture(
            [
                "powershell",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                "(Get-NetAdapter).Name -join ', '",
            ]
        )
        raise InstallError(f"Interface '{interface}' not found. Available: {names}")
