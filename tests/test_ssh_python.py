from pathlib import Path, PurePosixPath

import pytest

from fakes import FakeRunner
from network_kit import UnsupportedPlatformError, install_python, install_ssh


def test_ssh_plan() -> None:
    runner = FakeRunner(captures={"hostname -I": (0, "192.168.4.20 172.17.0.1")})
    out = install_ssh(runner=runner, platform="linux")
    assert runner.commands == [
        "sudo apt update",
        "sudo apt install -y openssh-server",
        "sudo systemctl enable ssh",
        "sudo systemctl start ssh",
        "sudo systemctl status ssh --no-pager",
        "sudo ufw allow ssh",
    ]
    assert out.endswith("ssh tester@192.168.4.20")


def test_ssh_without_an_address() -> None:
    out = install_ssh(runner=FakeRunner(), platform="linux")
    assert out.endswith("ssh tester@<this machine's IP>")


def test_python_plan(home: Path) -> None:
    runner = FakeRunner()
    out = install_python(runner=runner, platform="linux")
    venv = home / "venv"
    assert runner.commands == [
        "sudo apt update",
        "sudo apt upgrade -y",
        "sudo apt install -y python3 python3-pip python3-venv",
        f"python3 -m venv {_q(venv)}",
        f"sudo chown -R tester:tester {_q(venv)}",
    ]
    assert (
        out == f"To activate the virtual environment, run:\nsource {venv.as_posix()}/bin/activate"
    )


def test_python_keeps_an_existing_venv() -> None:
    venv = PurePosixPath("/home/tester/venv")
    runner = FakeRunner(paths=[venv])
    install_python(runner=runner, platform="linux", venv=venv)
    assert "Virtual environment already exists at /home/tester/venv" in runner.lines
    assert not any("-m venv" in c for c in runner.commands)


@pytest.mark.parametrize("platform", ["macos", "windows"])
def test_linux_only(platform: str) -> None:
    with pytest.raises(UnsupportedPlatformError, match=f"ssh is not supported on {platform}"):
        install_ssh(runner=FakeRunner(), platform=platform)  # type: ignore[arg-type]
    with pytest.raises(UnsupportedPlatformError, match=f"python is not supported on {platform}"):
        install_python(runner=FakeRunner(), platform=platform)  # type: ignore[arg-type]


def _q(path: Path) -> str:
    import shlex

    return shlex.quote(str(path))
