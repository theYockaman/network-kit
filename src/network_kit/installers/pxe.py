"""``install pxe``: a PXE boot server (dnsmasq DHCP/TFTP, NFS) serving one image. Linux only."""

from __future__ import annotations

import ipaddress
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import PurePath, PurePosixPath
from typing import Literal

from ..platforms import InstallError, Platform, require_platform
from ..runner import Runner

__all__ = [
    "PXE_PACKAGES",
    "PxeOptions",
    "install_pxe",
    "iso_name_on_page",
    "render_dnsmasq_conf",
    "render_exports",
    "render_pxelinux_menu",
    "served_name",
    "wait_for_ip",
]

#: Installed with ``apt-get install -y`` before anything else.
PXE_PACKAGES = ("dnsmasq", "tftpd-hpa", "nfs-kernel-server", "syslinux-common", "rsync", "curl")

PXELINUX_SRC = PurePosixPath("/usr/lib/PXELINUX/pxelinux.0")
DNSMASQ_DROP_IN = PurePosixPath("/etc/dnsmasq.d/pxe.conf")
DOWNLOAD_DIR = PurePosixPath("/var/tmp")

_TFTP_ROOT = PurePosixPath("/srv/tftp")
_NFS_ROOT = PurePosixPath("/srv/nfs/pxe")
_ISO_MOUNT = PurePosixPath("/mnt/iso")
_EXPORTS_FILE = PurePosixPath("/etc/exports.d/pxe.exports")
_DNSMASQ_CONF = PurePosixPath("/etc/dnsmasq.conf")

Image = Literal["ubuntu-lts-headless", "custom"]


@dataclass(frozen=True, slots=True)
class PxeOptions:
    """What ``install pxe`` sets up. The defaults are the old Bash installer's.

    Attributes:
        interface: Interface dnsmasq serves DHCP and TFTP on.
        static_ip: This server's IP, used in the boot menu's NFS root.
        image: ``ubuntu-lts-headless`` (downloads Ubuntu Server unless ``base_iso`` or
            ``image_url``) or ``custom`` (needs ``custom_iso`` or ``image_url``).
        base_iso: A local Ubuntu ISO for the default image.
        custom_iso: A local ISO for the custom image.
        image_url: Download the ISO from here instead.
        force: Replace an image that is already served.
        dhcp_range_start: First DHCP address handed out.
        dhcp_range_end: Last DHCP address handed out.
        gateway_ip: Router given to DHCP clients (option 3).
        dns_server: DNS server given to DHCP clients (option 6).
        tftp_root: TFTP root folder.
        nfs_root: Folder the images are extracted into and exported over NFS.
        iso_mount: Where the ISO is loop-mounted while it is copied.
        exports_file: The NFS exports file to write.
        dnsmasq_conf: The main dnsmasq config, backed up before the drop-in is written.
        ubuntu_version: Ubuntu LTS release to download for the default image.
    """

    interface: str = "eth0"
    static_ip: str = "192.168.4.139"
    image: Image = "ubuntu-lts-headless"
    base_iso: PurePath | None = None
    custom_iso: PurePath | None = None
    image_url: str | None = None
    force: bool = False
    dhcp_range_start: str = "192.168.4.50"
    dhcp_range_end: str = "192.168.4.150"
    gateway_ip: str = "192.168.4.139"
    dns_server: str = "8.8.8.8"
    tftp_root: PurePath = _TFTP_ROOT
    nfs_root: PurePath = _NFS_ROOT
    iso_mount: PurePath = _ISO_MOUNT
    exports_file: PurePath = _EXPORTS_FILE
    dnsmasq_conf: PurePath = _DNSMASQ_CONF
    ubuntu_version: str = "24.04"


def served_name(image: Image) -> str:
    """The folder name the image is served under: ``ubuntu-lts`` or ``custom``."""
    return "ubuntu-lts" if image == "ubuntu-lts-headless" else "custom"


def render_dnsmasq_conf(
    *,
    interface: str,
    dhcp_range_start: str,
    dhcp_range_end: str,
    tftp_root: PurePath,
    gateway_ip: str,
    dns_server: str,
    dns_disabled: bool,
) -> str:
    """The dnsmasq drop-in for PXE, as the Bash installer wrote it.

    Args:
        interface: Interface to serve on.
        dhcp_range_start: First DHCP address.
        dhcp_range_end: Last DHCP address.
        tftp_root: TFTP root folder.
        gateway_ip: DHCP option 3 (router).
        dns_server: DHCP option 6 (DNS server).
        dns_disabled: ``port=0`` (DHCP and TFTP only), for when systemd-resolved holds port 53.
    """
    if dns_disabled:
        head = [
            "# PXE-specific configuration - scoped to interface to avoid conflicts with"
            " systemd-resolved",
            "# Using port=0 to disable DNS service (DHCP/TFTP-only mode) because"
            " systemd-resolved is active",
            f"interface={interface}",
            "bind-dynamic",
            "port=0",
        ]
    else:
        head = [
            "# PXE-specific configuration - scoped to interface",
            f"interface={interface}",
            "bind-dynamic",
        ]
    body = [
        f"dhcp-range={dhcp_range_start},{dhcp_range_end},12h",
        "dhcp-boot=pxelinux.0",
        "enable-tftp",
        f"tftp-root={_posix(tftp_root)}",
        f"dhcp-option=3,{gateway_ip}",
        f"dhcp-option=6,{dns_server}",
    ]
    return "\n".join([*head, *body]) + "\n"


def render_pxelinux_menu(name: str, static_ip: str, target_dir: PurePath) -> str:
    """The ``pxelinux.cfg/default`` boot menu for one image served over NFS.

    Example:
        >>> menu = render_pxelinux_menu("custom", "10.0.0.2", PurePosixPath("/srv/nfs/pxe/custom"))
        >>> print(menu, end="")
        DEFAULT ubuntu
        PROMPT 0
        TIMEOUT 50
        <BLANKLINE>
        LABEL ubuntu
          MENU LABEL Install custom
          KERNEL custom/vmlinuz
          INITRD custom/initrd
          APPEND root=/dev/nfs nfsroot=10.0.0.2:/srv/nfs/pxe/custom ip=dhcp rw
    """
    return (
        "DEFAULT ubuntu\n"
        "PROMPT 0\n"
        "TIMEOUT 50\n"
        "\n"
        "LABEL ubuntu\n"
        f"  MENU LABEL Install {name}\n"
        f"  KERNEL {name}/vmlinuz\n"
        f"  INITRD {name}/initrd\n"
        f"  APPEND root=/dev/nfs nfsroot={static_ip}:{_posix(target_dir)} ip=dhcp rw\n"
    )


def render_exports(target_dir: PurePath) -> str:
    r"""The NFS exports line that shares the image read-only with everyone.

    Example:
        >>> render_exports(PurePosixPath("/srv/nfs/pxe/ubuntu-lts"))
        '/srv/nfs/pxe/ubuntu-lts *(ro,sync,no_subtree_check)\n'
    """
    return f"{_posix(target_dir)} *(ro,sync,no_subtree_check)\n"


def iso_name_on_page(html: str) -> str | None:
    """The first ``*live-server-amd64.iso`` link on a release page, or ``None``.

    Example:
        >>> iso_name_on_page('<a href="ubuntu-24.04.3-live-server-amd64.iso">x</a>')
        'ubuntu-24.04.3-live-server-amd64.iso'
    """
    match = re.search(r'href="([^"]*live-server-amd64\.iso)"', html)
    return match.group(1) if match else None


def _posix(path: PurePath) -> str:
    """``path`` with forward slashes, so configs render the same when planned on Windows."""
    return path.as_posix()


def _check_options(options: PxeOptions) -> None:
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9_.@-]*$", options.interface):
        raise InstallError(f"--interface is not a valid interface name: {options.interface!r}")
    for value, option in [
        (options.static_ip, "--static-ip"),
        (options.dhcp_range_start, "--dhcp-start"),
        (options.dhcp_range_end, "--dhcp-end"),
        (options.gateway_ip, "--gateway"),
        (options.dns_server, "--dns"),
    ]:
        try:
            ipaddress.IPv4Address(value)
        except ValueError:
            raise InstallError(f"{option} is not an IPv4 address: {value}") from None
    if options.image == "custom" and not (options.custom_iso or options.image_url):
        raise InstallError("When using --image custom you must provide --custom-iso or --image-url")


def wait_for_ip(
    ip: str,
    interface: str,
    *,
    runner: Runner,
    max_wait: int = 30,
    sleep: Callable[[float], None] = time.sleep,
) -> bool:
    """Wait up to ``max_wait`` seconds for ``ip`` to show up on ``interface``.

    Returns whether it did; a dry run only says it would wait.
    """
    if runner.dry_run:
        runner.say(f"Would wait for IP {ip} to be configured on {interface} (up to {max_wait}s)")
        return True
    runner.say(f"Waiting for IP {ip} to be configured on {interface}...")
    pattern = re.compile(rf"inet {re.escape(ip)}(/[0-9]+| |$)", re.MULTILINE)
    for _ in range(max_wait):
        _, out = runner.capture(["ip", "addr", "show", interface])
        if pattern.search(out):
            runner.say(f"IP {ip} is now active on {interface}")
            return True
        sleep(1)
    runner.say(
        f"Warning: IP {ip} not detected on {interface} after {max_wait}s. Continuing anyway..."
    )
    return False


def _download(url: str, runner: Runner) -> PurePath:
    iso = DOWNLOAD_DIR / url.rstrip("/").rsplit("/", 1)[-1]
    runner.mkdir(DOWNLOAD_DIR, sudo=True)
    runner.run(
        ["curl", "-L", "--fail", "--connect-timeout", "30", "--max-time", "3600", "-o", iso, url],
        sudo=True,
    )
    return iso


def _ubuntu_iso_url(version: str, runner: Runner) -> str:
    name = f"ubuntu-{version}-live-server-amd64.iso"
    url = f"https://releases.ubuntu.com/{version}/{name}"
    runner.say("No base ISO provided - attempting to download Ubuntu LTS")
    runner.say(f"Checking ISO URL: {url}")
    if runner.url_exists(url):
        runner.say(f"Found ISO at {url}")
        return url
    pages = [
        f"https://releases.ubuntu.com/{version}/",
        f"https://cdimage.ubuntu.com/releases/{version}/release/",
    ]
    for page in pages:
        runner.say(f"Searching for ISO on: {page}")
        found = iso_name_on_page(runner.fetch_text(page) or "")
        if found:
            runner.say(f"Found ISO: {page}{found}")
            return page + found
    raise InstallError(
        f"Could not find Ubuntu {version} live-server ISO. Check these pages for the ISO name:\n"
        + "\n".join(f"  - {page}" for page in pages)
        + "\nThen run: network-kit install pxe --image-url <ISO_URL>"
    )


def _iso(options: PxeOptions, runner: Runner) -> PurePath:
    local = options.base_iso if options.image == "ubuntu-lts-headless" else options.custom_iso
    if local is not None:
        if not runner.exists(local):
            raise InstallError(f"ISO not found: {local}")
        return local
    if options.image_url:
        return _download(options.image_url, runner)
    return _download(_ubuntu_iso_url(options.ubuntu_version, runner), runner)


def install_pxe(options: PxeOptions, *, runner: Runner, platform: Platform) -> str:
    """Set up dnsmasq (DHCP + TFTP), NFS and a pxelinux menu that boots one image.

    Safe to re-run: an image that is already served is kept unless ``options.force``.

    Args:
        options: What to set up.
        runner: Runs the commands (or only shows them in a dry run).
        platform: The operating system; only ``linux`` is supported.

    Returns:
        A summary for the user.

    Raises:
        InstallError: Bad options, a missing ISO, or not Linux.
    """
    require_platform("pxe", platform, "linux")
    _check_options(options)
    runner.say(f"Setting up PXE (image={options.image})")

    runner.say(f"Installing packages: {' '.join(PXE_PACKAGES)}")
    runner.run(["apt-get", "update"], sudo=True)
    runner.run(["apt-get", "install", "-y", *PXE_PACKAGES], sudo=True)

    runner.say("Configure dnsmasq (backup existing if present)")
    if runner.exists(options.dnsmasq_conf):
        runner.run(
            ["cp", "-f", options.dnsmasq_conf, f"{_posix(options.dnsmasq_conf)}.backup"], sudo=True
        )
    runner.mkdir(DNSMASQ_DROP_IN.parent, sudo=True)
    code, _ = runner.capture(["systemctl", "is-active", "--quiet", "systemd-resolved"])
    resolved = code == 0
    if resolved:
        runner.say(
            "systemd-resolved is active - configuring dnsmasq for DHCP/TFTP-only mode (port=0)"
        )
    runner.write(
        DNSMASQ_DROP_IN,
        render_dnsmasq_conf(
            interface=options.interface,
            dhcp_range_start=options.dhcp_range_start,
            dhcp_range_end=options.dhcp_range_end,
            tftp_root=options.tftp_root,
            gateway_ip=options.gateway_ip,
            dns_server=options.dns_server,
            dns_disabled=resolved,
        ),
        sudo=True,
    )

    runner.say("Prepare TFTP and NFS directories")
    runner.mkdir(options.tftp_root / "pxelinux.cfg", sudo=True)
    runner.mkdir(options.nfs_root, sudo=True)
    runner.mkdir(options.iso_mount, sudo=True)
    if runner.exists(PXELINUX_SRC):
        runner.run(["cp", "-f", PXELINUX_SRC, f"{_posix(options.tftp_root)}/"], sudo=True)

    name = served_name(options.image)
    target = options.nfs_root / name
    if runner.exists(target) and not options.force:
        runner.say(
            f"Target image '{name}' already exists at {target}. Re-run with --force to overwrite"
            " or choose another image name."
        )
    else:
        runner.say(f"Preparing {target}")
        iso = _iso(options, runner)
        runner.run(["rm", "-rf", target], sudo=True)
        runner.mkdir(target, sudo=True)
        runner.say(f"Extracting ISO '{iso}' to {target}")
        runner.run(["mount", "-o", "loop", iso, options.iso_mount], sudo=True)
        runner.run(
            ["rsync", "-a", f"{_posix(options.iso_mount)}/", f"{_posix(target)}/"], sudo=True
        )
        runner.run(["umount", options.iso_mount], sudo=True)

    runner.say("Write pxelinux menu for single image (can be re-run to change served image)")
    runner.write(
        options.tftp_root / "pxelinux.cfg" / "default",
        render_pxelinux_menu(name, options.static_ip, target),
        sudo=True,
    )

    runner.say("Exporting NFS")
    runner.mkdir(options.exports_file.parent, sudo=True)
    runner.write(options.exports_file, render_exports(target), sudo=True)
    runner.run(["exportfs", "-ra"], sudo=True)

    runner.say("Enable and start services")
    wait_for_ip(options.static_ip, options.interface, runner=runner)
    for service in ("dnsmasq", "tftpd-hpa", "nfs-kernel-server"):
        runner.run(["systemctl", "enable", "--now", service], sudo=True)

    return (
        f"PXE setup complete. Serving: {_posix(target)}\n"
        f"TFTP root: {_posix(options.tftp_root)}\n"
        f"PXE server IP: {options.static_ip}"
    )
