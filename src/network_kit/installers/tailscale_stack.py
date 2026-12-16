"""``install tailscale-stack``: deploy the Pi-hole + Caddy Docker stack for a tailnet.

The stack's files (``docker-compose.yml``, ``Caddyfile``, ``.env.example`` and its docs) ship
inside this package, under ``network_kit/stacks/tailscale-stack``.
"""

from __future__ import annotations

import re
import secrets
import string
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from importlib.resources import as_file, files
from importlib.resources.abc import Traversable
from pathlib import Path, PurePath, PurePosixPath

from ..platforms import InstallError, Platform
from ..runner import CommandError, Runner
from .tailscale import tailscale_cli

__all__ = [
    "STACK_NAME",
    "TailscaleStackOptions",
    "default_stack_dir",
    "generate_password",
    "install_tailscale_stack",
    "render_env",
    "stack_files",
    "stack_source",
]

STACK_NAME = "tailscale-stack"

#: Shown as the Tailscale IP in a dry run when Tailscale isn't connected.
DRY_RUN_TAILSCALE_IP = "100.x.x.x"

_CA_EXPORT = "docker cp caddy:/data/caddy/pki/authorities/local/root.crt {cert}"


def stack_files() -> Traversable:
    """The packaged stack folder (``docker-compose.yml``, ``Caddyfile``, ``.env.example``, docs)."""
    return files("network_kit") / "stacks" / STACK_NAME


@contextmanager
def stack_source() -> Iterator[Path]:
    """The packaged stack folder as a real path on disk, for copying."""
    with as_file(stack_files()) as path:
        yield path


def default_stack_dir(platform: Platform) -> PurePath:
    """The install folder: ``/opt/tailscale-stack`` on Linux, else ``~/tailscale-stack``."""
    if platform == "linux":
        return PurePosixPath("/opt") / STACK_NAME
    return Path.home() / STACK_NAME


def generate_password(length: int = 24) -> str:
    """A random letters-and-digits password, like the old ``/dev/urandom | base64`` one."""
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def render_env(example: str, *, password: str, tailscale_ip: str) -> str:
    r"""``.env`` from ``.env.example`` with the Pi-hole password and Tailscale IP filled in.

    Only the ``PIHOLE_PASSWORD=`` and ``TAILSCALE_IP=`` lines change, as with the old ``sed``.

    Example:
        >>> example = "TZ=UTC\nPIHOLE_PASSWORD=change-me\nTAILSCALE_IP=1.2.3.4\n"
        >>> render_env(example, password="pw", tailscale_ip="100.64.0.1")
        'TZ=UTC\nPIHOLE_PASSWORD=pw\nTAILSCALE_IP=100.64.0.1\n'
    """
    if "\n" in password or "\r" in password:
        raise InstallError("The Pi-hole password can't contain a line break")
    text = re.sub(r"(?m)^PIHOLE_PASSWORD=.*$", lambda _: f"PIHOLE_PASSWORD={password}", example)
    return re.sub(r"(?m)^TAILSCALE_IP=.*$", lambda _: f"TAILSCALE_IP={tailscale_ip}", text)


@dataclass(frozen=True, slots=True)
class TailscaleStackOptions:
    """Where and how to deploy the stack.

    Attributes:
        directory: Install folder. ``None`` means :func:`default_stack_dir`.
        password: Pi-hole admin password; a random one is generated when empty. Only used when
            ``.env`` doesn't exist yet: an existing ``.env`` is never overwritten.
        uninstall: Stop the stack (``docker compose down``) instead. Its data is kept.
    """

    directory: PurePath | None = None
    password: str = ""
    uninstall: bool = False


def _docker(platform: Platform, runner: Runner) -> None:
    if runner.which("docker") is not None:
        return
    match platform:
        case "linux":
            runner.say("Installing Docker")
            runner.run(["apt-get", "update"], sudo=True)
            try:
                runner.run(
                    ["apt-get", "install", "-y", "docker.io", "docker-compose-v2"], sudo=True
                )
            except CommandError:
                runner.run(
                    ["apt-get", "install", "-y", "docker.io", "docker-compose-plugin"], sudo=True
                )
        case "macos":
            raise InstallError("Install Docker first: brew install --cask docker")
        case "windows":
            raise InstallError("Install Docker Desktop first (winget install Docker.DockerDesktop)")


def _tailscale_ip(platform: Platform, runner: Runner) -> str:
    if platform != "macos" and runner.which("tailscale") is None:
        if platform == "linux":
            raise InstallError("Tailscale is required. Run: network-kit install tailscale --up")
        raise InstallError("Install Tailscale first (winget install Tailscale.Tailscale)")
    code, out = runner.capture([tailscale_cli(platform, runner), "ip", "-4"])
    ip = out.splitlines()[0].strip() if code == 0 and out else ""
    if ip:
        return ip
    if runner.dry_run:
        return DRY_RUN_TAILSCALE_IP
    raise InstallError("Tailscale is not connected (tailscale ip -4 failed)")


def _trust_hint(platform: Platform, target: PurePath) -> str:
    cert = target / "caddy-root.crt"
    lines = [f"Done. Install {cert} on devices (see README section 5):"]
    lines.append("  " + _CA_EXPORT.format(cert=cert))
    if platform == "macos":
        lines.append(
            "  sudo security add-trusted-cert -d -r trustRoot"
            f" -k /Library/Keychains/System.keychain {cert}"
        )
    elif platform == "windows":
        lines.append(
            f"  Import-Certificate -FilePath {cert} -CertStoreLocation Cert:\\CurrentUser\\Root"
        )
    return "\n".join(lines)


def install_tailscale_stack(
    options: TailscaleStackOptions, *, runner: Runner, platform: Platform
) -> str:
    """Copy the stack to its folder, write ``.env`` once, and ``docker compose up -d``.

    Needs Docker (installed with apt on Linux) and a connected Tailscale, whose IP Pi-hole and
    Caddy bind to. The Pi-hole password is never printed; it is in ``PIHOLE_PASSWORD`` in
    ``.env``, which is readable by its owner only.

    Args:
        options: Where to install, the password, or uninstall.
        runner: Runs the commands (or only shows them in a dry run).
        platform: The operating system.

    Returns:
        A summary for the user.

    Raises:
        InstallError: Docker or Tailscale missing or not connected.
    """
    target = options.directory or default_stack_dir(platform)
    root = platform == "linux"  # /opt needs root, as the old Linux script did

    if options.uninstall:
        if not runner.exists(target):
            return f"Nothing installed at {target}"
        runner.run(["docker", "compose", "down"], sudo=root, cwd=target)
        return f"Stack stopped. Remove {target} manually to delete its data (etc-pihole, .env)."

    _docker(platform, runner)
    tailscale_ip = _tailscale_ip(platform, runner)

    runner.mkdir(target, sudo=root)
    with stack_source() as source:
        runner.copy_tree(source, target, sudo=root)

    env_file = target / ".env"
    if runner.exists(env_file):
        runner.say(f"Keeping existing {env_file}")
    else:
        password = options.password or generate_password()
        example = (stack_files() / ".env.example").read_text(encoding="utf-8")
        env = render_env(example, password=password, tailscale_ip=tailscale_ip)
        runner.say(f"Writing {env_file} (Pi-hole password: PIHOLE_PASSWORD in that file)")
        # Readable by its owner only (Windows has no such permission bits).
        mode = None if platform == "windows" else 0o600
        runner.write(env_file, env, sudo=root, mode=mode, secrets=[password])

    # Pi-hole needs port 53; Ubuntu's systemd-resolved stub only binds 127.0.0.53, so there's no
    # conflict on the Tailscale IP.
    runner.run(["docker", "compose", "up", "-d"], sudo=root, cwd=target)
    return _trust_hint(platform, target)
