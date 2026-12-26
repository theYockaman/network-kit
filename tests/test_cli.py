import re
import sys
from pathlib import Path

import pytest

from fakes import FakeRunner, Prompter
from network_kit import cli
from network_kit.cli import HELP, main, run, uninstall_command

UBUNTU_URL = "https://releases.ubuntu.com/24.04/ubuntu-24.04-live-server-amd64.iso"


ARGS_LINUX_IP = ["--address", "10.0.0.5/24", "--gateway", "10.0.0.1"]


@pytest.mark.parametrize("argv", [["help"], ["-h"], ["--help"], ["-n", "--help"]])
def test_prints_help(argv: list[str]) -> None:
    code, out = run(argv)
    assert code == 0
    assert out == HELP
    assert "install static-ip [...]" in out


def test_no_command_without_a_terminal_prints_help() -> None:
    assert run([], runner=FakeRunner(), prompt=None, platform="linux") == (0, HELP)


def test_prints_the_version() -> None:
    code, out = run(["--version"])
    assert code == 0
    assert re.match(r"^\d+\.\d+\.\d+", out)


@pytest.mark.parametrize("argv", [["exit"], ["quit"]])
def test_exit_and_quit_do_nothing(argv: list[str]) -> None:
    assert run(argv) == (0, "")


def test_unknown_command() -> None:
    code, out = run(["nope"], runner=FakeRunner(), platform="linux")
    assert code == 1
    assert out.startswith("Unknown command: nope\n")


def test_install_needs_a_subcommand() -> None:
    code, out = run(["install"], runner=FakeRunner(), platform="linux")
    assert code == 1
    assert out.startswith("'install' requires a subcommand")
    assert run(["install", "--help"], runner=FakeRunner(), platform="linux") == (0, HELP)


def test_unknown_install_subcommand() -> None:
    code, out = run(["install", "bogus"], runner=FakeRunner(), platform="linux")
    assert code == 1
    assert out.startswith("Unknown install subcommand: bogus")


def test_unknown_installer_option_exits_2() -> None:
    code, out = run(["install", "tailscale", "--bogus"], runner=FakeRunner(), platform="linux")
    assert code == 2
    assert "--bogus" in out
    assert "usage: network-kit install tailscale" in out


@pytest.mark.parametrize(
    ("name", "options"),
    [
        ("static-ip", ["--interface", "--address", "--gateway", "--nameservers", "--apply", "-y"]),
        (
            "pxe",
            ["--interface", "--static-ip", "--image", "--custom-iso", "--image-url", "--force"],
        ),
        ("tailscale", ["--authkey", "--hostname", "--up", "--dry-run"]),
        ("tailscale-stack", ["--dir", "--password", "--uninstall", "--dry-run"]),
        ("nordvpn", ["token", "--dry-run"]),
        ("ssh", ["--dry-run"]),
        ("python", ["--dry-run"]),
    ],
)
def test_installer_help(name: str, options: list[str]) -> None:
    runner = FakeRunner()
    code, out = run(["install", name, "--help"], runner=runner, platform="linux")
    assert code == 0
    for option in options:
        assert option in out
    assert runner.lines == []


def test_static_ip_help_shows_this_os_defaults() -> None:
    _, linux = run(["install", "static-ip", "-h"], platform="linux")
    _, mac = run(["install", "static-ip", "-h"], platform="macos")
    assert "(default: eth0)" in linux
    assert "192.168.4.139/24" in linux
    assert "(default: Wi-Fi)" in mac


def test_unsupported_os(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "sunos5")
    code, out = run(["install", "ssh"])
    assert code == 1
    assert "not sunos5" in out


def test_dry_run_flag_turns_a_real_runner_into_a_dry_one() -> None:
    runner = FakeRunner(dry_run=False)
    code, out = run(["install", "static-ip", "--dry-run"], runner=runner, platform="linux")
    assert code == 0, out
    assert out.endswith("\nDry run: nothing was changed.")
    assert runner.dry_run
    assert runner.executed == []
    assert "sudo tee /etc/netplan/01-pxe-static.yaml <<'EOF'" in runner.commands


def test_leading_dry_run_flag() -> None:
    runner = FakeRunner(dry_run=False)
    code, _ = run(["-n", "install", "ssh"], runner=runner, platform="linux")
    assert code == 0
    assert runner.executed == []


def test_default_runner_honours_dry_run(capsys: pytest.CaptureFixture[str]) -> None:
    # No runner given: the CLI makes a real one, which must not run anything in a dry run
    # (the autouse fixture fails the test if a command is started).
    code, out = run(["install", "tailscale", "--dry-run"], platform="windows", prompt=None)
    assert code == 0, out
    assert "Dry run" in out


def test_static_ip_linux_options() -> None:
    runner = FakeRunner()
    code, _ = run(
        [
            "install",
            "static-ip",
            "--interface",
            "enp3s0",
            *ARGS_LINUX_IP,
            "--nameservers",
            "1.1.1.1, 9.9.9.9",
            "--file",
            "/etc/netplan/90-x.yaml",
            "--apply",
        ],
        runner=runner,
        platform="linux",
    )
    assert code == 0
    assert "    enp3s0:\n" in runner.output
    assert "addresses: [1.1.1.1, 9.9.9.9]" in runner.output
    assert "sudo tee /etc/netplan/90-x.yaml <<'EOF'" in runner.commands
    assert runner.commands[-1] == "sudo netplan apply"


def test_static_ip_empty_nameservers() -> None:
    runner = FakeRunner()
    run(["install", "static-ip", "--nameservers", ""], runner=runner, platform="linux")
    assert "addresses: []" in runner.output


def test_static_ip_needs_confirmation_without_a_terminal() -> None:
    runner = FakeRunner(dry_run=False)
    code, out = run(["install", "static-ip"], runner=runner, platform="linux", prompt=None)
    assert code == 1
    assert out == "install static-ip: Aborted: not confirmed (pass --yes to skip the question)"
    assert runner.executed == []


def test_static_ip_confirmed_in_a_terminal() -> None:
    runner = FakeRunner(dry_run=False)
    prompt = Prompter("y")
    code, _ = run(["install", "static-ip"], runner=runner, platform="linux", prompt=prompt)
    assert code == 0
    assert prompt.asked == [("Write netplan file and (optionally) apply it? [y/N]", False)]
    assert "sudo tee /etc/netplan/01-pxe-static.yaml" in runner.executed


def test_static_ip_macos_asks_for_missing_values() -> None:
    runner = FakeRunner()
    prompt = Prompter("192.168.1.50/24", "192.168.1.1")
    code, _ = run(["install", "static-ip"], runner=runner, platform="macos", prompt=prompt)
    assert code == 0
    assert [q for q, _ in prompt.asked] == [
        "IPv4 address with prefix (e.g. 192.168.1.50/24)",
        "Gateway IPv4 address",
    ]
    assert runner.commands == [
        "sudo networksetup -setmanual Wi-Fi 192.168.1.50 255.255.255.0 192.168.1.1"
    ]


def test_static_ip_macos_missing_values_without_a_terminal() -> None:
    code, out = run(["install", "static-ip"], runner=FakeRunner(), platform="macos")
    assert code == 1
    assert out.startswith("install static-ip: missing ipv4 address with prefix")


def test_static_ip_service_alias_and_dhcp() -> None:
    runner = FakeRunner()
    code, _ = run(
        ["install", "static-ip", "--service", "Ethernet", "--dhcp"], runner=runner, platform="macos"
    )
    assert code == 0
    assert runner.commands[0] == "sudo networksetup -setdhcp Ethernet"


def test_static_ip_dhcp_on_linux_is_an_error() -> None:
    code, out = run(["install", "static-ip", "--dhcp"], runner=FakeRunner(), platform="linux")
    assert code == 1
    assert "--dhcp is not supported on linux" in out


def test_static_ip_bad_address() -> None:
    code, out = run(
        ["install", "static-ip", "--address", "10.0.0.5"], runner=FakeRunner(), platform="linux"
    )
    assert code == 1
    assert "prefix length" in out


def test_pxe_options() -> None:
    runner = FakeRunner(paths=["/isos/x.iso"])
    code, out = run(
        [
            "install",
            "pxe",
            "--interface",
            "enp1s0",
            "--static-ip",
            "10.0.0.2",
            "--image",
            "custom",
            "--custom-iso",
            "/isos/x.iso",
            "--force",
            "--dhcp-start",
            "10.0.0.50",
            "--dhcp-end",
            "10.0.0.60",
            "--gateway",
            "10.0.0.1",
            "--dns",
            "1.1.1.1",
            "--tftp-root",
            "/tftp",
            "--nfs-root",
            "/nfs",
        ],
        runner=runner,
        platform="linux",
    )
    assert code == 0, out
    assert "interface=enp1s0\n" in runner.output
    assert "dhcp-option=6,1.1.1.1" in runner.output
    assert "sudo mount -o loop /isos/x.iso /mnt/iso" in runner.commands
    assert "nfsroot=10.0.0.2:/nfs/custom" in runner.output


def test_pxe_clone_options() -> None:
    runner = FakeRunner(paths=["/isos/x.iso", "/isos/cz.iso"])
    args = ["--image", "custom", "--custom-iso", "/isos/x.iso", "--static-ip", "10.0.0.2"]
    args += ["--clone", "--clonezilla-iso", "/isos/cz.iso", "--proxy-dhcp"]
    args += ["--images-dir", "/data/images", "--image-clients", "10.0.0.0/16"]
    code, out = run(["install", "pxe", *args], runner=runner, platform="linux")
    assert code == 0, out
    assert "dhcp-range=10.0.0.2,proxy\n" in runner.output
    assert "sudo mount -o loop /isos/cz.iso /mnt/iso" in runner.commands
    assert "/data/images 10.0.0.0/16(rw,sync,no_subtree_check,all_squash)" in runner.output
    assert "Saved images: /data/images\n" in out


def test_pxe_clonezilla_version() -> None:
    runner = FakeRunner(urls=[UBUNTU_URL])
    args = ["install", "pxe", "--clone", "--clonezilla-version"]
    assert run([*args, "3.3.5-12"], runner=runner, platform="linux")[0] == 0
    assert "/clonezilla_live_stable/3.3.5-12/clonezilla-live-3.3.5-12-amd64.iso" in runner.output
    code, out = run([*args, "latest"], runner=FakeRunner(), platform="linux")
    assert code == 1
    assert "--clonezilla-version must look like" in out


def test_pxe_rejects_unknown_images() -> None:
    code, out = run(["install", "pxe", "--image", "arch"], runner=FakeRunner(), platform="linux")
    assert code == 2
    assert "invalid choice" in out


def test_pxe_on_windows() -> None:
    code, out = run(["install", "pxe"], runner=FakeRunner(), platform="windows")
    assert (code, out) == (1, "install pxe: pxe is not supported on windows")


def test_tailscale_authkey_flag_alone_asks_secretly() -> None:
    runner = FakeRunner(programs=["tailscale", "tailscaled"])
    prompt = Prompter("tskey-from-prompt")
    code, _ = run(
        ["install", "tailscale", "--authkey", "--up"],
        runner=runner,
        platform="linux",
        prompt=prompt,
    )
    assert code == 0
    assert prompt.asked == [("Tailscale auth key", True)]
    assert "tskey-from-prompt" not in runner.output
    assert runner.commands == ["sudo tailscale up --authkey 'file:<temporary file>'"]


def test_tailscale_authkey_value() -> None:
    runner = FakeRunner(programs=["tailscale", "tailscaled"])
    code, out = run(
        ["install", "tailscale", "--authkey", "tskey-x", "--hostname", "nas", "--up"],
        runner=runner,
        platform="linux",
    )
    assert code == 0
    assert "tskey-x" not in runner.output + out
    assert runner.commands == ["sudo tailscale up --authkey 'file:<temporary file>' --hostname nas"]


def test_tailscale_stack_password_flag_alone_asks_secretly() -> None:
    runner = FakeRunner(
        programs=["docker", "tailscale"], captures={"tailscale ip -4": (0, "100.1.2.3")}
    )
    prompt = Prompter("pw-from-prompt")
    code, out = run(
        ["install", "tailscale-stack", "--password"], runner=runner, platform="linux", prompt=prompt
    )
    assert code == 0, out
    assert prompt.asked == [("Pi-hole admin password", True)]
    assert "pw-from-prompt" not in runner.output


def test_tailscale_stack_dir_and_uninstall() -> None:
    runner = FakeRunner(paths=["/srv/stack"])
    code, _ = run(
        ["install", "tailscale-stack", "--dir", "/srv/stack", "--uninstall"],
        runner=runner,
        platform="linux",
    )
    assert code == 0
    assert runner.commands == ["cd /srv/stack && sudo docker compose down"]


def test_nordvpn_asks_for_the_token_secretly() -> None:
    runner = FakeRunner(dry_run=False)
    prompt = Prompter("tok-123")
    code, _ = run(["install", "nordvpn"], runner=runner, platform="linux", prompt=prompt)
    assert code == 0
    assert prompt.asked == [("Enter your NordVPN token", True)]
    assert "sudo nordvpn login --token tok-123" in runner.executed
    assert "tok-123" not in runner.output


def test_nordvpn_token_argument() -> None:
    runner = FakeRunner()
    code, _ = run(["install", "nordvpn", "tok-456"], runner=runner, platform="linux")
    assert code == 0
    assert "sudo nordvpn login --token ****" in runner.commands


def test_nordvpn_without_a_token_or_terminal() -> None:
    runner = FakeRunner(dry_run=False)
    code, out = run(["install", "nordvpn"], runner=runner, platform="linux", prompt=None)
    assert code == 1
    assert out.startswith("install nordvpn: missing enter your nordvpn token.")
    assert runner.executed == []


def test_nordvpn_dry_run_does_not_ask() -> None:
    prompt = Prompter()
    code, _ = run(
        ["install", "nordvpn", "-n"], runner=FakeRunner(), platform="linux", prompt=prompt
    )
    assert code == 0
    assert prompt.asked == []


def test_command_failures_return_their_exit_code() -> None:
    runner = FakeRunner(dry_run=False, fail=["sudo apt update"])
    code, out = run(["install", "ssh"], runner=runner, platform="linux")
    assert code == 1
    assert out == "Command failed with exit code 1: sudo apt update"


def test_ssh_and_python() -> None:
    runner = FakeRunner()
    assert run(["install", "ssh"], runner=runner, platform="linux")[0] == 0
    assert run(["install", "python"], runner=runner, platform="linux")[0] == 0
    assert "sudo ufw allow ssh" in runner.commands
    assert "sudo apt install -y python3 python3-pip python3-venv" in runner.commands


def test_delete() -> None:
    runner = FakeRunner()
    code, out = run(["delete"], runner=runner, platform="linux")
    assert (code, out) == (0, "network-kit uninstalled.")
    assert len(runner.commands) == 1


def test_delete_failure() -> None:
    command = " ".join(uninstall_command())
    runner = FakeRunner(dry_run=False, fail=[command])
    code, _ = run(["delete"], runner=runner, platform="linux")
    assert code == 1


def test_uninstall_command(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(sys, "prefix", str(tmp_path / "tools" / "network-kit"))
    assert uninstall_command() == ["uv", "tool", "uninstall", "network-kit"]
    monkeypatch.setattr(sys, "prefix", str(tmp_path / "venv"))
    assert uninstall_command()[1:] == ["-m", "pip", "uninstall", "-y", "network-kit"]


# -- menu --


def test_menu_needs_a_terminal() -> None:
    code, out = run(["menu"], runner=FakeRunner(), platform="linux", prompt=None)
    assert code == 1
    assert out.startswith("The menu needs a terminal.")


def test_no_command_in_a_terminal_opens_the_menu() -> None:
    runner = FakeRunner()
    assert run([], runner=runner, platform="linux", prompt=Prompter("0")) == (0, "Exiting.")
    assert "network-kit: choose an option" in runner.output


def test_menu_lists_what_this_os_supports() -> None:
    linux, windows = FakeRunner(), FakeRunner()
    run(["menu"], runner=linux, platform="linux", prompt=Prompter(""))
    run(["menu"], runner=windows, platform="windows", prompt=Prompter("q"))
    assert "Install PXE" in linux.output
    assert "Install Python" in linux.output
    assert "Install PXE" not in windows.output
    assert "Install SSH" not in windows.output
    assert "Install Tailscale Stack" in windows.output


def test_menu_invalid_choice_then_exit() -> None:
    runner = FakeRunner()
    code, _ = run(["menu"], runner=runner, platform="linux", prompt=Prompter("42", "x", "0"))
    assert code == 0
    assert "Invalid option: 42" in runner.lines
    assert "Invalid option: x" in runner.lines


def test_menu_static_ip_on_linux() -> None:
    runner = FakeRunner()
    prompt = Prompter("1", "", "10.0.0.9/24", "10.0.0.1", "", "y", "0")
    code, _ = run(["menu"], runner=runner, platform="linux", prompt=prompt)
    assert code == 0
    assert [q for q, _ in prompt.asked][1:6] == [
        "Network interface [eth0]",
        "IP address with CIDR (e.g. 192.168.4.139/24) [192.168.4.139/24]",
        "Gateway IP [192.168.4.1]",
        "DNS servers (comma-separated) [8.8.8.8]",
        "Apply configuration immediately? [y/N]",
    ]
    assert "addresses: [10.0.0.9/24]" in runner.output
    assert "sudo netplan apply" in runner.commands
    assert "Dry run: nothing was changed." in runner.output


def test_menu_static_ip_on_windows_confirms_in_the_installer() -> None:
    runner = FakeRunner(dry_run=False, sudo=False, admin=True, captures={})
    check = (
        "powershell -NoProfile -NonInteractive -Command"
        " Get-NetAdapter -Name 'Ethernet' -ErrorAction Stop | Out-Null"
    )
    runner.captures[check] = (0, "")
    prompt = Prompter("1", "", "192.168.1.50/24", "192.168.1.1", "", "n", "0")
    run(["menu"], runner=runner, platform="windows", prompt=prompt)
    assert prompt.asked[5] == ("Set Ethernet to 192.168.1.50/24 via 192.168.1.1? [y/N]", False)
    assert runner.executed == []
    assert "install static-ip: Aborted: not confirmed" in runner.output


def test_menu_pxe() -> None:
    runner = FakeRunner(urls=[UBUNTU_URL])
    prompt = Prompter("2", "eth1", "", "", "", "0")
    run(["menu"], runner=runner, platform="linux", prompt=prompt)
    assert "interface=eth1\n" in runner.output
    assert "nfsroot=192.168.4.139:" in runner.output
    assert "dhcp-range=192.168.4.50,192.168.4.150,12h" in runner.output
    assert "clonezilla" not in runner.output


def test_menu_pxe_clone_next_to_a_router() -> None:
    runner = FakeRunner(urls=[UBUNTU_URL])
    prompt = Prompter("2", "eth1", "", "y", "y", "0")
    run(["menu"], runner=runner, platform="linux", prompt=prompt)
    assert "dhcp-range=192.168.4.139,proxy" in runner.output
    assert "Saved images: /srv/pxe-images" in runner.output


def test_menu_tailscale() -> None:
    runner = FakeRunner(programs=["tailscale", "tailscaled"])
    prompt = Prompter("3", "tskey-menu", "box", "y", "0")
    run(["menu"], runner=runner, platform="linux", prompt=prompt)
    assert prompt.asked[1] == ("Tailscale auth key (optional)", True)
    assert "sudo tailscale up --authkey 'file:<temporary file>' --hostname box" in runner.commands
    assert "tskey-menu" not in runner.output


def test_menu_tailscale_stack_and_others() -> None:
    runner = FakeRunner(
        programs=["docker", "tailscale"], captures={"tailscale ip -4": (0, "100.1.1.1")}
    )
    prompt = Prompter("4", "menu-pw", "5", "6", "7", "0")
    run(["menu"], runner=runner, platform="linux", prompt=prompt)
    assert prompt.asked[1] == ("Pi-hole admin password (blank = generate)", True)
    assert "menu-pw" not in runner.output
    assert "sudo nordvpn login --token '<token>'" in runner.commands
    assert "sudo ufw allow ssh" in runner.commands
    assert "sudo apt install -y python3 python3-pip python3-venv" in runner.commands


def test_menu_delete_ends_the_menu() -> None:
    runner = FakeRunner()
    code, out = run(["menu"], runner=runner, platform="windows", prompt=Prompter("5"))
    assert (code, out) == (0, "network-kit uninstalled.")


# -- main --


def test_main_prints_output(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["help"]) == 0
    assert "Usage: network-kit" in capsys.readouterr().out


def test_main_prints_errors_to_stderr(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["nope"]) == 1
    assert "Unknown command: nope" in capsys.readouterr().err


def test_main_ctrl_c(monkeypatch: pytest.MonkeyPatch) -> None:
    def interrupted(*_: object, **__: object) -> tuple[int, str]:
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "run", interrupted)
    assert main([]) == 130


def test_terminal_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("builtins.input", lambda _: " eth0 ")
    monkeypatch.setattr("getpass.getpass", lambda _: " secret ")
    assert cli.terminal_prompt("Interface", False) == "eth0"
    assert cli.terminal_prompt("Key", True) == "secret"

    def closed(_: str) -> str:
        raise EOFError

    monkeypatch.setattr("builtins.input", closed)
    assert cli.terminal_prompt("Interface", False) == ""
