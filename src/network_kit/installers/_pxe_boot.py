"""The network boot menus of ``install pxe``: what each entry starts, for BIOS and UEFI."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import PurePath

from ..platforms import InstallError

__all__ = [
    "BootEntry",
    "clonezilla_entries",
    "clonezilla_iso_url",
    "render_grub_cfg",
    "render_pxelinux_cfg",
    "ubuntu_entry",
]

#: Folder (under the TFTP and NFS roots) the Clonezilla live system is served from.
CLONEZILLA_NAME = "clonezilla"

# Ask for the image name and the disk, and confirm (-c) before writing anything. No --batch: that
# would answer the confirmations.
_SAVE = "ocs-sr -q2 -c -j2 -z9p -i 0 -sfsck -senc -p choose savedisk ask_user ask_user"
_COPY = "ocs-sr -g auto -e1 auto -e2 -r -j2 -c -k1 -p choose restoredisk ask_user ask_user"


@dataclass(frozen=True, slots=True)
class BootEntry:
    """One line of the network boot menu.

    Attributes:
        name: Short id, unique in the menu.
        label: The text shown.
        kernel: Kernel path below the TFTP root; empty means "start from this computer's disk".
        initrd: Initrd path below the TFTP root.
        params: Kernel parameters, as ``(name, value)``; an empty value gives the bare name.
    """

    name: str
    label: str
    kernel: str = ""
    initrd: str = ""
    params: tuple[tuple[str, str], ...] = ()

    @property
    def command_line(self) -> str:
        """The kernel parameters as one string, with values containing spaces quoted."""
        return " ".join(
            name if not value else f'{name}="{value}"' if " " in value else f"{name}={value}"
            for name, value in self.params
        )


#: Starts the computer from its own disk.
LOCAL_DISK = BootEntry("local", "Start from this computer's disk")


def ubuntu_entry(name: str, static_ip: str, target_dir: PurePath) -> BootEntry:
    """The entry that starts the Ubuntu installer extracted in ``target_dir``, over NFS."""
    return BootEntry(
        "install",
        f"Install {name}",
        f"{name}/vmlinuz",
        f"{name}/initrd",
        (
            ("boot", "casper"),
            ("netboot", "nfs"),
            ("nfsroot", f"{static_ip}:{target_dir.as_posix()}"),
            ("ip", "dhcp"),
        ),
    )


def clonezilla_entries(
    static_ip: str, target_dir: PurePath, images_dir: PurePath
) -> tuple[BootEntry, ...]:
    """The entries that save a computer's disk as an image and copy an image to a disk.

    Args:
        static_ip: The PXE server's IP.
        target_dir: The extracted Clonezilla live ISO, exported over NFS.
        images_dir: The folder images are kept in, exported over NFS.
    """

    def entry(name: str, label: str, command: str) -> BootEntry:
        return BootEntry(
            name,
            label,
            f"{CLONEZILLA_NAME}/vmlinuz",
            f"{CLONEZILLA_NAME}/initrd.img",
            (
                ("boot", "live"),
                ("union", "overlay"),
                ("username", "user"),
                ("config", ""),
                ("components", ""),
                ("noswap", ""),
                ("edd", "on"),
                ("nomodeset", ""),
                ("enforcing", "0"),
                ("noeject", ""),
                ("locales", "en_US.UTF-8"),
                ("keyboard-layouts", "us"),
                ("net.ifnames", "0"),
                ("netboot", "nfs"),
                ("nfsroot", f"{static_ip}:{target_dir.as_posix()}"),
                ("ocs_repository", f"nfs://{static_ip}{images_dir.as_posix()}"),
                ("ocs_live_batch", "no"),
                ("ocs_live_run", command),
            ),
        )

    return (
        entry("save", "Save this computer's disk as an image", _SAVE),
        entry("copy", "Copy a saved image to this computer (ERASES its disk)", _COPY),
        entry("clonezilla", "Clonezilla (all options)", "ocs-live-general"),
    )


def render_pxelinux_cfg(entries: Sequence[BootEntry], *, timeout: int) -> str:
    """The BIOS boot menu (``pxelinux.cfg/default``). The first entry starts after ``timeout`` s.

    Example:
        >>> print(render_pxelinux_cfg([LOCAL_DISK], timeout=20), end="")
        UI menu.c32
        PROMPT 0
        TIMEOUT 200
        MENU TITLE Network boot
        <BLANKLINE>
        LABEL local
          MENU LABEL Start from this computer's disk
          MENU DEFAULT
          LOCALBOOT 0
    """
    lines = ["UI menu.c32", "PROMPT 0", f"TIMEOUT {timeout * 10}", "MENU TITLE Network boot"]
    for index, entry in enumerate(entries):
        lines += ["", f"LABEL {entry.name}", f"  MENU LABEL {entry.label}"]
        if index == 0:
            lines.append("  MENU DEFAULT")
        if entry.kernel:
            lines += [
                f"  KERNEL {entry.kernel}",
                f"  INITRD {entry.initrd}",
                f"  APPEND {entry.command_line}",
            ]
        else:
            lines.append("  LOCALBOOT 0")
    return "\n".join(lines) + "\n"


def render_grub_cfg(entries: Sequence[BootEntry], *, timeout: int) -> str:
    """The UEFI boot menu (``grub/grub.cfg``). The first entry starts after ``timeout`` s.

    Example:
        >>> print(render_grub_cfg([LOCAL_DISK], timeout=20), end="")
        set default=0
        set timeout=20
        <BLANKLINE>
        menuentry "Start from this computer's disk" --id local {
          exit
        }
    """
    lines = ["set default=0", f"set timeout={timeout}"]
    for entry in entries:
        lines += ["", f'menuentry "{entry.label}" --id {entry.name} {{']
        if entry.kernel:
            lines += [
                f"  linux /{entry.kernel} {entry.command_line}",
                f"  initrd /{entry.initrd}",
            ]
        else:
            lines.append("  exit")
        lines.append("}")
    return "\n".join(lines) + "\n"


def clonezilla_iso_url(version: str) -> str:
    """Where to download a Clonezilla live release.

    Args:
        version: An Ubuntu-based release (``20261219-stonking``) or a Debian-based one
            (``3.3.5-12``).

    Raises:
        InstallError: ``version`` looks like neither.

    Example:
        >>> clonezilla_iso_url("3.3.5-12").rsplit("/", 1)[-1]
        'clonezilla-live-3.3.5-12-amd64.iso'
    """
    if re.fullmatch(r"\d{8}-[a-z]+", version):
        branch = "clonezilla_live_alternative"
    elif re.fullmatch(r"\d+\.\d+\.\d+-\d+", version):
        branch = "clonezilla_live_stable"
    else:
        raise InstallError(
            "--clonezilla-version must look like 20261219-stonking or 3.3.5-12:"
            f" {version!r} (see https://clonezilla.org/downloads.php)"
        )
    return (
        f"https://downloads.sourceforge.net/project/clonezilla/{branch}/{version}/"
        f"clonezilla-live-{version}-amd64.iso"
    )
