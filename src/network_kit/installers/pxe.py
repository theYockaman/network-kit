"""``install pxe``: a PXE boot server (dnsmasq DHCP/TFTP, NFS). Linux only.

It serves one installer image to BIOS and UEFI computers and, with ``clone``, Clonezilla: save a
computer's disk as an image on the server, and copy an image to other computers.
"""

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
from ._pxe_boot import (
    CLONEZILLA_NAME,
    LOCAL_DISK,
    BootEntry,
    clonezilla_entries,
    clonezilla_iso_url,
    render_grub_cfg,
    render_pxelinux_cfg,
    ubuntu_entry,
)

__all__ = [
    "PXE_PACKAGES",
    "PxeOptions",
    "boot_entries",
    "install_pxe",
    "iso_name_on_page",
    "render_dnsmasq_conf",
    "render_exports",
    "render_images_export",
    "render_pxelinux_menu",
    "served_name",
    "wait_for_ip",
]

#: Installed with ``apt-get install -y`` before anything else.
PXE_PACKAGES = ("dnsmasq", "nfs-kernel-server", "pxelinux", "syslinux-common", "rsync", "curl")

PXELINUX_SRC = PurePosixPath("/usr/lib/PXELINUX/pxelinux.0")
SYSLINUX_MODULES = PurePosixPath("/usr/lib/syslinux/modules/bios")
#: Holds the signed UEFI boot loaders, which are unpacked but never installed on the server.
EFI_PACKAGES = ("shim-signed", "grub-efi-amd64-signed")
EFI_DIR = PurePosixPath("/var/tmp/network-kit-pxe-efi")
TFTPD_HPA_CONFIG = PurePosixPath("/etc/default/tftpd-hpa")
DNSMASQ_DROP_IN = PurePosixPath("/etc/dnsmasq.d/pxe.conf")
DOWNLOAD_DIR = PurePosixPath("/var/tmp")

_TFTP_ROOT = PurePosixPath("/srv/tftp")
_NFS_ROOT = PurePosixPath("/srv/nfs/pxe")
_ISO_MOUNT = PurePosixPath("/mnt/iso")
_EXPORTS_FILE = PurePosixPath("/etc/exports.d/pxe.exports")
_DNSMASQ_CONF = PurePosixPath("/etc/dnsmasq.conf")
_IMAGES_DIR = PurePosixPath("/srv/pxe-images")

_UBUNTU_BOOT = ("casper/vmlinuz", "casper/initrd")
_CLONEZILLA_BOOT = ("live/vmlinuz", "live/initrd.img")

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
        proxy_dhcp: Leave addresses to the network's own DHCP server (the router) and only add the
            boot information. The DHCP range, gateway and DNS server are then unused.
        clone: Also serve Clonezilla, to save disks as images and copy them to other computers.
        clonezilla_iso: A local Clonezilla live ISO (amd64) instead of downloading one.
        clonezilla_version: The Clonezilla live release to download. The default is Ubuntu-based,
            so its kernel is signed for the same Secure Boot chain as the boot loader.
        images_dir: Folder the saved images are kept in, exported read-write over NFS.
        image_clients: Network (CIDR) that may read and write the images. Empty means the /24
            around ``static_ip``.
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
    proxy_dhcp: bool = False
    clone: bool = False
    clonezilla_iso: PurePath | None = None
    clonezilla_version: str = "20261219-stonking"
    images_dir: PurePath = _IMAGES_DIR
    image_clients: str = ""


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
    proxy_ip: str = "",
) -> str:
    """The dnsmasq drop-in for PXE.

    BIOS computers get ``pxelinux.0`` and 64-bit UEFI ones ``bootx64.efi``.

    Args:
        interface: Interface to serve on.
        dhcp_range_start: First DHCP address.
        dhcp_range_end: Last DHCP address.
        tftp_root: TFTP root folder.
        gateway_ip: DHCP option 3 (router).
        dns_server: DHCP option 6 (DNS server).
        dns_disabled: ``port=0`` (DHCP and TFTP only), for when systemd-resolved holds port 53.
        proxy_ip: This server's IP, to run as a DHCP proxy: another DHCP server on the network
            hands out the addresses. The range, gateway and DNS server are then left out.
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
    if proxy_ip:
        body = [
            "# The network's own DHCP server hands out the addresses",
            f"dhcp-range={proxy_ip},proxy",
            'pxe-service=x86PC,"Network boot",pxelinux.0',
            'pxe-service=BC_EFI,"Network boot",bootx64.efi',
            'pxe-service=x86-64_EFI,"Network boot",bootx64.efi',
            "enable-tftp",
            f"tftp-root={_posix(tftp_root)}",
        ]
    else:
        body = [
            f"dhcp-range={dhcp_range_start},{dhcp_range_end},12h",
            "dhcp-boot=pxelinux.0",
            "dhcp-match=set:efi64,option:client-arch,7",
            "dhcp-match=set:efi64,option:client-arch,9",
            "dhcp-boot=tag:efi64,bootx64.efi",
            "enable-tftp",
            f"tftp-root={_posix(tftp_root)}",
            f"dhcp-option=3,{gateway_ip}",
            f"dhcp-option=6,{dns_server}",
        ]
    return "\n".join([*head, *body]) + "\n"


def boot_entries(options: PxeOptions) -> tuple[BootEntry, ...]:
    """The boot menu, in order; the first entry starts by itself.

    With ``options.clone`` that is the computer's own disk, so a computer left to boot from the
    network never starts an installer or a copy by accident.
    """
    name = served_name(options.image)
    install = ubuntu_entry(name, options.static_ip, options.nfs_root / name)
    if not options.clone:
        return (install,)
    clone = clonezilla_entries(
        options.static_ip, options.nfs_root / CLONEZILLA_NAME, options.images_dir
    )
    return (LOCAL_DISK, *clone[:2], install, *clone[2:])


def render_pxelinux_menu(name: str, static_ip: str, target_dir: PurePath) -> str:
    """The ``pxelinux.cfg/default`` boot menu for one image served over NFS.

    Example:
        >>> menu = render_pxelinux_menu("custom", "10.0.0.2", PurePosixPath("/srv/nfs/pxe/custom"))
        >>> print(menu, end="")
        UI menu.c32
        PROMPT 0
        TIMEOUT 50
        MENU TITLE Network boot
        <BLANKLINE>
        LABEL install
          MENU LABEL Install custom
          MENU DEFAULT
          KERNEL custom/vmlinuz
          INITRD custom/initrd
          APPEND boot=casper netboot=nfs nfsroot=10.0.0.2:/srv/nfs/pxe/custom ip=dhcp
    """
    return render_pxelinux_cfg([ubuntu_entry(name, static_ip, target_dir)], timeout=5)


def render_exports(target_dir: PurePath) -> str:
    r"""The NFS exports line that shares the image read-only with everyone.

    Example:
        >>> render_exports(PurePosixPath("/srv/nfs/pxe/ubuntu-lts"))
        '/srv/nfs/pxe/ubuntu-lts *(ro,sync,no_subtree_check)\n'
    """
    return f"{_posix(target_dir)} *(ro,sync,no_subtree_check)\n"


def render_images_export(images_dir: PurePath, clients: str) -> str:
    r"""The NFS exports line that lets ``clients`` read and write the saved images.

    Every client is mapped to ``nobody`` (the folder's owner), so none can leave root-owned files
    on the server.

    Example:
        >>> render_images_export(PurePosixPath("/srv/pxe-images"), "10.0.0.0/24")
        '/srv/pxe-images 10.0.0.0/24(rw,sync,no_subtree_check,all_squash)\n'
    """
    return f"{_posix(images_dir)} {clients}(rw,sync,no_subtree_check,all_squash)\n"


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
    if options.clone:
        _check_clone_options(options)


def _check_clone_options(options: PxeOptions) -> None:
    clonezilla_iso_url(options.clonezilla_version)
    _image_clients(options)
    images = options.images_dir
    # The path goes into the NFS exports and the kernel command line, unquoted.
    if not re.fullmatch(r"/[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)*", _posix(images)):
        raise InstallError(
            f"--images-dir must be an absolute path without spaces or symbols: {images}"
        )
    for served in (options.nfs_root, options.tftp_root):
        if images.is_relative_to(served) or served.is_relative_to(images):
            raise InstallError(f"--images-dir must be outside {served}: {images}")


def _image_clients(options: PxeOptions) -> str:
    clients = options.image_clients or f"{options.static_ip}/24"
    try:
        return str(ipaddress.IPv4Network(clients, strict=False))
    except ValueError:
        raise InstallError(
            f"--image-clients is not an IPv4 network (e.g. 192.168.4.0/24): {clients}"
        ) from None


def _check_iso(iso: PurePath | None, runner: Runner) -> None:
    if iso is not None and not runner.exists(iso):
        raise InstallError(f"ISO not found: {iso}")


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


def _extract(
    iso: PurePath, target: PurePath, boot: tuple[str, str], options: PxeOptions, runner: Runner
) -> None:
    """Copy the ISO's content to ``target``, once it is known to hold the ``boot`` files."""
    runner.say(f"Extracting ISO '{iso}' to {target}")
    runner.run(["mount", "-o", "loop", iso, options.iso_mount], sudo=True)
    if not runner.dry_run:
        missing = [file for file in boot if not runner.exists(options.iso_mount / file)]
        if missing:
            runner.run(["umount", options.iso_mount], sudo=True)
            raise InstallError(f"{iso} can't be network booted: it has no {' or '.join(missing)}")
    runner.run(["rm", "-rf", target], sudo=True)
    runner.mkdir(target, sudo=True)
    runner.run(["rsync", "-a", f"{_posix(options.iso_mount)}/", f"{_posix(target)}/"], sudo=True)
    runner.run(["umount", options.iso_mount], sudo=True)


def _install_file(src: PurePath, dest: PurePath, runner: Runner) -> None:
    # World-readable: dnsmasq serves TFTP as its own user.
    runner.run(["install", "-D", "-m", "644", src, dest], sudo=True)


def _install_boot_loaders(tftp_root: PurePath, runner: Runner) -> None:
    runner.say("Copy the BIOS boot loader")
    _install_file(PXELINUX_SRC, tftp_root / "pxelinux.0", runner)
    for module in ("ldlinux.c32", "libutil.c32", "menu.c32"):
        _install_file(SYSLINUX_MODULES / module, tftp_root / module, runner)

    # Unpacked, not installed: installing them could change how this server itself boots.
    runner.say("Copy the signed UEFI boot loaders")
    runner.run(["rm", "-rf", EFI_DIR], sudo=True)
    runner.mkdir(EFI_DIR, sudo=True)
    runner.run(["apt-get", "download", *EFI_PACKAGES], sudo=True, cwd=EFI_DIR)
    unpack = 'for deb in *.deb; do dpkg-deb -x "$deb" . || exit 1; done'
    runner.run(["sh", "-c", unpack], sudo=True, cwd=EFI_DIR)
    shim = EFI_DIR / "usr/lib/shim/shimx64.efi.signed.latest"  # Ubuntu
    if not runner.dry_run and not runner.exists(shim):
        shim = EFI_DIR / "usr/lib/shim/shimx64.efi.signed"  # Debian
    _install_file(shim, tftp_root / "bootx64.efi", runner)
    grub = EFI_DIR / "usr/lib/grub/x86_64-efi-signed/grubnetx64.efi.signed"
    _install_file(grub, tftp_root / "grubx64.efi", runner)  # the name shim looks for
    runner.run(["rm", "-rf", EFI_DIR], sudo=True)


def _serve(
    name: str,
    boot: tuple[str, str],
    find_iso: Callable[[], PurePath],
    options: PxeOptions,
    runner: Runner,
) -> PurePath:
    """Put an ISO's content under the NFS root and its kernel and initrd under the TFTP root."""
    target = options.nfs_root / name
    if runner.exists(target) and not options.force:
        runner.say(
            f"Target image '{name}' already exists at {target}. Re-run with --force to overwrite"
            " or choose another image name."
        )
    else:
        runner.say(f"Preparing {target}")
        _extract(find_iso(), target, boot, options, runner)
    for file in boot:
        _install_file(target / file, options.tftp_root / name / PurePosixPath(file).name, runner)
    return target


def install_pxe(options: PxeOptions, *, runner: Runner, platform: Platform) -> str:
    """Set up dnsmasq (DHCP + TFTP), NFS and a boot menu for BIOS and UEFI computers.

    The menu installs one image and, with ``options.clone``, saves disks as images and copies them
    to other computers. Safe to re-run: an image that is already served is kept unless
    ``options.force``, and saved disk images are never touched.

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
    name = served_name(options.image)
    for served, boot in [(name, _UBUNTU_BOOT), (CLONEZILLA_NAME, _CLONEZILLA_BOOT)]:
        folder = options.nfs_root / served
        if served == CLONEZILLA_NAME and not options.clone:
            continue
        if options.force or not runner.exists(folder):
            continue
        if not all(runner.exists(folder / file) for file in boot):
            raise InstallError(
                f"{folder} can't be network booted: it has no {' or '.join(boot)}."
                " Re-run with --force to replace it"
            )
    if options.clone:
        _check_iso(options.clonezilla_iso, runner)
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
            proxy_ip=options.static_ip if options.proxy_dhcp else "",
        ),
        sudo=True,
    )

    runner.say("Prepare TFTP and NFS directories")
    runner.mkdir(options.tftp_root / "pxelinux.cfg", sudo=True)
    runner.mkdir(options.nfs_root, sudo=True)
    runner.mkdir(options.iso_mount, sudo=True)
    _install_boot_loaders(options.tftp_root, runner)

    target = _serve(name, _UBUNTU_BOOT, lambda: _iso(options, runner), options, runner)
    exports = render_exports(target)
    if options.clone:
        clonezilla = _serve(
            CLONEZILLA_NAME,
            _CLONEZILLA_BOOT,
            lambda: (
                options.clonezilla_iso
                or _download(clonezilla_iso_url(options.clonezilla_version), runner)
            ),
            options,
            runner,
        )
        runner.say("Prepare the folder for saved images (images already in it are kept)")
        runner.mkdir(options.images_dir, sudo=True)
        runner.run(["chown", "nobody:nogroup", options.images_dir], sudo=True)
        # Images hold everything on a disk, password hashes and keys included.
        runner.chmod(options.images_dir, 0o700, sudo=True)
        exports += render_exports(clonezilla)
        exports += render_images_export(options.images_dir, _image_clients(options))

    runner.say("Write the boot menus (can be re-run to change served image)")
    entries = boot_entries(options)
    timeout = 20 if options.clone else 5
    runner.write(
        options.tftp_root / "pxelinux.cfg" / "default",
        render_pxelinux_cfg(entries, timeout=timeout),
        sudo=True,
    )
    runner.mkdir(options.tftp_root / "grub", sudo=True)
    runner.write(
        options.tftp_root / "grub" / "grub.cfg",
        render_grub_cfg(entries, timeout=timeout),
        sudo=True,
    )

    runner.say("Exporting NFS")
    runner.mkdir(options.exports_file.parent, sudo=True)
    runner.write(options.exports_file, exports, sudo=True)
    runner.run(["exportfs", "-ra"], sudo=True)

    runner.say("Enable and start services")
    wait_for_ip(options.static_ip, options.interface, runner=runner)
    if runner.exists(TFTPD_HPA_CONFIG):
        runner.say("Turning off tftpd-hpa: dnsmasq serves TFTP, and only one can hold the port")
        runner.run(["systemctl", "disable", "--now", "tftpd-hpa"], sudo=True)
    runner.run(["systemctl", "enable", "dnsmasq", "nfs-kernel-server"], sudo=True)
    # apt already started dnsmasq, so only a restart makes it read the new config.
    runner.run(["systemctl", "restart", "dnsmasq"], sudo=True)
    runner.run(["systemctl", "start", "nfs-kernel-server"], sudo=True)

    return (
        f"PXE setup complete. Serving: {_posix(target)}\n"
        f"TFTP root: {_posix(options.tftp_root)}\n"
        f"PXE server IP: {options.static_ip}"
        + (f"\nSaved images: {_posix(options.images_dir)}" if options.clone else "")
    )
