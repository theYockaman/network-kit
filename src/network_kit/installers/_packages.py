"""Package-manager steps shared by the installers: apt, Homebrew and winget."""

from __future__ import annotations

from ..platforms import InstallError
from ..runner import Runner

__all__ = ["apt_install", "brew_install_cask", "winget_install"]


def apt_install(runner: Runner, *packages: str, update: bool = True, tool: str = "apt-get") -> None:
    """``sudo apt-get update`` (unless ``update`` is false), then ``sudo apt-get install -y``."""
    if update:
        runner.run([tool, "update"], sudo=True)
    runner.run([tool, "install", "-y", *packages], sudo=True)


def brew_install_cask(runner: Runner, cask: str) -> None:
    """``brew install --cask <cask>``; Homebrew must be installed (a dry run only warns)."""
    if runner.which("brew") is None:
        if not runner.dry_run:
            raise InstallError("Homebrew is required: https://brew.sh")
        runner.say("Homebrew is required: https://brew.sh")
    runner.run(["brew", "install", "--cask", cask])


def winget_install(runner: Runner, package_id: str) -> None:
    """``winget install --id <id> -e``, accepting the package and source agreements as before."""
    if runner.which("winget") is None:
        if not runner.dry_run:
            raise InstallError(
                'winget is required (install "App Installer" from the Microsoft Store).'
            )
        runner.say("+ (winget not found; it is required)")
        return
    runner.run(
        [
            "winget",
            "install",
            "--id",
            package_id,
            "-e",
            "--accept-package-agreements",
            "--accept-source-agreements",
        ]
    )
