"""``install ssh``: OpenSSH server, enabled at boot, with a firewall rule. Linux only."""

from __future__ import annotations

import getpass

from ..platforms import Platform, require_platform
from ..runner import Runner

__all__ = ["install_ssh"]


def install_ssh(*, runner: Runner, platform: Platform) -> str:
    """Install ``openssh-server``, enable and start it, and ``ufw allow ssh``.

    Args:
        runner: Runs the commands (or only shows them in a dry run).
        platform: The operating system; only ``linux`` is supported.

    Returns:
        How to connect: ``ssh <user>@<first IP of this machine>``.

    Raises:
        InstallError: Not Linux.
    """
    require_platform("ssh", platform, "linux")
    runner.say("Updating package list...")
    runner.run(["apt", "update"], sudo=True)
    runner.say("Installing OpenSSH Server...")
    runner.run(["apt", "install", "-y", "openssh-server"], sudo=True)
    runner.say("Enabling and starting SSH service...")
    runner.run(["systemctl", "enable", "ssh"], sudo=True)
    runner.run(["systemctl", "start", "ssh"], sudo=True)
    runner.say("Checking SSH service status...")
    runner.run(["systemctl", "status", "ssh", "--no-pager"], sudo=True)
    runner.say("Enabling firewall rule for SSH...")
    runner.run(["ufw", "allow", "ssh"], sudo=True)

    _, addresses = runner.capture(["hostname", "-I"])
    server_ip = addresses.split()[0] if addresses.split() else "<this machine's IP>"
    return (
        "SSH installation and setup complete!\n"
        f"You can now connect to this machine using: ssh {getpass.getuser()}@{server_ip}"
    )
