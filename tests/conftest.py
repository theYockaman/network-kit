"""Shared fixtures. Every test runs with a temporary HOME and with system commands blocked."""

import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

_real_run = subprocess.run


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point HOME (and the user name) at a temporary folder, so tests never touch yours."""
    home = tmp_path / "home"
    home.mkdir()
    for var in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(var, str(home))
    for var in ("USER", "LOGNAME"):
        monkeypatch.setenv(var, "tester")
    return home


@pytest.fixture(autouse=True)
def no_system_commands(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail any test that would start a real program, except this Python (the Runner's own tests).

    The installers must only ever be exercised through a dry run or a fake runner.
    """

    def guarded(args: Any, *rest: Any, **kwargs: Any) -> Any:
        if isinstance(args, list | tuple) and args and str(args[0]) == sys.executable:
            return _real_run(args, *rest, **kwargs)
        raise AssertionError(f"a test tried to run a system command: {args!r}")

    monkeypatch.setattr(subprocess, "run", guarded)
