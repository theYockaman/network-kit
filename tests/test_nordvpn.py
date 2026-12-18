import pytest

from fakes import FakeRunner
from network_kit import InstallError, NordVpnOptions, install_nordvpn

TOKEN = "e9f2abc-nord-token"


def test_linux_dry_run_plan() -> None:
    runner = FakeRunner()
    out = install_nordvpn(NordVpnOptions(token=TOKEN), runner=runner, platform="linux")
    assert runner.commands == [
        "sudo apt update",
        "sudo apt upgrade -y",
        "sudo apt install -y wget curl gnupg lsb-release",
        "sudo wget -qO /etc/apt/trusted.gpg.d/nordvpn.asc"
        " https://repo.nordvpn.com/gpg/nordvpn_public.asc",
        "sudo tee /etc/apt/sources.list.d/nordvpn.list <<'EOF'",
        "sudo apt update",
        "sudo apt install -y nordvpn",
        "sudo nordvpn login --token ****",
        "sudo nordvpn set autoconnect on",
        "sudo nordvpn set meshnet on",
        "sudo nordvpn status",
    ]
    assert (
        "+ sudo tee /etc/apt/sources.list.d/nordvpn.list <<'EOF'\n"
        "deb https://repo.nordvpn.com/deb/nordvpn/debian stable main\nEOF"
    ) in runner.lines
    assert TOKEN not in runner.output
    assert out == "NordVPN installation and setup complete."


def test_existing_repo_and_login_are_kept() -> None:
    runner = FakeRunner(
        paths=["/etc/apt/trusted.gpg.d/nordvpn.asc", "/etc/apt/sources.list.d/nordvpn.list"],
        captures={"nordvpn account": (0, "Account Information:\nLogged in as x")},
    )
    install_nordvpn(NordVpnOptions(token=TOKEN), runner=runner, platform="linux")
    assert not any("wget -qO" in c or "nordvpn.list" in c for c in runner.commands)
    assert not any("login" in c for c in runner.commands)


def test_real_run_masks_the_token_in_output() -> None:
    runner = FakeRunner(dry_run=False)
    install_nordvpn(NordVpnOptions(token=TOKEN), runner=runner, platform="linux")
    # The nordvpn CLI only takes the token as an argument, so it is on that command line...
    assert f"sudo nordvpn login --token {TOKEN}" in runner.executed
    # ...but never in what is shown.
    assert TOKEN not in runner.output


def test_linux_needs_a_token() -> None:
    runner = FakeRunner(dry_run=False)
    with pytest.raises(InstallError, match="No NordVPN token provided"):
        install_nordvpn(NordVpnOptions(), runner=runner, platform="linux")
    assert runner.executed == []


def test_dry_run_without_a_token_shows_a_placeholder() -> None:
    runner = FakeRunner()
    install_nordvpn(NordVpnOptions(), runner=runner, platform="linux")
    assert "sudo nordvpn login --token '<token>'" in runner.commands


def test_macos() -> None:
    runner = FakeRunner(programs=["brew"])
    out = install_nordvpn(NordVpnOptions(token=TOKEN), runner=runner, platform="macos")
    assert runner.commands == ["brew install --cask nordvpn"]
    assert out == "Open the NordVPN app to log in."


def test_windows() -> None:
    runner = FakeRunner(sudo=False, programs=["winget"])
    install_nordvpn(NordVpnOptions(), runner=runner, platform="windows")
    assert runner.commands == [
        "winget install --id NordSecurity.NordVPN -e --accept-package-agreements"
        " --accept-source-agreements"
    ]
