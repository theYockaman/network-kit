import sys

import pytest

from network_kit import UnsupportedPlatformError, detect_platform
from network_kit.platforms import PLATFORMS, require_platform


@pytest.mark.parametrize(
    ("system", "expected"),
    [
        ("linux", "linux"),
        ("linux2", "linux"),
        ("darwin", "macos"),
        ("win32", "windows"),
        ("cygwin", None),
        ("freebsd14", None),
    ],
)
def test_detect_platform(system: str, expected: str | None) -> None:
    assert detect_platform(system) == expected


def test_detects_this_machine(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    assert detect_platform() == "macos"


def test_platforms() -> None:
    assert PLATFORMS == ("linux", "macos", "windows")


def test_require_platform() -> None:
    require_platform("pxe", "linux", "linux")
    with pytest.raises(UnsupportedPlatformError) as info:
        require_platform("pxe", "windows", "linux")
    assert str(info.value) == "pxe is not supported on windows"
    assert (info.value.installer, info.value.platform) == ("pxe", "windows")
