import re
from pathlib import PurePosixPath

import pytest

from fakes import FakeRunner
from network_kit import InstallError, PxeOptions, UnsupportedPlatformError, install_pxe
from network_kit.installers import render_dnsmasq_conf, render_exports, render_pxelinux_menu
from network_kit.installers.pxe import iso_name_on_page, served_name, wait_for_ip

UBUNTU_URL = "https://releases.ubuntu.com/24.04/ubuntu-24.04-live-server-amd64.iso"
RESOLVED = "systemctl is-active --quiet systemd-resolved"

# The two heredocs in the Bash pxe.sh, with its defaults.
BASH_DNSMASQ_RESOLVED = """\
# PXE-specific configuration - scoped to interface to avoid conflicts with systemd-resolved
# Using port=0 to disable DNS service (DHCP/TFTP-only mode) because systemd-resolved is active
interface=eth0
bind-dynamic
port=0
dhcp-range=192.168.4.50,192.168.4.150,12h
dhcp-boot=pxelinux.0
enable-tftp
tftp-root=/srv/tftp
dhcp-option=3,192.168.4.139
dhcp-option=6,8.8.8.8
"""

BASH_DNSMASQ_PLAIN = """\
# PXE-specific configuration - scoped to interface
interface=eth0
bind-dynamic
dhcp-range=192.168.4.50,192.168.4.150,12h
dhcp-boot=pxelinux.0
enable-tftp
tftp-root=/srv/tftp
dhcp-option=3,192.168.4.139
dhcp-option=6,8.8.8.8
"""

BASH_MENU = """\
DEFAULT ubuntu
PROMPT 0
TIMEOUT 50

LABEL ubuntu
  MENU LABEL Install ubuntu-lts
  KERNEL ubuntu-lts/vmlinuz
  INITRD ubuntu-lts/initrd
  APPEND root=/dev/nfs nfsroot=192.168.4.139:/srv/nfs/pxe/ubuntu-lts ip=dhcp rw
"""


def dnsmasq(dns_disabled: bool) -> str:
    d = PxeOptions()
    return render_dnsmasq_conf(
        interface=d.interface,
        dhcp_range_start=d.dhcp_range_start,
        dhcp_range_end=d.dhcp_range_end,
        tftp_root=d.tftp_root,
        gateway_ip=d.gateway_ip,
        dns_server=d.dns_server,
        dns_disabled=dns_disabled,
    )


def test_dnsmasq_conf_matches_the_bash_output() -> None:
    assert dnsmasq(True) == BASH_DNSMASQ_RESOLVED
    assert dnsmasq(False) == BASH_DNSMASQ_PLAIN


def test_pxelinux_menu_matches_the_bash_output() -> None:
    target = PurePosixPath("/srv/nfs/pxe/ubuntu-lts")
    assert render_pxelinux_menu("ubuntu-lts", "192.168.4.139", target) == BASH_MENU


def test_exports() -> None:
    assert render_exports(PurePosixPath("/srv/nfs/pxe/custom")) == (
        "/srv/nfs/pxe/custom *(ro,sync,no_subtree_check)\n"
    )


def test_served_name() -> None:
    assert served_name("ubuntu-lts-headless") == "ubuntu-lts"
    assert served_name("custom") == "custom"


def test_iso_name_on_page() -> None:
    page = '<a href="SHA256SUMS">x</a><a href="ubuntu-24.04.3-live-server-amd64.iso">iso</a>'
    assert iso_name_on_page(page) == "ubuntu-24.04.3-live-server-amd64.iso"
    assert iso_name_on_page("<html></html>") is None


def test_default_dry_run_plan() -> None:
    runner = FakeRunner(urls=[UBUNTU_URL], captures={RESOLVED: (0, "")})
    out = install_pxe(PxeOptions(), runner=runner, platform="linux")
    iso = "/var/tmp/ubuntu-24.04-live-server-amd64.iso"
    assert runner.commands == [
        "sudo apt-get update",
        "sudo apt-get install -y dnsmasq tftpd-hpa nfs-kernel-server syslinux-common rsync curl",
        "sudo mkdir -p /etc/dnsmasq.d",
        "sudo tee /etc/dnsmasq.d/pxe.conf <<'EOF'",
        "sudo mkdir -p /srv/tftp/pxelinux.cfg",
        "sudo mkdir -p /srv/nfs/pxe",
        "sudo mkdir -p /mnt/iso",
        "sudo mkdir -p /var/tmp",
        f"sudo curl -L --fail --connect-timeout 30 --max-time 3600 -o {iso} {UBUNTU_URL}",
        "sudo rm -rf /srv/nfs/pxe/ubuntu-lts",
        "sudo mkdir -p /srv/nfs/pxe/ubuntu-lts",
        f"sudo mount -o loop {iso} /mnt/iso",
        "sudo rsync -a /mnt/iso/ /srv/nfs/pxe/ubuntu-lts/",
        "sudo umount /mnt/iso",
        "sudo tee /srv/tftp/pxelinux.cfg/default <<'EOF'",
        "sudo mkdir -p /etc/exports.d",
        "sudo tee /etc/exports.d/pxe.exports <<'EOF'",
        "sudo exportfs -ra",
        "sudo systemctl enable --now dnsmasq",
        "sudo systemctl enable --now tftpd-hpa",
        "sudo systemctl enable --now nfs-kernel-server",
    ]
    assert f"+ sudo tee /etc/dnsmasq.d/pxe.conf <<'EOF'\n{BASH_DNSMASQ_RESOLVED}EOF" in runner.lines
    assert f"+ sudo tee /srv/tftp/pxelinux.cfg/default <<'EOF'\n{BASH_MENU}EOF" in runner.lines
    assert "Would wait for IP 192.168.4.139 to be configured on eth0 (up to 30s)" in runner.lines
    assert "systemd-resolved is active" in runner.output
    assert out.startswith("PXE setup complete. Serving: /srv/nfs/pxe/ubuntu-lts")
    assert runner.executed == []


def test_backs_up_dnsmasq_conf_and_copies_pxelinux() -> None:
    runner = FakeRunner(
        urls=[UBUNTU_URL],
        paths=["/etc/dnsmasq.conf", "/usr/lib/PXELINUX/pxelinux.0"],
    )
    install_pxe(PxeOptions(), runner=runner, platform="linux")
    assert "sudo cp -f /etc/dnsmasq.conf /etc/dnsmasq.conf.backup" in runner.commands
    assert "sudo cp -f /usr/lib/PXELINUX/pxelinux.0 /srv/tftp/" in runner.commands
    assert f"+ sudo tee /etc/dnsmasq.d/pxe.conf <<'EOF'\n{BASH_DNSMASQ_PLAIN}EOF" in runner.lines


def test_keeps_an_existing_image_without_force() -> None:
    runner = FakeRunner(paths=["/srv/nfs/pxe/ubuntu-lts"])
    install_pxe(PxeOptions(), runner=runner, platform="linux")
    assert "already exists at /srv/nfs/pxe/ubuntu-lts" in runner.output
    assert not any(c.startswith(("sudo rm", "sudo curl", "sudo mount")) for c in runner.commands)
    assert "sudo exportfs -ra" in runner.commands


def test_force_replaces_the_image_from_a_local_iso() -> None:
    runner = FakeRunner(paths=["/srv/nfs/pxe/custom", "/isos/my.iso"])
    options = PxeOptions(image="custom", custom_iso=PurePosixPath("/isos/my.iso"), force=True)
    install_pxe(options, runner=runner, platform="linux")
    assert "sudo rm -rf /srv/nfs/pxe/custom" in runner.commands
    assert "sudo mount -o loop /isos/my.iso /mnt/iso" in runner.commands
    assert not any(c.startswith("sudo curl") for c in runner.commands)
    assert "/srv/nfs/pxe/custom *(ro,sync,no_subtree_check)" in runner.output


def test_base_iso_for_the_ubuntu_image() -> None:
    runner = FakeRunner(paths=["/isos/ubuntu.iso"])
    install_pxe(
        PxeOptions(base_iso=PurePosixPath("/isos/ubuntu.iso")), runner=runner, platform="linux"
    )
    assert "sudo mount -o loop /isos/ubuntu.iso /mnt/iso" in runner.commands


def test_image_url_is_downloaded() -> None:
    runner = FakeRunner()
    url = "https://example.com/images/my.iso"
    install_pxe(PxeOptions(image="custom", image_url=url), runner=runner, platform="linux")
    assert (
        f"sudo curl -L --fail --connect-timeout 30 --max-time 3600 -o /var/tmp/my.iso {url}"
        in runner.commands
    )
    assert "sudo mount -o loop /var/tmp/my.iso /mnt/iso" in runner.commands


def test_falls_back_to_the_releases_page() -> None:
    page = "https://releases.ubuntu.com/24.04/"
    runner = FakeRunner(pages={page: '<a href="ubuntu-24.04.3-live-server-amd64.iso">'})
    install_pxe(PxeOptions(), runner=runner, platform="linux")
    assert any(c.endswith(f"{page}ubuntu-24.04.3-live-server-amd64.iso") for c in runner.commands)
    assert "/var/tmp/ubuntu-24.04.3-live-server-amd64.iso" in runner.output


def test_falls_back_to_cdimage() -> None:
    page = "https://cdimage.ubuntu.com/releases/22.04/release/"
    runner = FakeRunner(pages={page: '<a href="ubuntu-22.04.5-live-server-amd64.iso">'})
    install_pxe(PxeOptions(ubuntu_version="22.04"), runner=runner, platform="linux")
    assert any(c.endswith(f"{page}ubuntu-22.04.5-live-server-amd64.iso") for c in runner.commands)


def test_no_iso_found_stops_before_touching_the_image() -> None:
    runner = FakeRunner()
    with pytest.raises(
        InstallError, match=re.escape("Could not find Ubuntu 24.04 live-server ISO")
    ):
        install_pxe(PxeOptions(), runner=runner, platform="linux")
    assert not any("rm -rf" in c for c in runner.commands)


def test_missing_local_iso() -> None:
    runner = FakeRunner()
    options = PxeOptions(image="custom", custom_iso=PurePosixPath("/nope.iso"))
    with pytest.raises(InstallError, match=re.escape("ISO not found: /nope.iso")):
        install_pxe(options, runner=runner, platform="linux")


@pytest.mark.parametrize(
    ("options", "message"),
    [
        (PxeOptions(image="custom"), "must provide --custom-iso or --image-url"),
        (PxeOptions(static_ip="999.1.1.1"), "--static-ip is not an IPv4 address"),
        (PxeOptions(dhcp_range_end="x"), "--dhcp-end is not an IPv4 address"),
        (PxeOptions(interface="eth0\nport=53"), "not a valid interface name"),
    ],
)
def test_bad_options_change_nothing(options: PxeOptions, message: str) -> None:
    runner = FakeRunner()
    with pytest.raises(InstallError, match=message):
        install_pxe(options, runner=runner, platform="linux")
    assert runner.commands == []


@pytest.mark.parametrize("platform", ["macos", "windows"])
def test_linux_only(platform: str) -> None:
    with pytest.raises(UnsupportedPlatformError, match=f"pxe is not supported on {platform}"):
        install_pxe(PxeOptions(), runner=FakeRunner(), platform=platform)  # type: ignore[arg-type]


def test_custom_paths_and_network() -> None:
    runner = FakeRunner(paths=["/isos/a.iso"])
    options = PxeOptions(
        interface="enp1s0",
        static_ip="10.0.0.2",
        image="custom",
        custom_iso=PurePosixPath("/isos/a.iso"),
        dhcp_range_start="10.0.0.100",
        dhcp_range_end="10.0.0.200",
        gateway_ip="10.0.0.1",
        dns_server="1.1.1.1",
        tftp_root=PurePosixPath("/tftp"),
        nfs_root=PurePosixPath("/nfs"),
        exports_file=PurePosixPath("/etc/exports"),
    )
    install_pxe(options, runner=runner, platform="linux")
    assert "dhcp-range=10.0.0.100,10.0.0.200,12h\n" in runner.output
    assert "tftp-root=/tftp\n" in runner.output
    assert "APPEND root=/dev/nfs nfsroot=10.0.0.2:/nfs/custom ip=dhcp rw" in runner.output
    assert "sudo tee /etc/exports <<'EOF'" in runner.commands


def test_real_run_executes_the_same_plan() -> None:
    inet = "    inet 192.168.4.139/24 brd 192.168.4.255 scope global eth0"
    runner = FakeRunner(
        dry_run=False,
        urls=[UBUNTU_URL],
        captures={"ip addr show eth0": (0, inet)},
    )
    install_pxe(PxeOptions(), runner=runner, platform="linux")
    assert runner.executed[-1] == "sudo systemctl enable --now nfs-kernel-server"
    assert runner.stdin["sudo tee /srv/tftp/pxelinux.cfg/default"] == BASH_MENU
    assert "IP 192.168.4.139 is now active on eth0" in runner.output


def test_wait_for_ip_gives_up() -> None:
    runner = FakeRunner(
        dry_run=False, captures={"ip addr show eth0": (0, "inet 192.168.4.1390/24")}
    )
    sleeps: list[float] = []
    assert not wait_for_ip("192.168.4.139", "eth0", runner=runner, max_wait=3, sleep=sleeps.append)
    assert sleeps == [1, 1, 1]
    assert "not detected on eth0 after 3s" in runner.output
