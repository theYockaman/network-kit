"""``install tailscale``: install Tailscale and optionally run ``tailscale up``."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePath

from ..platforms import Platform
from ..runner import Runner
from ._packages import apt_install, brew_install_cask, winget_install

__all__ = [
    "MACOS_TAILSCALE_CLI",
    "TAILSCALE_INSTALL_SCRIPT",
    "TailscaleOptions",
    "install_tailscale",
    "tailscale_cli",
    "tailscale_up_command",
]

#: Tailscale's official Linux install script, piped to ``sh`` as before.
TAILSCALE_INSTALL_SCRIPT = "https://tailscale.com/install.sh"

#: The CLI inside the macOS app, used when ``tailscale`` isn't on the ``PATH``.
MACOS_TAILSCALE_CLI = "/Applications/Tailscale.app/Contents/MacOS/Tailscale"


@dataclass(frozen=True, slots=True)
class TailscaleOptions:
    """What ``install tailscale`` should do after installing.

    Attributes:
        authkey: Auth key for ``tailscale up`` (``tskey-...``). Never shown or put on a command
            line: ``tailscale up`` reads it from a private temporary file.
        hostname: Device name on the tailnet.
        up: Run ``tailscale up`` after installing.
    """

    authkey: str = ""
    hostname: str = ""
    up: bool = False


def tailscale_cli(platform: Platform, runner: Runner) -> str:
    """The ``tailscale`` command: on macOS, the app's CLI when it isn't on the ``PATH``."""
    if platform == "macos" and runner.which("tailscale") is None:
        return MACOS_TAILSCALE_CLI
    return "tailscale"


def tailscale_up_command(
    hostname: str = "", key_file: PurePath | None = None, cli: str = "tailscale"
) -> list[str]:
    """The ``tailscale up`` command line; the auth key is passed as ``file:<path>``.

    Example:
        >>> tailscale_up_command("nas", PurePath("/tmp/key"))
        ['tailscale', 'up', '--authkey', 'file:/tmp/key', '--hostname', 'nas']
    """
    command = [cli, "up"]
    if key_file is not None:
        command += ["--authkey", f"file:{key_file.as_posix()}"]
    if hostname:
        command += ["--hostname", hostname]
    return command


def _installed(platform: Platform, runner: Runner) -> bool:
    if platform == "linux":
        return runner.which("tailscale") is not None and runner.which("tailscaled") is not None
    if platform == "macos":
        return runner.which("tailscale") is not None or runner.exists(PurePath(MACOS_TAILSCALE_CLI))
    return runner.which("tailscale") is not None


def install_tailscale(options: TailscaleOptions, *, runner: Runner, platform: Platform) -> str:
    """Install Tailscale (official script, Homebrew cask or winget) unless it already is.

    Args:
        options: Whether and how to run ``tailscale up`` afterwards.
        runner: Runs the commands (or only shows them in a dry run).
        platform: The operating system.

    Returns:
        A summary for the user.

    Raises:
        InstallError: A missing package manager (Homebrew, winget).
    """
    runner.say("Starting Tailscale setup")
    if _installed(platform, runner):
        runner.say("Tailscale already installed.")
    else:
        match platform:
            case "linux":
                runner.say("Installing Tailscale (official install script)")
                apt_install(runner, "curl")
                runner.run(["sh", "-c", f"curl -fsSL {TAILSCALE_INSTALL_SCRIPT} | sh"])
            case "macos":
                brew_install_cask(runner, "tailscale")
            case "windows":
                winget_install(runner, "Tailscale.Tailscale")

    if not options.up:
        prefix = "sudo " if platform != "windows" else ""
        message = (
            f"Install complete. Run '{prefix}tailscale up' to authenticate this device to your"
            " Tailnet."
        )
        if options.authkey or options.hostname:
            message += (
                "\nYou can re-run this command with --up to automatically run 'tailscale up' with"
                " the provided flags."
            )
        return message

    cli = tailscale_cli(platform, runner)
    sudo = platform == "linux"
    if options.authkey:
        with runner.secret_file(options.authkey) as key_file:
            runner.run(
                tailscale_up_command(options.hostname, key_file, cli),
                sudo=sudo,
                secrets=[options.authkey],
            )
    else:
        runner.run(tailscale_up_command(options.hostname, cli=cli), sudo=sudo)
    return "tailscale up executed."
