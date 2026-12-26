"""The ``network-kit`` command line tool.

All logic lives in :func:`run`, which returns ``(exit_code, output)`` and never prints or exits
itself (the commands it starts write to the terminal as usual, and progress goes to stderr).
:func:`main` is the console-script entry point that wires it to the shell.
"""

from __future__ import annotations

import argparse
import getpass
import sys
from collections.abc import Callable, Sequence
from importlib.metadata import version
from pathlib import Path, PurePath, PurePosixPath
from typing import NoReturn

from .installers import (
    NordVpnOptions,
    PxeOptions,
    StaticIpOptions,
    TailscaleOptions,
    TailscaleStackOptions,
    install_nordvpn,
    install_pxe,
    install_python,
    install_ssh,
    install_static_ip,
    install_tailscale,
    install_tailscale_stack,
    static_ip_defaults,
)
from .installers.static_ip import NETPLAN_FILE
from .installers.tailscale_stack import default_stack_dir
from .platforms import InstallError, Platform, detect_platform
from .runner import CommandError, Runner, default_sudo

__all__ = ["INSTALLERS", "Prompt", "main", "run", "uninstall_command"]

DIST_NAME = "network-kit"

#: Asks the user for a value: ``prompt(question, secret)`` returns the answer.
Prompt = Callable[[str, bool], str]

#: Installer name, menu label, description, and the platforms it supports.
INSTALLERS: tuple[tuple[str, str, str, tuple[Platform, ...]], ...] = (
    (
        "static-ip",
        "Install Static IP",
        "Configure a static IP address",
        ("linux", "macos", "windows"),
    ),
    ("pxe", "Install PXE", "Install, save and copy OSes over the network", ("linux",)),
    (
        "tailscale",
        "Install Tailscale",
        "Install and configure Tailscale",
        ("linux", "macos", "windows"),
    ),
    (
        "tailscale-stack",
        "Install Tailscale Stack",
        "Pi-hole DNS + Caddy HTTPS",
        ("linux", "macos", "windows"),
    ),
    ("nordvpn", "Install NordVPN", "Install and configure NordVPN", ("linux", "macos", "windows")),
    ("ssh", "Install SSH", "OpenSSH server + firewall rule", ("linux",)),
    ("python", "Install Python", "Python 3, pip and a venv", ("linux",)),
)

HELP = f"""{DIST_NAME} - set up network configurations and services

Usage: {DIST_NAME} [-n] [<command> [options]]

Commands:
  (no command)                   Interactive menu in a terminal, else this help
  help                           Show this help
  install static-ip [...]        Configure a static IPv4 address
  install pxe [...]              PXE boot server: install, save and copy OSes (Linux)
  install tailscale [...]        Install and configure Tailscale
  install tailscale-stack [...]  Deploy Pi-hole + Caddy for your tailnet (needs Docker, Tailscale)
  install nordvpn [token]        Install and configure NordVPN
  install ssh                    Install OpenSSH server and open the firewall (Linux)
  install python                 Install Python 3, pip and ~/venv (Linux)
  menu                           Pick an installer from a menu
  delete                         Uninstall {DIST_NAME}
  exit, quit                     Do nothing

Options:
  -n, --dry-run    Show every command and file without changing anything
  -h, --help       Show this help
  -v, --version    Show the version

Examples:
  {DIST_NAME}
      Launch the interactive menu
  {DIST_NAME} install static-ip --address 192.168.4.139/24 --gateway 192.168.4.1 --apply
      Configure a static IP (Linux: netplan)
  {DIST_NAME} install pxe --interface eth0 --static-ip 192.168.4.139 --dry-run
      Preview a PXE server setup
  {DIST_NAME} install pxe --clone --proxy-dhcp --interface eth0 --static-ip 192.168.4.139
      Also save computers as images and copy them to new ones, next to the router's DHCP
  {DIST_NAME} install tailscale --authkey --up
      Install Tailscale and log in, asking for the auth key without echoing it
  {DIST_NAME} install nordvpn
      Install NordVPN, asking for the token without echoing it

Each installer lists its options with: {DIST_NAME} install <name> --help
Exit codes: 0 success, 1 error, 2 bad options.
"""

_DRY_RUN_HELP = "show every command and file without changing anything"


class _UsageError(Exception):
    pass


class _MissingError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    """An ArgumentParser that raises instead of printing and exiting."""

    def error(self, message: str) -> NoReturn:
        raise _UsageError(message)


def terminal_prompt(question: str, secret: bool) -> str:
    """Ask on the terminal; secret answers aren't echoed."""
    try:
        if secret:
            return getpass.getpass(f"{question}: ").strip()
        return input(f"{question}: ").strip()
    except EOFError:  # stdin closed: no answer
        return ""


def _default_prompt() -> Prompt | None:
    return terminal_prompt if sys.stdin.isatty() else None


def uninstall_command() -> list[str]:
    """The command that removes this installation of network-kit (uv tool or pip)."""
    prefix = Path(sys.prefix)
    if prefix.parent.name == "tools" and prefix.name == DIST_NAME:
        return ["uv", "tool", "uninstall", DIST_NAME]
    return [sys.executable, "-m", "pip", "uninstall", "-y", DIST_NAME]


# -- installer options -----------------------------------------------------------------------


def _parser(name: str, description: str) -> _Parser:
    parser = _Parser(prog=f"{DIST_NAME} install {name}", description=description, add_help=False)
    parser.add_argument("-h", "--help", action="store_true", help="show this help")
    parser.add_argument("-n", "--dry-run", action="store_true", help=_DRY_RUN_HELP)
    return parser


def _local_path(platform: Platform) -> Callable[[str], PurePath]:
    """Paths for the target OS, so Linux paths keep their slashes even when planned elsewhere."""
    return PurePosixPath if platform != "windows" else Path


def _static_ip_parser(platform: Platform) -> _Parser:
    defaults = static_ip_defaults(platform)
    parser = _parser(
        "static-ip",
        "Set a static IPv4 address: netplan on Linux, networksetup on macOS, the NetTCPIP"
        " cmdlets on Windows (elevated terminal).",
    )
    parser.add_argument(
        "--interface",
        "--service",
        metavar="NAME",
        help="interface (Linux, Windows) or network service (macOS)"
        f" (default: {defaults.interface})",
    )
    address_default = defaults.address or "required"
    gateway_default = defaults.gateway or "required"
    parser.add_argument(
        "--address",
        metavar="ADDR/CIDR",
        help=f"IPv4 address with prefix (default: {address_default})",
    )
    parser.add_argument(
        "--gateway", metavar="IP", help=f"IPv4 gateway (default: {gateway_default})"
    )
    ns_default = ",".join(defaults.nameservers) or "none"
    parser.add_argument(
        "--nameservers", metavar="CSV", help=f"comma-separated DNS servers (default: {ns_default})"
    )
    parser.add_argument(
        "--file", metavar="PATH", help=f"netplan file to write, Linux (default: {NETPLAN_FILE})"
    )
    parser.add_argument(
        "--apply", action="store_true", help="run 'netplan apply' after writing, Linux"
    )
    parser.add_argument(
        "--dhcp", action="store_true", help="switch back to DHCP, macOS and Windows"
    )
    parser.add_argument(
        "-y", "--yes", action="store_true", help="don't ask before changing anything"
    )
    return parser


def _pxe_parser() -> _Parser:
    d = PxeOptions()
    parser = _parser(
        "pxe",
        "Set up a PXE boot server (dnsmasq DHCP/TFTP, NFS) serving one image and, with --clone,"
        " saving disks as images and copying them to other computers. Linux only."
        " Safe to re-run; re-run with other options to switch the served image.",
    )
    add = parser.add_argument
    add(
        "--interface",
        metavar="IFACE",
        default=d.interface,
        help=f"network interface (default: {d.interface})",
    )
    add(
        "--static-ip",
        metavar="IP",
        default=d.static_ip,
        help=f"PXE/NFS host IP (default: {d.static_ip})",
    )
    add(
        "--image",
        choices=["ubuntu-lts-headless", "custom"],
        default=d.image,
        help=f"image to publish (default: {d.image})",
    )
    add("--base-iso", metavar="PATH", help="local ISO for the Ubuntu LTS image (default: download)")
    add("--custom-iso", metavar="PATH", help="local ISO to publish with --image custom")
    add("--image-url", metavar="URL", help="download the ISO from this URL and publish it")
    add("--force", action="store_true", help="overwrite an image that is already served")
    add(
        "--ubuntu-version",
        metavar="VER",
        default=d.ubuntu_version,
        help=f"Ubuntu LTS release to download (default: {d.ubuntu_version})",
    )
    add(
        "--dhcp-start",
        metavar="IP",
        default=d.dhcp_range_start,
        help=f"first DHCP address (default: {d.dhcp_range_start})",
    )
    add(
        "--dhcp-end",
        metavar="IP",
        default=d.dhcp_range_end,
        help=f"last DHCP address (default: {d.dhcp_range_end})",
    )
    add(
        "--gateway",
        metavar="IP",
        default=d.gateway_ip,
        help=f"router for DHCP clients (default: {d.gateway_ip})",
    )
    add(
        "--dns",
        metavar="IP",
        default=d.dns_server,
        help=f"DNS server for DHCP clients (default: {d.dns_server})",
    )
    add(
        "--proxy-dhcp",
        action="store_true",
        help="keep the network's own DHCP server (your router): only add the boot information."
        " --dhcp-start, --dhcp-end, --gateway and --dns are then unused",
    )
    add(
        "--clone",
        action="store_true",
        help="also serve Clonezilla: save a computer's disk as an image, copy it to others",
    )
    add(
        "--clonezilla-iso",
        metavar="PATH",
        help="local Clonezilla live ISO, amd64 (default: download)",
    )
    add(
        "--clonezilla-version",
        metavar="VER",
        default=d.clonezilla_version,
        help=f"Clonezilla live release to download (default: {d.clonezilla_version})",
    )
    add(
        "--images-dir",
        metavar="PATH",
        default=str(d.images_dir),
        help=f"where saved images are kept (default: {d.images_dir})",
    )
    add(
        "--image-clients",
        metavar="CIDR",
        default=d.image_clients,
        help="network that may read and write saved images (default: the /24 of --static-ip)",
    )
    add("--tftp-root", metavar="PATH", default=str(d.tftp_root), help=f"(default: {d.tftp_root})")
    add("--nfs-root", metavar="PATH", default=str(d.nfs_root), help=f"(default: {d.nfs_root})")
    add("--iso-mount", metavar="PATH", default=str(d.iso_mount), help=f"(default: {d.iso_mount})")
    add(
        "--exports-file",
        metavar="PATH",
        default=str(d.exports_file),
        help=f"(default: {d.exports_file})",
    )
    add(
        "--dnsmasq-conf",
        metavar="PATH",
        default=str(d.dnsmasq_conf),
        help=f"backed up first (default: {d.dnsmasq_conf})",
    )
    return parser


def _tailscale_parser() -> _Parser:
    parser = _parser("tailscale", "Install Tailscale and optionally run 'tailscale up'.")
    parser.add_argument(
        "--authkey",
        metavar="KEY",
        nargs="?",
        const="",
        help="auth key for 'tailscale up' (tskey-...); give the flag alone to be asked for it",
    )
    parser.add_argument("--hostname", metavar="NAME", default="", help="device name on the tailnet")
    parser.add_argument("--up", action="store_true", help="run 'tailscale up' after installing")
    return parser


def _stack_parser(platform: Platform) -> _Parser:
    parser = _parser(
        "tailscale-stack",
        "Deploy the Pi-hole (DNS) + Caddy (HTTPS) stack for your tailnet with Docker Compose."
        " Needs Docker and a connected Tailscale. An existing .env is never overwritten.",
    )
    parser.add_argument(
        "--dir", metavar="PATH", help=f"install folder (default: {default_stack_dir(platform)})"
    )
    parser.add_argument(
        "--password",
        metavar="PW",
        nargs="?",
        const="",
        help="Pi-hole admin password (default: random, saved in .env); give the flag alone to be"
        " asked for it",
    )
    parser.add_argument(
        "--uninstall", action="store_true", help="stop the stack (its data is kept)"
    )
    return parser


def _nordvpn_parser() -> _Parser:
    parser = _parser(
        "nordvpn",
        "Install NordVPN. On Linux, also log in with a token and turn on autoconnect and"
        " meshnet; on macOS and Windows, log in in the app.",
    )
    parser.add_argument(
        "token",
        nargs="?",
        default="",
        help="NordVPN token (Linux; asked for without echo if left out)",
    )
    return parser


def _simple_parser(name: str, description: str) -> _Parser:
    return _parser(name, description)


def _parsers(platform: Platform) -> dict[str, Callable[[], _Parser]]:
    return {
        "static-ip": lambda: _static_ip_parser(platform),
        "pxe": _pxe_parser,
        "tailscale": _tailscale_parser,
        "tailscale-stack": lambda: _stack_parser(platform),
        "nordvpn": _nordvpn_parser,
        "ssh": lambda: _simple_parser(
            "ssh", "Install OpenSSH server, enable it at boot and run 'ufw allow ssh'. Linux only."
        ),
        "python": lambda: _simple_parser(
            "python", "Install Python 3, pip and venv, and create ~/venv. Linux only."
        ),
    }


# -- running installers -----------------------------------------------------------------------


def _ask(value: str | None, question: str, prompt: Prompt | None, *, secret: bool = False) -> str:
    if value:
        return value
    if prompt is None:
        raise _MissingError(question)
    answer = prompt(question, secret)
    if not answer:
        raise _MissingError(question)
    return answer


def _confirmer(prompt: Prompt | None) -> Callable[[str], bool] | None:
    if prompt is None:
        return None
    return lambda question: prompt(f"{question} [y/N]", False).lower() in {"y", "yes"}


def _csv(value: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in value.split(",") if part.strip())


def _do_install(
    name: str,
    opts: argparse.Namespace,
    *,
    runner: Runner,
    platform: Platform,
    prompt: Prompt | None,
) -> str:
    match name:
        case "static-ip":
            defaults = static_ip_defaults(platform)
            address = opts.address or defaults.address
            gateway = opts.gateway or defaults.gateway
            if not opts.dhcp:
                address = _ask(address, "IPv4 address with prefix (e.g. 192.168.1.50/24)", prompt)
                gateway = _ask(gateway, "Gateway IPv4 address", prompt)
            nameservers = (
                defaults.nameservers if opts.nameservers is None else _csv(opts.nameservers)
            )
            options = StaticIpOptions(
                interface=opts.interface or defaults.interface,
                address=address or "",
                gateway=gateway or "",
                nameservers=nameservers,
                netplan_file=PurePosixPath(opts.file) if opts.file else NETPLAN_FILE,
                apply=opts.apply,
                dhcp=opts.dhcp,
                yes=opts.yes,
            )
            return install_static_ip(
                options, runner=runner, platform=platform, confirm=_confirmer(prompt)
            )
        case "pxe":
            path = _local_path("linux")
            return install_pxe(
                PxeOptions(
                    interface=opts.interface,
                    static_ip=opts.static_ip,
                    image=opts.image,
                    base_iso=path(opts.base_iso) if opts.base_iso else None,
                    custom_iso=path(opts.custom_iso) if opts.custom_iso else None,
                    image_url=opts.image_url,
                    force=opts.force,
                    dhcp_range_start=opts.dhcp_start,
                    dhcp_range_end=opts.dhcp_end,
                    gateway_ip=opts.gateway,
                    dns_server=opts.dns,
                    tftp_root=path(opts.tftp_root),
                    nfs_root=path(opts.nfs_root),
                    iso_mount=path(opts.iso_mount),
                    exports_file=path(opts.exports_file),
                    dnsmasq_conf=path(opts.dnsmasq_conf),
                    ubuntu_version=opts.ubuntu_version,
                    proxy_dhcp=opts.proxy_dhcp,
                    clone=opts.clone,
                    clonezilla_iso=path(opts.clonezilla_iso) if opts.clonezilla_iso else None,
                    clonezilla_version=opts.clonezilla_version,
                    images_dir=path(opts.images_dir),
                    image_clients=opts.image_clients,
                ),
                runner=runner,
                platform=platform,
            )
        case "tailscale":
            authkey: str = opts.authkey or ""
            if opts.authkey == "":  # the flag without a value: ask for it
                authkey = _ask(None, "Tailscale auth key", prompt, secret=True)
            return install_tailscale(
                TailscaleOptions(authkey=authkey, hostname=opts.hostname, up=opts.up),
                runner=runner,
                platform=platform,
            )
        case "tailscale-stack":
            password: str = opts.password or ""
            if opts.password == "":
                password = _ask(None, "Pi-hole admin password", prompt, secret=True)
            directory = _local_path(platform)(opts.dir) if opts.dir else None
            return install_tailscale_stack(
                TailscaleStackOptions(
                    directory=directory, password=password, uninstall=opts.uninstall
                ),
                runner=runner,
                platform=platform,
            )
        case "nordvpn":
            token: str = opts.token
            if platform == "linux" and not token and not runner.dry_run:
                token = _ask(None, "Enter your NordVPN token", prompt, secret=True)
            return install_nordvpn(NordVpnOptions(token=token), runner=runner, platform=platform)
        case "ssh":
            return install_ssh(runner=runner, platform=platform)
        case _:
            return install_python(runner=runner, platform=platform)


def _install(
    args: list[str],
    *,
    runner: Runner,
    platform: Platform,
    prompt: Prompt | None,
) -> tuple[int, str]:
    if not args or args[0] in {"-h", "--help"}:
        if args:
            return 0, HELP
        return 1, f"'install' requires a subcommand\n\n{HELP}"
    name, rest = args[0], args[1:]
    parsers = _parsers(platform)
    if name not in parsers:
        return 1, f"Unknown install subcommand: {name}\n\n{HELP}"
    parser = parsers[name]()
    try:
        opts = parser.parse_args(rest)
    except _UsageError as error:
        return 2, f"{error}.\n\n{parser.format_help()}"
    if opts.help:
        return 0, parser.format_help()
    if opts.dry_run:
        runner.dry_run = True
    try:
        out = _do_install(name, opts, runner=runner, platform=platform, prompt=prompt)
    except _MissingError as missing:
        return 1, f"install {name}: missing {missing.args[0].lower()}.\n\n{parser.format_help()}"
    except InstallError as error:
        return 1, f"install {name}: {error}"
    except CommandError as error:
        return error.returncode or 1, str(error)
    if runner.dry_run:
        out += "\nDry run: nothing was changed."
    return 0, out


# -- menu ---------------------------------------------------------------------------------------


def _menu_args(name: str, platform: Platform, prompt: Prompt) -> list[str] | None:
    """Ask for the values an installer needs, as the old whiptail dialogs did."""

    def ask(question: str, default: str = "", *, secret: bool = False) -> str:
        shown = f"{question} [{default}]" if default else question
        return prompt(shown, secret) or default

    def yes(question: str) -> bool:
        return prompt(f"{question} [y/N]", False).lower() in {"y", "yes"}

    match name:
        case "static-ip":
            d = static_ip_defaults(platform)
            label = "Network service" if platform == "macos" else "Network interface"
            args = ["--interface", ask(label, d.interface)]
            for flag, question, default in [
                ("--address", "IP address with CIDR (e.g. 192.168.4.139/24)", d.address or ""),
                ("--gateway", "Gateway IP", d.gateway or ""),
                ("--nameservers", "DNS servers (comma-separated)", ",".join(d.nameservers)),
            ]:
                value = ask(question, default)
                if value:
                    args += [flag, value]
            if platform == "linux":
                args.append("-y")
                if yes("Apply configuration immediately?"):
                    args.append("--apply")
            return args
        case "pxe":
            d_pxe = PxeOptions()
            args = [
                "--interface",
                ask("Network interface", d_pxe.interface),
                "--static-ip",
                ask("PXE server IP", d_pxe.static_ip),
            ]
            if yes("Does a router on this network already hand out IP addresses (DHCP)?"):
                args.append("--proxy-dhcp")
            if yes("Also save computers as images and copy them to others?"):
                args.append("--clone")
            return args
        case "tailscale":
            args = []
            key = ask("Tailscale auth key (optional)", secret=True)
            if key:
                args += ["--authkey", key]
            hostname = ask("Hostname for this device (optional)")
            if hostname:
                args += ["--hostname", hostname]
            if yes("Run 'tailscale up' after installation?"):
                args.append("--up")
            return args
        case "tailscale-stack":
            password = ask("Pi-hole admin password (blank = generate)", secret=True)
            return ["--password", password] if password else []
        case _:
            return []


def _menu(runner: Runner, platform: Platform, prompt: Prompt | None) -> tuple[int, str]:
    if prompt is None:
        return 1, "The menu needs a terminal. Run a command instead.\n\n" + HELP
    items = [(name, label) for name, label, _, oses in INSTALLERS if platform in oses]
    items.append(("delete", f"Delete (uninstall {DIST_NAME})"))
    lines = [f"  {number}. {label}" for number, (_, label) in enumerate(items, 1)]
    menu = "\n".join([f"{DIST_NAME}: choose an option", *lines, "  0. Exit"])
    while True:
        runner.say(menu)
        choice = prompt("Choice", False)
        if choice in {"", "0", "q", "exit"}:
            return 0, "Exiting."
        if not choice.isdigit() or not 1 <= int(choice) <= len(items):
            runner.say(f"Invalid option: {choice}")
            continue
        name = items[int(choice) - 1][0]
        if name == "delete":
            return _delete(runner)
        args = _menu_args(name, platform, prompt)
        dry = ["--dry-run"] if runner.dry_run else []
        _, out = _install(
            [name, *(args or []), *dry], runner=runner, platform=platform, prompt=prompt
        )
        runner.say(out)


def _delete(runner: Runner) -> tuple[int, str]:
    try:
        runner.run(uninstall_command())
    except CommandError as error:
        return error.returncode or 1, str(error)
    return 0, f"{DIST_NAME} uninstalled."


# -- entry points -------------------------------------------------------------------------------


def run(
    argv: Sequence[str],
    *,
    runner: Runner | None = None,
    prompt: Prompt | None = None,
    platform: Platform | None = None,
) -> tuple[int, str]:
    """Run the CLI with ``argv`` (without the program name). Returns ``(exit_code, output)``.

    Args:
        argv: The arguments.
        runner: Runs the commands. Defaults to a real :class:`Runner` that uses ``sudo`` for
            root-only steps when not already root (honouring ``--dry-run``).
        prompt: Asks for missing values and confirmations. Defaults to the terminal when stdin is
            one, else missing values are an error and confirmations are refused.
        platform: The operating system to configure. Defaults to this one.
    """
    args = list(argv)
    dry_run = False
    while args and args[0] in {"-n", "--dry-run"}:
        dry_run = True
        args.pop(0)
    command = args[0] if args else None

    if command in {"-h", "--help", "help"}:
        return 0, HELP
    if command in {"-v", "--version"}:
        return 0, version(DIST_NAME)
    if command in {"exit", "quit"}:
        return 0, ""

    if platform is None:
        platform = detect_platform()
        if platform is None:
            return 1, f"{DIST_NAME} supports Linux, macOS and Windows, not {sys.platform}."
    if runner is None:
        runner = Runner(dry_run=dry_run, sudo=default_sudo())
    elif dry_run:
        runner.dry_run = True
    if prompt is None:
        prompt = _default_prompt()

    match command:
        case None:
            if prompt is None:
                return 0, HELP
            return _menu(runner, platform, prompt)
        case "menu":
            return _menu(runner, platform, prompt)
        case "install":
            return _install(args[1:], runner=runner, platform=platform, prompt=prompt)
        case "delete":
            return _delete(runner)
        case _:
            return 1, f"Unknown command: {command}\n\n{HELP}"


def main(argv: Sequence[str] | None = None) -> int:
    """Console-script entry point: run the CLI, print its output and return the exit code."""
    try:
        code, out = run(sys.argv[1:] if argv is None else argv)
    except KeyboardInterrupt:
        return 130
    if out:
        print(out.rstrip(), file=sys.stdout if code == 0 else sys.stderr)
    return code
