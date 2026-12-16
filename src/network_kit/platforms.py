"""Which operating system we're on, and the errors installers raise."""

from __future__ import annotations

import sys
from typing import Literal, get_args

__all__ = [
    "PLATFORMS",
    "InstallError",
    "Platform",
    "UnsupportedPlatformError",
    "detect_platform",
    "require_platform",
]

#: The operating systems network-kit knows how to configure.
Platform = Literal["linux", "macos", "windows"]

PLATFORMS: tuple[Platform, ...] = get_args(Platform)


class InstallError(Exception):
    """An installer can't go on: a missing prerequisite, bad input, or a refused confirmation."""


class UnsupportedPlatformError(InstallError):
    """The installer doesn't support this operating system."""

    def __init__(self, installer: str, platform: str) -> None:
        super().__init__(f"{installer} is not supported on {platform}")
        self.installer = installer
        self.platform = platform


def detect_platform(system: str | None = None) -> Platform | None:
    """The :data:`Platform` for ``sys.platform`` (or ``system``), or ``None`` for any other OS.

    Example:
        >>> detect_platform("darwin"), detect_platform("win32"), detect_platform("freebsd14")
        ('macos', 'windows', None)
    """
    system = sys.platform if system is None else system
    if system.startswith("linux"):
        return "linux"
    if system == "darwin":
        return "macos"
    if system == "win32":
        return "windows"
    return None


def require_platform(installer: str, platform: Platform, *supported: Platform) -> None:
    """Raise :class:`UnsupportedPlatformError` unless ``platform`` is one of ``supported``."""
    if platform not in supported:
        raise UnsupportedPlatformError(installer, platform)
