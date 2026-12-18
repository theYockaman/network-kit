import os
import subprocess
import sys
from pathlib import Path, PurePosixPath

import pytest

from network_kit import CommandError, Runner
from network_kit.runner import DRY_RUN_SECRET_FILE, default_sudo, mask


def make(**kwargs: bool) -> tuple[Runner, list[str]]:
    lines: list[str] = []
    return Runner(echo=lines.append, **kwargs), lines


def py(code: str) -> list[str]:
    return [sys.executable, "-c", code]


def test_dry_run_echoes_and_does_not_run(tmp_path: Path) -> None:
    runner, lines = make(dry_run=True)
    marker = tmp_path / "made"
    runner.run(py(f"open({str(marker)!r}, 'w')"))
    assert not marker.exists()
    assert lines[0].startswith("+ ")


def test_runs_commands(tmp_path: Path) -> None:
    runner, lines = make()
    marker = tmp_path / "made"
    runner.run(py(f"open({str(marker)!r}, 'w')"))
    assert marker.exists()
    assert len(lines) == 1


def test_raises_on_failure() -> None:
    runner, _ = make()
    with pytest.raises(CommandError, match="exit code 3") as info:
        runner.run(py("raise SystemExit(3)"))
    assert info.value.returncode == 3


def test_sends_stdin_and_runs_in_a_folder(tmp_path: Path) -> None:
    runner, lines = make()
    runner.run(py("import sys; open('out', 'w').write(sys.stdin.read())"), stdin="hi", cwd=tmp_path)
    assert (tmp_path / "out").read_text() == "hi"
    assert lines[0].startswith("+ cd ")
    assert " && " in lines[0]


def test_quiet_discards_stdout(capfd: pytest.CaptureFixture[str]) -> None:
    runner, _ = make()
    runner.run(py("print('noise')"), quiet=True)
    assert "noise" not in capfd.readouterr().out


def test_masks_secrets() -> None:
    runner, lines = make(dry_run=True)
    runner.run(["tool", "--token", "s3cret"], secrets=["s3cret", ""])
    assert lines == ["+ tool --token ****"]


def test_mask() -> None:
    assert mask("a s3cret b s3cret", ["s3cret"]) == "a **** b ****"
    assert mask("nothing", [""]) == "nothing"


@pytest.mark.parametrize(
    ("sudo", "asked", "expected"),
    [
        (True, True, "+ sudo netplan apply"),
        (True, False, "+ netplan apply"),
        (False, True, "+ netplan apply"),
    ],
)
def test_sudo_prefix(sudo: bool, asked: bool, expected: str) -> None:
    runner, lines = make(dry_run=True, sudo=sudo)
    runner.run(["netplan", "apply"], sudo=asked)
    assert lines == [expected]


def test_posix_paths_keep_their_slashes() -> None:
    runner, lines = make(dry_run=True)
    runner.run(["cat", PurePosixPath("/etc/netplan/a.yaml")])
    assert lines == ["+ cat /etc/netplan/a.yaml"]


def test_write_dry_run_shows_the_content_masked(tmp_path: Path) -> None:
    runner, lines = make(dry_run=True)
    target = tmp_path / "f.env"
    runner.write(target, "A=1\nPW=hunter2\n", mode=0o600, secrets=["hunter2"])
    assert not target.exists()
    assert lines[0].splitlines()[1:] == ["A=1", "PW=****", "EOF"]
    assert lines[0].startswith("+ cat > ")
    assert lines[1].startswith("+ chmod 600 ")


def test_write_with_sudo_uses_tee() -> None:
    runner, lines = make(dry_run=True, sudo=True)
    runner.write(PurePosixPath("/etc/x.conf"), "x=1\n", sudo=True, mode=0o644)
    assert lines == ["+ sudo tee /etc/x.conf <<'EOF'\nx=1\nEOF", "+ sudo chmod 644 /etc/x.conf"]


def test_write_writes(tmp_path: Path) -> None:
    runner, _ = make()
    target = tmp_path / "f.txt"
    runner.write(target, "one\ntwo\n", mode=0o600)
    assert target.read_bytes() == b"one\ntwo\n"
    if os.name != "nt":
        assert target.stat().st_mode & 0o777 == 0o600


def test_write_with_sudo_runs_tee(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[list[str], str | None]] = []

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append((args, kwargs.get("input")))  # type: ignore[arg-type]
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    runner, _ = make(sudo=True)
    runner.write(PurePosixPath("/etc/x.conf"), "x=1\n", sudo=True)
    assert calls == [(["sudo", "tee", "/etc/x.conf"], "x=1\n")]


def test_write_with_sudo_reports_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(subprocess, "run", lambda args, **_: subprocess.CompletedProcess(args, 4))
    runner, _ = make(sudo=True)
    with pytest.raises(CommandError, match="exit code 4"):
        runner.write(PurePosixPath("/etc/x.conf"), "x", sudo=True)


def test_mkdir_and_copy_tree(tmp_path: Path) -> None:
    src = tmp_path / "src"
    (src / "docs").mkdir(parents=True)
    (src / "docs" / "a.md").write_text("a")
    dest = tmp_path / "out" / "dest"
    runner, lines = make()
    runner.mkdir(dest)
    runner.copy_tree(src, dest)
    assert (dest / "docs" / "a.md").read_text() == "a"
    assert lines[0].startswith("+ mkdir -p ")
    assert lines[1].startswith("+ cp -r ")


def test_mkdir_and_copy_tree_dry_run(tmp_path: Path) -> None:
    runner, lines = make(dry_run=True)
    runner.mkdir(tmp_path / "new")
    runner.copy_tree(tmp_path, tmp_path / "new")
    assert not (tmp_path / "new").exists()
    assert len(lines) == 2


def test_root_file_operations_use_commands() -> None:
    runner, lines = make(dry_run=True, sudo=True)
    runner.mkdir(PurePosixPath("/opt/x"), sudo=True)
    runner.copy_tree(PurePosixPath("/src"), PurePosixPath("/opt/x"), sudo=True)
    runner.chmod(PurePosixPath("/opt/x/.env"), 0o600, sudo=True)
    assert lines == [
        "+ sudo mkdir -p /opt/x",
        "+ sudo cp -r /src/. /opt/x/",
        "+ sudo chmod 600 /opt/x/.env",
    ]


def test_powershell_echo_and_dry_run() -> None:
    runner, lines = make(dry_run=True)
    runner.powershell("Get-Thing\nSet-Thing")
    assert lines == [
        "+ powershell -NoProfile -NonInteractive -Command {\n    Get-Thing\n    Set-Thing\n}"
    ]


def test_powershell_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[list[str]] = []

    def fake_run(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        seen.append(args)
        return subprocess.CompletedProcess(args, 1)

    monkeypatch.setattr(subprocess, "run", fake_run)
    runner, _ = make()
    with pytest.raises(CommandError):
        runner.powershell("Get-Thing")
    assert seen == [["powershell", "-NoProfile", "-NonInteractive", "-Command", "Get-Thing"]]


def test_secret_file_dry_run() -> None:
    runner, _ = make(dry_run=True)
    with runner.secret_file("k") as path:
        assert path == DRY_RUN_SECRET_FILE


def test_secret_file_is_private_and_removed() -> None:
    runner, _ = make()
    with runner.secret_file("tskey-abc") as path:
        assert path.read_text() == "tskey-abc"
        if os.name != "nt":
            assert path.stat().st_mode & 0o777 == 0o600
    assert not path.exists()


def test_capture_runs_even_in_a_dry_run() -> None:
    runner, lines = make(dry_run=True)
    assert runner.capture(py("print(' hi ')")) == (0, "hi")
    assert lines == []


def test_capture_missing_program(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(*_: object, **__: object) -> None:
        raise FileNotFoundError

    monkeypatch.setattr(subprocess, "run", missing)
    runner, _ = make()
    assert runner.capture(["no-such-program"]) == (127, "")


def test_capture_skips_sudo_in_a_dry_run(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[list[str]] = []

    def fake_run(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        seen.append(args)
        return subprocess.CompletedProcess(args, 0, stdout="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    Runner(dry_run=True, sudo=True).capture(["nordvpn", "account"], sudo=True)
    Runner(sudo=True).capture(["nordvpn", "account"], sudo=True)
    assert seen == [["nordvpn", "account"], ["sudo", "nordvpn", "account"]]


def test_filesystem_probes(tmp_path: Path) -> None:
    (tmp_path / "b.yaml").write_text("")
    (tmp_path / "a.yaml").write_text("")
    (tmp_path / "c.txt").write_text("")
    runner = Runner()
    assert runner.exists(tmp_path / "a.yaml")
    assert not runner.exists(tmp_path / "nope")
    assert [p.name for p in runner.glob(tmp_path, "*.yaml")] == ["a.yaml", "b.yaml"]
    assert runner.which("definitely-not-a-program-xyz") is None
    assert isinstance(runner.is_admin(), bool)


def test_http_probes_fail_cleanly() -> None:
    runner = Runner()
    assert not runner.url_exists("not a url")
    assert runner.fetch_text("not a url") is None


def test_default_sudo() -> None:
    if sys.platform == "win32":
        assert default_sudo() is False
    else:
        assert default_sudo() == (os.geteuid() != 0)
