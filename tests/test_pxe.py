import re
from pathlib import PurePosixPath

import pytest

from fakes import FakeRunner
from network_kit import InstallError, PxeOptions, UnsupportedPlatformError, install_pxe
from network_kit.installers import (
    boot_entries,
    render_dnsmasq_conf,
    render_exports,
    render_grub_cfg,
    render_images_export,
    render_pxelinux_cfg,
    render_pxelinux_menu,
)
from network_kit.installers.pxe import iso_name_on_page, served_name, wait_for_ip

UBUNTU_URL = "https://releases.ubuntu.com/24.04/ubuntu-24.04-live-server-amd64.iso"
RESOLVED = "systemctl is-active --quiet systemd-resolved"

# What the Bash pxe.sh wrote, with its defaults, plus the UEFI boot loader.
DNSMASQ_RESOLVED = """\
# PXE-specific configuration - scoped to interface to avoid conflicts with systemd-resolved
# Using port=0 to disable DNS service (DHCP/TFTP-only mode) because systemd-resolved is active
interface=eth0
bind-dynamic
port=0
dhcp-range=192.168.4.50,192.168.4.150,12h
dhcp-boot=pxelinux.0
dhcp-match=set:efi64,option:client-arch,7
dhcp-match=set:efi64,option:client-arch,9
dhcp-boot=tag:efi64,bootx64.efi
enable-tftp
tftp-root=/srv/tftp
dhcp-option=3,192.168.4.139
dhcp-option=6,8.8.8.8
"""

DNSMASQ_PLAIN = """\
# PXE-specific configuration - scoped to interface
interface=eth0
bind-dynamic
dhcp-range=192.168.4.50,192.168.4.150,12h
dhcp-boot=pxelinux.0
dhcp-match=set:efi64,option:client-arch,7
dhcp-match=set:efi64,option:client-arch,9
dhcp-boot=tag:efi64,bootx64.efi
enable-tftp
tftp-root=/srv/tftp
dhcp-option=3,192.168.4.139
dhcp-option=6,8.8.8.8
"""

MENU = """\
UI menu.c32
PROMPT 0
TIMEOUT 50
MENU TITLE Network boot

LABEL install
  MENU LABEL Install ubuntu-lts
  MENU DEFAULT
  KERNEL ubuntu-lts/vmlinuz
  INITRD ubuntu-lts/initrd
  APPEND boot=casper netboot=nfs nfsroot=192.168.4.139:/srv/nfs/pxe/ubuntu-lts ip=dhcp
"""

GRUB = """\
set default=0
set timeout=5

menuentry "Install ubuntu-lts" --id install {
  linux /ubuntu-lts/vmlinuz boot=casper netboot=nfs nfsroot=192.168.4.139:/srv/nfs/pxe/ubuntu-lts ip=dhcp
  initrd /ubuntu-lts/initrd
}
"""  # noqa: E501

UBUNTU = "/srv/nfs/pxe/ubuntu-lts"
SERVED_UBUNTU = [UBUNTU, f"{UBUNTU}/casper/vmlinuz", f"{UBUNTU}/casper/initrd"]
CLONEZILLA = "/srv/nfs/pxe/clonezilla"
SERVED_CLONEZILLA = [CLONEZILLA, f"{CLONEZILLA}/live/vmlinuz", f"{CLONEZILLA}/live/initrd.img"]
EFI = "/var/tmp/network-kit-pxe-efi"

BOOT_LOADER_COMMANDS = [
    "sudo install -D -m 644 /usr/lib/PXELINUX/pxelinux.0 /srv/tftp/pxelinux.0",
    *(
        f"sudo install -D -m 644 /usr/lib/syslinux/modules/bios/{module} /srv/tftp/{module}"
        for module in ("ldlinux.c32", "libutil.c32", "menu.c32")
    ),
    f"sudo rm -rf {EFI}",
    f"sudo mkdir -p {EFI}",
    f"cd {EFI} && sudo apt-get download shim-signed grub-efi-amd64-signed",
    f"cd {EFI} && sudo sh -c 'for deb in *.deb; do dpkg-deb -x \"$deb\" . || exit 1; done'",
    f"sudo install -D -m 644 {EFI}/usr/lib/shim/shimx64.efi.signed.latest /srv/tftp/bootx64.efi",
    f"sudo install -D -m 644 {EFI}/usr/lib/grub/x86_64-efi-signed/grubnetx64.efi.signed"
    " /srv/tftp/grubx64.efi",
    f"sudo rm -rf {EFI}",
]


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


def test_dnsmasq_conf() -> None:
    assert dnsmasq(True) == DNSMASQ_RESOLVED
    assert dnsmasq(False) == DNSMASQ_PLAIN


def test_menus_for_one_image() -> None:
    target = PurePosixPath("/srv/nfs/pxe/ubuntu-lts")
    assert render_pxelinux_menu("ubuntu-lts", "192.168.4.139", target) == MENU
    assert render_pxelinux_cfg(boot_entries(PxeOptions()), timeout=5) == MENU
    assert render_grub_cfg(boot_entries(PxeOptions()), timeout=5) == GRUB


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
        "sudo apt-get install -y dnsmasq nfs-kernel-server pxelinux syslinux-common rsync curl",
        "sudo mkdir -p /etc/dnsmasq.d",
        "sudo tee /etc/dnsmasq.d/pxe.conf <<'EOF'",
        "sudo mkdir -p /srv/tftp/pxelinux.cfg",
        "sudo mkdir -p /srv/nfs/pxe",
        "sudo mkdir -p /mnt/iso",
        *BOOT_LOADER_COMMANDS,
        "sudo mkdir -p /var/tmp",
        f"sudo curl -L --fail --connect-timeout 30 --max-time 3600 -o {iso} {UBUNTU_URL}",
        f"sudo mount -o loop {iso} /mnt/iso",
        "sudo rm -rf /srv/nfs/pxe/ubuntu-lts",
        "sudo mkdir -p /srv/nfs/pxe/ubuntu-lts",
        "sudo rsync -a /mnt/iso/ /srv/nfs/pxe/ubuntu-lts/",
        "sudo umount /mnt/iso",
        f"sudo install -D -m 644 {UBUNTU}/casper/vmlinuz /srv/tftp/ubuntu-lts/vmlinuz",
        f"sudo install -D -m 644 {UBUNTU}/casper/initrd /srv/tftp/ubuntu-lts/initrd",
        "sudo tee /srv/tftp/pxelinux.cfg/default <<'EOF'",
        "sudo mkdir -p /srv/tftp/grub",
        "sudo tee /srv/tftp/grub/grub.cfg <<'EOF'",
        "sudo mkdir -p /etc/exports.d",
        "sudo tee /etc/exports.d/pxe.exports <<'EOF'",
        "sudo exportfs -ra",
        "sudo systemctl enable dnsmasq nfs-kernel-server",
        "sudo systemctl restart dnsmasq",
        "sudo systemctl start nfs-kernel-server",
    ]
    assert f"+ sudo tee /etc/dnsmasq.d/pxe.conf <<'EOF'\n{DNSMASQ_RESOLVED}EOF" in runner.lines
    assert f"+ sudo tee /srv/tftp/pxelinux.cfg/default <<'EOF'\n{MENU}EOF" in runner.lines
    assert f"+ sudo tee /srv/tftp/grub/grub.cfg <<'EOF'\n{GRUB}EOF" in runner.lines
    assert "Would wait for IP 192.168.4.139 to be configured on eth0 (up to 30s)" in runner.lines
    assert "systemd-resolved is active" in runner.output
    assert out.startswith("PXE setup complete. Serving: /srv/nfs/pxe/ubuntu-lts")
    assert runner.executed == []


def test_backs_up_dnsmasq_conf() -> None:
    runner = FakeRunner(
        urls=[UBUNTU_URL],
        paths=["/etc/dnsmasq.conf"],
    )
    install_pxe(PxeOptions(), runner=runner, platform="linux")
    assert "sudo cp -f /etc/dnsmasq.conf /etc/dnsmasq.conf.backup" in runner.commands
    assert f"+ sudo tee /etc/dnsmasq.d/pxe.conf <<'EOF'\n{DNSMASQ_PLAIN}EOF" in runner.lines


def test_keeps_an_existing_image_without_force() -> None:
    runner = FakeRunner(paths=SERVED_UBUNTU)
    install_pxe(PxeOptions(), runner=runner, platform="linux")
    assert "already exists at /srv/nfs/pxe/ubuntu-lts" in runner.output
    assert f"sudo rm -rf {UBUNTU}" not in runner.commands
    assert not any(c.startswith(("sudo curl", "sudo mount")) for c in runner.commands)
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
    assert f"sudo rm -rf {UBUNTU}" not in runner.commands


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
    assert "APPEND boot=casper netboot=nfs nfsroot=10.0.0.2:/nfs/custom ip=dhcp" in runner.output
    assert "sudo tee /etc/exports <<'EOF'" in runner.commands


def test_real_run_executes_the_same_plan() -> None:
    inet = "    inet 192.168.4.139/24 brd 192.168.4.255 scope global eth0"
    runner = FakeRunner(
        dry_run=False,
        urls=[UBUNTU_URL],
        captures={"ip addr show eth0": (0, inet)},
        paths=["/mnt/iso/casper/vmlinuz", "/mnt/iso/casper/initrd"],
    )
    install_pxe(PxeOptions(), runner=runner, platform="linux")
    assert runner.executed[-1] == "sudo systemctl start nfs-kernel-server"
    # No Ubuntu shim among the paths, so the Debian name is used.
    shim = f"{EFI}/usr/lib/shim/shimx64.efi.signed"
    assert f"sudo install -D -m 644 {shim} /srv/tftp/bootx64.efi" in runner.executed
    assert runner.stdin["sudo tee /srv/tftp/pxelinux.cfg/default"] == MENU
    assert "IP 192.168.4.139 is now active on eth0" in runner.output


def test_wait_for_ip_gives_up() -> None:
    runner = FakeRunner(
        dry_run=False, captures={"ip addr show eth0": (0, "inet 192.168.4.1390/24")}
    )
    sleeps: list[float] = []
    assert not wait_for_ip("192.168.4.139", "eth0", runner=runner, max_wait=3, sleep=sleeps.append)
    assert sleeps == [1, 1, 1]
    assert "not detected on eth0 after 3s" in runner.output


def test_proxy_dhcp_hands_out_no_addresses() -> None:
    runner = FakeRunner(paths=SERVED_UBUNTU, captures={RESOLVED: (0, "")})
    install_pxe(PxeOptions(proxy_dhcp=True), runner=runner, platform="linux")
    conf = next(line for line in runner.lines if "pxe.conf <<" in line)
    assert conf.endswith("""\
port=0
# The network's own DHCP server hands out the addresses
dhcp-range=192.168.4.139,proxy
pxe-service=x86PC,"Network boot",pxelinux.0
pxe-service=BC_EFI,"Network boot",bootx64.efi
pxe-service=x86-64_EFI,"Network boot",bootx64.efi
enable-tftp
tftp-root=/srv/tftp
EOF""")


def test_turns_off_tftpd_hpa_before_dnsmasq_starts() -> None:
    runner = FakeRunner(paths=[*SERVED_UBUNTU, "/etc/default/tftpd-hpa"])
    install_pxe(PxeOptions(), runner=runner, platform="linux")
    off = runner.commands.index("sudo systemctl disable --now tftpd-hpa")
    assert off < runner.commands.index("sudo systemctl restart dnsmasq")


def test_iso_that_cannot_be_network_booted_keeps_the_served_image() -> None:
    runner = FakeRunner(dry_run=False, paths=[UBUNTU, "/isos/windows.iso"])
    options = PxeOptions(base_iso=PurePosixPath("/isos/windows.iso"), force=True)
    with pytest.raises(InstallError, match=r"windows\.iso can't be network booted"):
        install_pxe(options, runner=runner, platform="linux")
    assert runner.executed[-1] == "sudo umount /mnt/iso"
    assert f"sudo rm -rf {UBUNTU}" not in runner.executed


@pytest.mark.parametrize(
    ("paths", "folder"), [([UBUNTU], UBUNTU), ([*SERVED_UBUNTU, CLONEZILLA], CLONEZILLA)]
)
def test_served_image_without_boot_files_changes_nothing(paths: list[str], folder: str) -> None:
    runner = FakeRunner(paths=paths)
    with pytest.raises(InstallError, match=f"{folder} can't be network booted.*--force"):
        install_pxe(PxeOptions(clone=True), runner=runner, platform="linux")
    assert runner.commands == []


def test_clone_plan() -> None:
    runner = FakeRunner(paths=SERVED_UBUNTU)
    out = install_pxe(PxeOptions(clone=True), runner=runner, platform="linux")
    name = "clonezilla-live-20261219-stonking-amd64.iso"
    url = (
        "https://downloads.sourceforge.net/project/clonezilla/clonezilla_live_alternative/"
        f"20261219-stonking/{name}"
    )
    start = runner.commands.index("sudo mkdir -p /var/tmp")
    assert runner.commands[start : start + 12] == [
        "sudo mkdir -p /var/tmp",
        f"sudo curl -L --fail --connect-timeout 30 --max-time 3600 -o /var/tmp/{name} {url}",
        f"sudo mount -o loop /var/tmp/{name} /mnt/iso",
        f"sudo rm -rf {CLONEZILLA}",
        f"sudo mkdir -p {CLONEZILLA}",
        f"sudo rsync -a /mnt/iso/ {CLONEZILLA}/",
        "sudo umount /mnt/iso",
        f"sudo install -D -m 644 {CLONEZILLA}/live/vmlinuz /srv/tftp/clonezilla/vmlinuz",
        f"sudo install -D -m 644 {CLONEZILLA}/live/initrd.img /srv/tftp/clonezilla/initrd.img",
        "sudo mkdir -p /srv/pxe-images",
        "sudo chown nobody:nogroup /srv/pxe-images",
        "sudo chmod 700 /srv/pxe-images",
    ]
    exports = next(line for line in runner.lines if "pxe.exports <<" in line)
    assert exports.endswith(
        f"{UBUNTU} *(ro,sync,no_subtree_check)\n"
        f"{CLONEZILLA} *(ro,sync,no_subtree_check)\n"
        "/srv/pxe-images 192.168.4.0/24(rw,sync,no_subtree_check,all_squash)\nEOF"
    )
    assert out.endswith("Saved images: /srv/pxe-images")


def test_saved_images_are_never_removed() -> None:
    runner = FakeRunner(
        paths=[*SERVED_UBUNTU, *SERVED_CLONEZILLA, "/srv/pxe-images"], urls=[UBUNTU_URL]
    )
    install_pxe(PxeOptions(clone=True, force=True), runner=runner, platform="linux")
    assert f"sudo rm -rf {CLONEZILLA}" in runner.commands
    assert not any("rm" in c.split() and "pxe-images" in c for c in runner.commands)


def test_clone_menu_starts_the_local_disk_and_always_asks() -> None:
    entries = boot_entries(PxeOptions(clone=True))
    assert [entry.name for entry in entries] == ["local", "save", "copy", "install", "clonezilla"]
    save, copy = entries[1].command_line, entries[2].command_line
    assert "savedisk ask_user ask_user" in save
    assert "restoredisk ask_user ask_user" in copy
    for line in (save, copy):
        assert " -c " in line  # confirm before writing
        assert "batch" not in line.replace("ocs_live_batch=no", "")
        assert "ocs_repository=nfs://192.168.4.139/srv/pxe-images " in line
        assert f"nfsroot=192.168.4.139:{CLONEZILLA} " in line
    bios, uefi = render_pxelinux_cfg(entries, timeout=20), render_grub_cfg(entries, timeout=20)
    assert bios.count("MENU DEFAULT") == 1
    assert "disk\n  MENU DEFAULT\n  LOCALBOOT 0\n" in bios
    for line in (save, copy):
        assert line in bios
        assert line in uefi


def test_images_export() -> None:
    assert render_images_export(PurePosixPath("/images"), "10.0.0.0/24") == (
        "/images 10.0.0.0/24(rw,sync,no_subtree_check,all_squash)\n"
    )


@pytest.mark.parametrize(
    ("options", "message"),
    [
        (PxeOptions(clone=True, clonezilla_version="latest"), "--clonezilla-version must look"),
        (PxeOptions(clone=True, image_clients="everyone"), "--image-clients is not an IPv4"),
        (PxeOptions(clone=True, images_dir=PurePosixPath("images")), "absolute path"),
        (PxeOptions(clone=True, images_dir=PurePosixPath("/my images")), "without spaces"),
        (PxeOptions(clone=True, images_dir=PurePosixPath("/srv/tftp/i")), "outside /srv/tftp"),
        (PxeOptions(clone=True, images_dir=PurePosixPath("/srv")), "outside /srv/nfs/pxe"),
        (PxeOptions(clone=True, clonezilla_iso=PurePosixPath("/no.iso")), "ISO not found: /no.iso"),
    ],
)
def test_bad_clone_options_change_nothing(options: PxeOptions, message: str) -> None:
    runner = FakeRunner()
    with pytest.raises(InstallError, match=message):
        install_pxe(options, runner=runner, platform="linux")
    assert runner.commands == []
