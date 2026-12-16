import shlex
from pathlib import Path, PurePosixPath

import pytest

from fakes import FakeRunner
from network_kit import InstallError, TailscaleStackOptions, install_tailscale_stack
from network_kit.installers import default_stack_dir, render_env, stack_files
from network_kit.installers.tailscale_stack import generate_password, stack_source

PASSWORD = "hunter2-S3cret"
TS_IP = "100.101.102.103"
LINUX_READY = {"programs": ["docker", "tailscale"], "captures": {"tailscale ip -4": (0, TS_IP)}}


def linux_runner(**overrides: object) -> FakeRunner:
    values: dict[str, object] = dict(LINUX_READY)
    values.update(overrides)
    return FakeRunner(**values)  # type: ignore[arg-type]


def test_stack_files_are_packaged() -> None:
    stack = stack_files()
    for name in ["docker-compose.yml", "Caddyfile", ".env.example", "README.md", ".gitignore"]:
        assert (stack / name).is_file(), name
    for name in ["caddy.md", "how-it-runs.md", "pihole.md", "security.md"]:
        assert (stack / "docs" / name).is_file(), name
    with stack_source() as path:
        assert (path / "docker-compose.yml").is_file()


def test_secrets_stay_out_of_the_package() -> None:
    stack = stack_files()
    assert not (stack / ".env").is_file()
    ignored = (stack / ".gitignore").read_text(encoding="utf-8").split()
    assert {".env", "etc-pihole/", "caddy-root.crt"} <= set(ignored)


def test_render_env_matches_the_old_sed() -> None:
    example = (stack_files() / ".env.example").read_text(encoding="utf-8")
    env = render_env(example, password=PASSWORD, tailscale_ip=TS_IP)
    expected = []
    for line in example.splitlines():
        if line.startswith("PIHOLE_PASSWORD="):
            line = f"PIHOLE_PASSWORD={PASSWORD}"
        elif line.startswith("TAILSCALE_IP="):
            line = f"TAILSCALE_IP={TS_IP}"
        expected.append(line)
    assert env.splitlines() == expected
    assert env.endswith("\n")


def test_render_env_keeps_special_characters() -> None:
    env = render_env("PIHOLE_PASSWORD=x\n", password=r"a|b&c\1", tailscale_ip=TS_IP)
    assert env == "PIHOLE_PASSWORD=a|b&c\\1\n"


def test_render_env_rejects_line_breaks() -> None:
    with pytest.raises(InstallError, match="line break"):
        render_env("PIHOLE_PASSWORD=x\n", password="a\nTAILSCALE_IP=evil", tailscale_ip=TS_IP)


def test_generated_passwords() -> None:
    first, second = generate_password(), generate_password()
    assert len(first) == 24
    assert first.isalnum()
    assert first != second


def test_default_dirs(home: Path) -> None:
    assert default_stack_dir("linux") == PurePosixPath("/opt/tailscale-stack")
    assert default_stack_dir("macos") == home / "tailscale-stack"
    assert default_stack_dir("windows") == home / "tailscale-stack"


def test_linux_dry_run_plan() -> None:
    runner = linux_runner()
    out = install_tailscale_stack(
        TailscaleStackOptions(password=PASSWORD), runner=runner, platform="linux"
    )
    commands = runner.commands
    assert commands[0] == "sudo mkdir -p /opt/tailscale-stack"
    assert commands[1].startswith("sudo cp -r ")
    assert commands[1].endswith(" /opt/tailscale-stack/")
    assert "tailscale-stack/." in commands[1]
    assert commands[2:] == [
        "sudo tee /opt/tailscale-stack/.env <<'EOF'",
        "sudo chmod 600 /opt/tailscale-stack/.env",
        "cd /opt/tailscale-stack && sudo docker compose up -d",
    ]
    assert "PIHOLE_PASSWORD=****" in runner.output
    assert f"TAILSCALE_IP={TS_IP}" in runner.output
    assert PASSWORD not in runner.output + out
    assert out.splitlines() == [
        "Done. Install /opt/tailscale-stack/caddy-root.crt on devices (see README section 5):",
        "  docker cp caddy:/data/caddy/pki/authorities/local/root.crt"
        " /opt/tailscale-stack/caddy-root.crt",
    ]


def test_generated_password_is_never_shown() -> None:
    runner = linux_runner(dry_run=False)
    out = install_tailscale_stack(TailscaleStackOptions(), runner=runner, platform="linux")
    env = runner.stdin["sudo tee /opt/tailscale-stack/.env"]
    password = next(
        line.split("=", 1)[1] for line in env.splitlines() if line.startswith("PIHOLE_PASSWORD=")
    )
    assert len(password) == 24
    assert password not in runner.output + out
    assert "PIHOLE_PASSWORD in that file" in runner.output


def test_existing_env_is_kept() -> None:
    runner = linux_runner(paths=["/opt/tailscale-stack/.env"])
    install_tailscale_stack(TailscaleStackOptions(), runner=runner, platform="linux")
    assert "Keeping existing /opt/tailscale-stack/.env" in runner.lines
    assert not any(".env" in c for c in runner.commands)


def test_linux_installs_docker_when_missing() -> None:
    runner = linux_runner(programs=["tailscale"])
    install_tailscale_stack(TailscaleStackOptions(), runner=runner, platform="linux")
    assert runner.commands[:2] == [
        "sudo apt-get update",
        "sudo apt-get install -y docker.io docker-compose-v2",
    ]


def test_linux_docker_falls_back_to_the_compose_plugin() -> None:
    runner = linux_runner(
        dry_run=False,
        programs=["tailscale"],
        fail=["sudo apt-get install -y docker.io docker-compose-v2"],
    )
    install_tailscale_stack(TailscaleStackOptions(), runner=runner, platform="linux")
    assert runner.executed[:3] == [
        "sudo apt-get update",
        "sudo apt-get install -y docker.io docker-compose-v2",
        "sudo apt-get install -y docker.io docker-compose-plugin",
    ]


def test_linux_needs_tailscale() -> None:
    runner = FakeRunner(programs=["docker"])
    with pytest.raises(InstallError, match="network-kit install tailscale --up"):
        install_tailscale_stack(TailscaleStackOptions(), runner=runner, platform="linux")


def test_tailscale_must_be_connected() -> None:
    runner = FakeRunner(dry_run=False, programs=["docker", "tailscale"])
    with pytest.raises(InstallError, match="not connected"):
        install_tailscale_stack(TailscaleStackOptions(), runner=runner, platform="linux")
    assert runner.executed == []


def test_dry_run_without_a_connection_uses_a_placeholder_ip() -> None:
    runner = FakeRunner(programs=["docker", "tailscale"])
    install_tailscale_stack(TailscaleStackOptions(), runner=runner, platform="linux")
    assert "TAILSCALE_IP=100.x.x.x" in runner.output


def test_custom_dir() -> None:
    runner = linux_runner()
    install_tailscale_stack(
        TailscaleStackOptions(directory=PurePosixPath("/srv/stack")),
        runner=runner,
        platform="linux",
    )
    assert runner.commands[-1] == "cd /srv/stack && sudo docker compose up -d"


def test_uninstall() -> None:
    runner = linux_runner(paths=["/opt/tailscale-stack"])
    out = install_tailscale_stack(
        TailscaleStackOptions(uninstall=True), runner=runner, platform="linux"
    )
    assert runner.commands == ["cd /opt/tailscale-stack && sudo docker compose down"]
    assert out.startswith("Stack stopped.")


def test_uninstall_when_nothing_is_installed() -> None:
    runner = linux_runner()
    out = install_tailscale_stack(
        TailscaleStackOptions(uninstall=True), runner=runner, platform="linux"
    )
    assert out == "Nothing installed at /opt/tailscale-stack"
    assert runner.commands == []


def test_macos(home: Path) -> None:
    runner = FakeRunner(
        programs=["docker"],
        captures={"/Applications/Tailscale.app/Contents/MacOS/Tailscale ip -4": (0, TS_IP)},
    )
    out = install_tailscale_stack(TailscaleStackOptions(), runner=runner, platform="macos")
    target = home / "tailscale-stack"
    assert runner.commands[0] == f"mkdir -p {shlex.quote(str(target))}"
    assert runner.commands[-1].endswith("&& docker compose up -d")
    assert "sudo" not in "".join(runner.commands)
    assert "security add-trusted-cert" in out
    assert f"TAILSCALE_IP={TS_IP}" in runner.output


def test_macos_needs_docker() -> None:
    with pytest.raises(InstallError, match="brew install --cask docker"):
        install_tailscale_stack(TailscaleStackOptions(), runner=FakeRunner(), platform="macos")


def test_windows(home: Path) -> None:
    runner = FakeRunner(
        sudo=False,
        programs=["docker", "tailscale"],
        captures={"tailscale ip -4": (0, f"{TS_IP}\n")},
    )
    out = install_tailscale_stack(
        TailscaleStackOptions(password=PASSWORD), runner=runner, platform="windows"
    )
    assert not any(c.startswith("chmod") for c in runner.commands)
    assert "Import-Certificate" in out
    assert PASSWORD not in runner.output


@pytest.mark.parametrize(
    ("programs", "message"),
    [(["tailscale"], "Docker Desktop"), (["docker"], "Install Tailscale first")],
)
def test_windows_prerequisites(programs: list[str], message: str) -> None:
    with pytest.raises(InstallError, match=message):
        install_tailscale_stack(
            TailscaleStackOptions(), runner=FakeRunner(programs=programs), platform="windows"
        )


def test_real_copy_and_env_on_windows_style_runner(tmp_path: Path) -> None:
    runner = FakeRunner(
        dry_run=False,
        sudo=False,
        programs=["docker", "tailscale"],
        captures={"tailscale ip -4": (0, TS_IP)},
    )
    target = tmp_path / "stack"
    install_tailscale_stack(
        TailscaleStackOptions(directory=target, password=PASSWORD),
        runner=runner,
        platform="windows",
    )
    assert runner.executed[:2] == [f"mkdir -p {target.as_posix()}", f"copytree {target.as_posix()}"]
    env = runner.written[(target / ".env").as_posix()]
    assert f"PIHOLE_PASSWORD={PASSWORD}\n" in env
    assert runner.executed[-1] == "docker compose up -d"
