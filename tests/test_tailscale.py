import pytest

from fakes import FAKE_SECRET_FILE, FakeRunner
from network_kit import InstallError, TailscaleOptions, install_tailscale
from network_kit.installers import tailscale_up_command
from network_kit.installers.tailscale import MACOS_TAILSCALE_CLI

KEY = "tskey-auth-k1234-SECRET"


def test_up_command() -> None:
    assert tailscale_up_command() == ["tailscale", "up"]
    assert tailscale_up_command("box") == ["tailscale", "up", "--hostname", "box"]


def test_linux_installs_with_the_official_script() -> None:
    runner = FakeRunner()
    out = install_tailscale(TailscaleOptions(), runner=runner, platform="linux")
    assert runner.commands == [
        "sudo apt-get update",
        "sudo apt-get install -y curl",
        "sh -c 'curl -fsSL https://tailscale.com/install.sh | sh'",
    ]
    assert out.startswith("Install complete. Run 'sudo tailscale up'")
    assert "re-run" not in out


def test_linux_already_installed() -> None:
    runner = FakeRunner(programs=["tailscale", "tailscaled"])
    install_tailscale(TailscaleOptions(), runner=runner, platform="linux")
    assert runner.commands == []
    assert "Tailscale already installed." in runner.lines


def test_linux_needs_both_programs_to_count_as_installed() -> None:
    runner = FakeRunner(programs=["tailscale"])
    install_tailscale(TailscaleOptions(), runner=runner, platform="linux")
    assert len(runner.commands) == 3


def test_flags_without_up_suggest_up() -> None:
    out = install_tailscale(TailscaleOptions(hostname="box"), runner=FakeRunner(), platform="linux")
    assert "re-run this command with --up" in out


def test_up_dry_run_never_shows_the_key() -> None:
    runner = FakeRunner(programs=["tailscale", "tailscaled"])
    out = install_tailscale(
        TailscaleOptions(authkey=KEY, hostname="box", up=True), runner=runner, platform="linux"
    )
    assert runner.commands == ["sudo tailscale up --authkey 'file:<temporary file>' --hostname box"]
    assert KEY not in runner.output
    assert runner.secrets == []  # nothing written in a dry run
    assert out == "tailscale up executed."


def test_up_passes_the_key_in_a_private_file() -> None:
    runner = FakeRunner(dry_run=False, programs=["tailscale", "tailscaled"])
    install_tailscale(TailscaleOptions(authkey=KEY, up=True), runner=runner, platform="linux")
    assert runner.secrets == [KEY]
    assert runner.executed == [f"sudo tailscale up --authkey file:{FAKE_SECRET_FILE.as_posix()}"]
    assert runner.removed == [FAKE_SECRET_FILE.as_posix()]
    assert all(KEY not in line for line in runner.executed + runner.lines)


def test_up_without_a_key() -> None:
    runner = FakeRunner(programs=["tailscale", "tailscaled"])
    install_tailscale(TailscaleOptions(up=True), runner=runner, platform="linux")
    assert runner.commands == ["sudo tailscale up"]


def test_macos_uses_homebrew() -> None:
    runner = FakeRunner(programs=["brew"])
    install_tailscale(TailscaleOptions(up=True, hostname="mac"), runner=runner, platform="macos")
    assert runner.commands == [
        "brew install --cask tailscale",
        f"{MACOS_TAILSCALE_CLI} up --hostname mac",
    ]


def test_macos_with_tailscale_on_the_path() -> None:
    runner = FakeRunner(programs=["brew", "tailscale"])
    install_tailscale(TailscaleOptions(up=True), runner=runner, platform="macos")
    assert runner.commands == ["tailscale up"]  # no sudo on macOS, as before


def test_macos_app_already_installed() -> None:
    runner = FakeRunner(paths=[MACOS_TAILSCALE_CLI])
    install_tailscale(TailscaleOptions(), runner=runner, platform="macos")
    assert runner.commands == []


def test_macos_needs_homebrew() -> None:
    with pytest.raises(InstallError, match="Homebrew is required"):
        install_tailscale(TailscaleOptions(), runner=FakeRunner(dry_run=False), platform="macos")


def test_macos_dry_run_without_homebrew_only_warns() -> None:
    runner = FakeRunner()
    install_tailscale(TailscaleOptions(), runner=runner, platform="macos")
    assert "Homebrew is required: https://brew.sh" in runner.lines
    assert runner.commands == ["brew install --cask tailscale"]


def test_windows_uses_winget() -> None:
    runner = FakeRunner(sudo=False, programs=["winget"])
    install_tailscale(TailscaleOptions(authkey=KEY, up=True), runner=runner, platform="windows")
    assert runner.commands == [
        "winget install --id Tailscale.Tailscale -e --accept-package-agreements"
        " --accept-source-agreements",
        "tailscale up --authkey 'file:<temporary file>'",
    ]


def test_windows_needs_winget() -> None:
    with pytest.raises(InstallError, match="winget is required"):
        install_tailscale(
            TailscaleOptions(), runner=FakeRunner(dry_run=False, sudo=False), platform="windows"
        )


def test_windows_dry_run_without_winget() -> None:
    runner = FakeRunner(sudo=False)
    out = install_tailscale(TailscaleOptions(), runner=runner, platform="windows")
    assert runner.lines[-1] == "+ (winget not found; it is required)"
    assert out.startswith("Install complete. Run 'tailscale up'")
