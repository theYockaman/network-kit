import re
from pathlib import PurePosixPath

import pytest

from fakes import FakeRunner
from network_kit import InstallError, StaticIpOptions, install_static_ip
from network_kit.installers import (
    netmask,
    render_netplan,
    static_ip_defaults,
    windows_dhcp_script,
    windows_static_ip_script,
)

# What the Bash installer wrote for its defaults (render_yaml in static-ip.sh).
BASH_DEFAULT_NETPLAN = """\
network:
  version: 2
  renderer: networkd
  ethernets:
    eth0:
      addresses: [192.168.4.139/24]
      routes:
        - to: default
          via: 192.168.4.1
      nameservers:
        addresses: [8.8.8.8]
"""


def linux_defaults(**overrides: object) -> StaticIpOptions:
    d = static_ip_defaults("linux")
    values: dict[str, object] = {
        "interface": d.interface,
        "address": d.address,
        "gateway": d.gateway,
        "nameservers": d.nameservers,
    }
    values.update(overrides)
    return StaticIpOptions(**values)  # type: ignore[arg-type]


def test_render_netplan_matches_the_bash_output() -> None:
    assert render_netplan("eth0", "192.168.4.139/24", "192.168.4.1", ["8.8.8.8"]) == (
        BASH_DEFAULT_NETPLAN
    )


def test_render_netplan_joins_nameservers_like_sed() -> None:
    yaml = render_netplan("enp3s0", "10.0.0.5/16", "10.0.0.1", ["1.1.1.1", "8.8.8.8"])
    assert "        addresses: [1.1.1.1, 8.8.8.8]\n" in yaml
    assert "    enp3s0:\n" in yaml


def test_render_netplan_without_nameservers() -> None:
    assert "addresses: []" in render_netplan("eth0", "10.0.0.5/24", "10.0.0.1", [])


@pytest.mark.parametrize(
    ("prefix", "mask"),
    [
        (8, "255.0.0.0"),
        (16, "255.255.0.0"),
        (24, "255.255.255.0"),
        (25, "255.255.255.128"),
        (30, "255.255.255.252"),
        (32, "255.255.255.255"),
    ],
)
def test_netmask(prefix: int, mask: str) -> None:
    assert netmask(prefix) == mask


@pytest.mark.parametrize(
    ("platform", "interface", "address", "nameservers"),
    [
        ("linux", "eth0", "192.168.4.139/24", ("8.8.8.8",)),
        ("macos", "Wi-Fi", None, ()),
        ("windows", "Ethernet", None, ("8.8.8.8",)),
    ],
)
def test_defaults_per_os(
    platform: str, interface: str, address: str | None, nameservers: tuple[str, ...]
) -> None:
    d = static_ip_defaults(platform)  # type: ignore[arg-type]
    assert (d.interface, d.address, d.nameservers) == (interface, address, nameservers)


def test_linux_dry_run_plan() -> None:
    runner = FakeRunner(paths=["/etc/netplan/50-cloud-init.yaml"])
    out = install_static_ip(
        linux_defaults(apply=True), runner=runner, platform="linux", now=lambda: 1700000000
    )
    assert runner.commands == [
        "sudo mkdir -p /etc/netplan/backup-1700000000",
        "sudo cp -a /etc/netplan/50-cloud-init.yaml /etc/netplan/backup-1700000000",
        "sudo tee /etc/netplan/01-pxe-static.yaml <<'EOF'",
        "sudo netplan apply",
    ]
    tee = next(line for line in runner.lines if "tee" in line)
    assert tee == (
        "+ sudo tee /etc/netplan/01-pxe-static.yaml <<'EOF'\n" + BASH_DEFAULT_NETPLAN + "EOF"
    )
    assert "Interface: eth0" in runner.output
    assert out == "Wrote /etc/netplan/01-pxe-static.yaml and ran netplan apply."
    assert runner.executed == []


def test_linux_without_apply_or_existing_files() -> None:
    runner = FakeRunner()
    file = PurePosixPath("/etc/netplan/99-mine.yaml")
    out = install_static_ip(
        linux_defaults(netplan_file=file), runner=runner, platform="linux", now=lambda: 5
    )
    assert runner.commands == [
        "sudo mkdir -p /etc/netplan/backup-5",
        "sudo tee /etc/netplan/99-mine.yaml <<'EOF'",
    ]
    assert "Run 'sudo netplan apply'" in out


def test_linux_as_root_has_no_sudo() -> None:
    runner = FakeRunner(sudo=False)
    install_static_ip(linux_defaults(), runner=runner, platform="linux", now=lambda: 5)
    assert runner.commands[0] == "mkdir -p /etc/netplan/backup-5"


def test_linux_real_run_writes_through_tee_after_confirmation() -> None:
    runner = FakeRunner(dry_run=False, paths=["/etc/netplan/a.yaml"])
    questions: list[str] = []

    def confirm(question: str) -> bool:
        questions.append(question)
        return True

    install_static_ip(
        linux_defaults(apply=True), runner=runner, platform="linux", confirm=confirm, now=lambda: 9
    )
    assert questions == ["Write netplan file and (optionally) apply it?"]
    assert runner.executed == [
        "sudo mkdir -p /etc/netplan/backup-9",
        "sudo cp -a /etc/netplan/a.yaml /etc/netplan/backup-9",
        "sudo tee /etc/netplan/01-pxe-static.yaml",
        "sudo netplan apply",
    ]
    assert runner.stdin["sudo tee /etc/netplan/01-pxe-static.yaml"] == BASH_DEFAULT_NETPLAN


def test_linux_backup_failure_is_only_a_warning() -> None:
    runner = FakeRunner(
        dry_run=False,
        paths=["/etc/netplan/a.yaml"],
        fail=["sudo cp -a /etc/netplan/a.yaml /etc/netplan/backup-9"],
    )
    install_static_ip(linux_defaults(yes=True), runner=runner, platform="linux", now=lambda: 9)
    assert "Warning: backup incomplete" in runner.output
    assert "sudo tee /etc/netplan/01-pxe-static.yaml" in runner.executed


@pytest.mark.parametrize("answer", [None, False])
def test_refused_confirmation_changes_nothing(answer: bool | None) -> None:
    runner = FakeRunner(dry_run=False)
    confirm = None if answer is None else (lambda _: False)
    with pytest.raises(InstallError, match="not confirmed"):
        install_static_ip(linux_defaults(), runner=runner, platform="linux", confirm=confirm)
    assert runner.executed == []


def test_yes_skips_the_question() -> None:
    runner = FakeRunner(dry_run=False)
    install_static_ip(linux_defaults(yes=True), runner=runner, platform="linux", confirm=None)
    assert any("tee" in line for line in runner.executed)


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"address": "192.168.1.5"}, "must include a prefix length"),
        ({"address": "192.168.1.300/24"}, "not an IPv4 address with prefix"),
        ({"address": "10.0.0.1/0"}, "prefix length must be 1-32"),
        ({"gateway": "router"}, "--gateway is not an IPv4 address"),
        ({"nameservers": ("8.8.8.8", "dns.google")}, "--nameservers has an invalid address"),
        ({"interface": "eth0: {evil}"}, "not a valid interface name"),
        ({"address": ""}, "are required"),
        ({"dhcp": True}, "--dhcp is not supported on linux"),
    ],
)
def test_linux_rejects_bad_input(overrides: dict[str, object], message: str) -> None:
    runner = FakeRunner()
    with pytest.raises(InstallError, match=message):
        install_static_ip(linux_defaults(**overrides), runner=runner, platform="linux")
    assert runner.commands == []


def test_ipv6_nameservers_are_allowed() -> None:
    runner = FakeRunner()
    install_static_ip(
        linux_defaults(nameservers=("2606:4700:4700::1111",)), runner=runner, platform="linux"
    )
    assert "addresses: [2606:4700:4700::1111]" in runner.output


def test_macos_static() -> None:
    runner = FakeRunner()
    options = StaticIpOptions(
        interface="Wi-Fi",
        address="192.168.1.50/24",
        gateway="192.168.1.1",
        nameservers=("1.1.1.1", "8.8.8.8"),
    )
    out = install_static_ip(options, runner=runner, platform="macos")
    assert runner.commands == [
        "sudo networksetup -setmanual Wi-Fi 192.168.1.50 255.255.255.0 192.168.1.1",
        "sudo networksetup -setdnsservers Wi-Fi 1.1.1.1 8.8.8.8",
    ]
    assert out == "Wi-Fi now uses 192.168.1.50/24 via 192.168.1.1."


def test_macos_service_names_with_spaces_stay_one_argument() -> None:
    runner = FakeRunner()
    options = StaticIpOptions(
        interface="USB 10/100 LAN", address="10.0.0.2/8", gateway="10.0.0.1", nameservers=()
    )
    install_static_ip(options, runner=runner, platform="macos")
    assert runner.commands == [
        "sudo networksetup -setmanual 'USB 10/100 LAN' 10.0.0.2 255.0.0.0 10.0.0.1"
    ]


def test_macos_asks_with_the_netmask() -> None:
    runner = FakeRunner(dry_run=False)
    asked: list[str] = []
    options = StaticIpOptions(interface="Wi-Fi", address="192.168.1.50/24", gateway="192.168.1.1")

    def confirm(question: str) -> bool:
        asked.append(question)
        return True

    install_static_ip(options, runner=runner, platform="macos", confirm=confirm)
    assert asked == ["Set Wi-Fi to 192.168.1.50 (255.255.255.0) via 192.168.1.1?"]
    assert len(runner.executed) == 1


def test_macos_dhcp() -> None:
    runner = FakeRunner()
    out = install_static_ip(
        StaticIpOptions(interface="Ethernet", dhcp=True), runner=runner, platform="macos"
    )
    assert runner.commands == [
        "sudo networksetup -setdhcp Ethernet",
        "sudo networksetup -setdnsservers Ethernet empty",
    ]
    assert out == "Ethernet now uses DHCP."


@pytest.mark.parametrize("platform", ["macos", "windows"])
def test_address_and_gateway_are_required(platform: str) -> None:
    with pytest.raises(InstallError, match="are required"):
        install_static_ip(
            StaticIpOptions(interface="x"),
            runner=FakeRunner(),
            platform=platform,  # type: ignore[arg-type]
        )


WINDOWS_STATIC = """\
$ErrorActionPreference = 'Stop'
Set-NetIPInterface -InterfaceAlias 'Ethernet' -Dhcp Disabled
Get-NetIPAddress -InterfaceAlias 'Ethernet' -AddressFamily IPv4 -ErrorAction SilentlyContinue \
| Remove-NetIPAddress -Confirm:$false -ErrorAction SilentlyContinue
Remove-NetRoute -InterfaceAlias 'Ethernet' -DestinationPrefix '0.0.0.0/0' -Confirm:$false \
-ErrorAction SilentlyContinue
New-NetIPAddress -InterfaceAlias 'Ethernet' -IPAddress '192.168.1.50' -PrefixLength 24 \
-DefaultGateway '192.168.1.1' | Out-Null
Set-DnsClientServerAddress -InterfaceAlias 'Ethernet' -ServerAddresses '1.1.1.1','8.8.8.8'"""


def test_windows_static_script() -> None:
    script = windows_static_ip_script(
        "Ethernet", "192.168.1.50", 24, "192.168.1.1", ["1.1.1.1", "8.8.8.8"]
    )
    assert script == WINDOWS_STATIC


def test_windows_script_quotes_aliases() -> None:
    script = windows_static_ip_script("Bob's NIC", "10.0.0.2", 8, "10.0.0.1", [])
    assert "-InterfaceAlias 'Bob''s NIC'" in script
    assert "Set-DnsClientServerAddress" not in script


def test_windows_dhcp_script() -> None:
    assert windows_dhcp_script("Wi-Fi").splitlines() == [
        "$ErrorActionPreference = 'Stop'",
        "Remove-NetRoute -InterfaceAlias 'Wi-Fi' -DestinationPrefix '0.0.0.0/0' -Confirm:$false"
        " -ErrorAction SilentlyContinue",
        "Set-NetIPInterface -InterfaceAlias 'Wi-Fi' -Dhcp Enabled",
        "Set-DnsClientServerAddress -InterfaceAlias 'Wi-Fi' -ResetServerAddresses",
    ]


def windows_options(**overrides: object) -> StaticIpOptions:
    values: dict[str, object] = {
        "interface": "Ethernet",
        "address": "192.168.1.50/24",
        "gateway": "192.168.1.1",
        "nameservers": ("1.1.1.1", "8.8.8.8"),
    }
    values.update(overrides)
    return StaticIpOptions(**values)  # type: ignore[arg-type]


def test_windows_dry_run_shows_the_script() -> None:
    runner = FakeRunner(sudo=False)
    out = install_static_ip(windows_options(), runner=runner, platform="windows")
    body = "\n".join(f"    {line}" for line in WINDOWS_STATIC.splitlines())
    assert runner.lines == [f"+ powershell -NoProfile -NonInteractive -Command {{\n{body}\n}}"]
    assert runner.captured == []  # no admin or adapter checks in a dry run
    assert out == "Ethernet now uses 192.168.1.50/24 via 192.168.1.1."


def test_windows_needs_an_elevated_terminal() -> None:
    runner = FakeRunner(dry_run=False, sudo=False, admin=False)
    with pytest.raises(InstallError, match="elevated"):
        install_static_ip(windows_options(yes=True), runner=runner, platform="windows")
    with pytest.raises(InstallError, match="elevated"):
        install_static_ip(windows_options(dhcp=True), runner=runner, platform="windows")
    assert runner.executed == []


def test_windows_checks_the_adapter_exists() -> None:
    runner = FakeRunner(
        dry_run=False,
        sudo=False,
        admin=True,
        captures={
            "powershell -NoProfile -NonInteractive -Command (Get-NetAdapter).Name -join ', '": (
                0,
                "Wi-Fi, Ethernet 2",
            )
        },
    )
    with pytest.raises(
        InstallError, match=re.escape("Interface 'Ethernet' not found. Available: Wi-Fi")
    ):
        install_static_ip(windows_options(yes=True), runner=runner, platform="windows")
    assert runner.executed == []


def test_windows_real_run() -> None:
    check = (
        "powershell -NoProfile -NonInteractive -Command"
        " Get-NetAdapter -Name 'Ethernet' -ErrorAction Stop | Out-Null"
    )
    runner = FakeRunner(dry_run=False, sudo=False, admin=True, captures={check: (0, "")})
    install_static_ip(windows_options(yes=True), runner=runner, platform="windows")
    assert runner.executed == ["powershell -NoProfile -NonInteractive -Command " + WINDOWS_STATIC]


def test_windows_dhcp_dry_run() -> None:
    runner = FakeRunner(sudo=False)
    out = install_static_ip(windows_options(dhcp=True), runner=runner, platform="windows")
    assert "-Dhcp Enabled" in runner.output
    assert out == "Ethernet now uses DHCP."
