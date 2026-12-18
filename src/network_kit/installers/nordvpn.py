"""``install nordvpn``: install NordVPN; on Linux, log in and turn on autoconnect and meshnet."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath

from ..platforms import InstallError, Platform
from ..runner import Runner
from ._packages import brew_install_cask, winget_install

__all__ = ["NORDVPN_KEY_URL", "NORDVPN_REPO", "NordVpnOptions", "install_nordvpn"]

NORDVPN_KEY_URL = "https://repo.nordvpn.com/gpg/nordvpn_public.asc"
#: The apt source line for NordVPN's repository.
NORDVPN_REPO = "deb https://repo.nordvpn.com/deb/nordvpn/debian stable main"

KEY_FILE = PurePosixPath("/etc/apt/trusted.gpg.d/nordvpn.asc")
SOURCES_FILE = PurePosixPath("/etc/apt/sources.list.d/nordvpn.list")

#: Stands in for the token in a dry run started without one.
DRY_RUN_TOKEN = "<token>"


@dataclass(frozen=True, slots=True)
class NordVpnOptions:
    """What ``install nordvpn`` needs.

    Attributes:
        token: NordVPN access token (Linux). Masked in all output. macOS and Windows log in in
            the app instead.
    """

    token: str = ""


def install_nordvpn(options: NordVpnOptions, *, runner: Runner, platform: Platform) -> str:
    """Install NordVPN: apt on Linux (then log in with the token), Homebrew or winget elsewhere.

    Args:
        options: The token (Linux).
        runner: Runs the commands (or only shows them in a dry run).
        platform: The operating system.

    Returns:
        A summary for the user.

    Raises:
        InstallError: No token on Linux, or a missing package manager.
    """
    match platform:
        case "macos":
            brew_install_cask(runner, "nordvpn")
            return "Open the NordVPN app to log in."
        case "windows":
            winget_install(runner, "NordSecurity.NordVPN")
            return "Open the NordVPN app to log in."
        case "linux":
            return _linux(options, runner)


def _linux(options: NordVpnOptions, runner: Runner) -> str:
    token = options.token or (DRY_RUN_TOKEN if runner.dry_run else "")
    if not token:
        raise InstallError("No NordVPN token provided.")

    runner.run(["apt", "update"], sudo=True)
    runner.run(["apt", "upgrade", "-y"], sudo=True)
    runner.run(["apt", "install", "-y", "wget", "curl", "gnupg", "lsb-release"], sudo=True)
    if not runner.exists(KEY_FILE):
        runner.run(["wget", "-qO", KEY_FILE, NORDVPN_KEY_URL], sudo=True)
    if not runner.exists(SOURCES_FILE):
        runner.write(SOURCES_FILE, NORDVPN_REPO + "\n", sudo=True)
    runner.run(["apt", "update"], sudo=True)
    runner.run(["apt", "install", "-y", "nordvpn"], sudo=True)

    _, account = runner.capture(["nordvpn", "account"], sudo=True)
    if "Logged in" not in account:
        runner.say("Logging in to NordVPN...")
        # The nordvpn CLI only takes the token as an argument; it is masked in the output.
        runner.run(["nordvpn", "login", "--token", token], sudo=True, secrets=[options.token])
    runner.run(["nordvpn", "set", "autoconnect", "on"], sudo=True)
    runner.run(["nordvpn", "set", "meshnet", "on"], sudo=True)
    runner.run(["nordvpn", "status"], sudo=True)
    return "NordVPN installation and setup complete."
