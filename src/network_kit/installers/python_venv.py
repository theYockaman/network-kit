"""``install python``: Python 3, pip and a virtual environment in ``~/venv``. Linux only."""

from __future__ import annotations

import getpass
import os
from pathlib import Path, PurePath

from ..platforms import Platform, require_platform
from ..runner import Runner

__all__ = ["PYTHON_PACKAGES", "default_venv", "install_python"]

PYTHON_PACKAGES = ("python3", "python3-pip", "python3-venv")


def default_venv() -> Path:
    """``~/venv``, where the virtual environment is created."""
    return Path.home() / "venv"


def install_python(*, runner: Runner, platform: Platform, venv: PurePath | None = None) -> str:
    """Upgrade the system, install Python 3 with pip and venv, and create ``~/venv`` if missing.

    Args:
        runner: Runs the commands (or only shows them in a dry run).
        platform: The operating system; only ``linux`` is supported.
        venv: Where to create the virtual environment (default ``~/venv``).

    Returns:
        How to activate the virtual environment.

    Raises:
        InstallError: Not Linux.
    """
    require_platform("python", platform, "linux")
    venv = venv or default_venv()
    runner.run(["apt", "update"], sudo=True)
    runner.run(["apt", "upgrade", "-y"], sudo=True)
    runner.run(["apt", "install", "-y", *PYTHON_PACKAGES], sudo=True)
    if runner.exists(venv):
        runner.say(f"Virtual environment already exists at {venv}")
    else:
        runner.run(["python3", "-m", "venv", venv])
        runner.say(f"Virtual environment created at {venv}")
    user = os.environ.get("USER") or getpass.getuser()
    runner.run(["chown", "-R", f"{user}:{user}", venv], sudo=True)
    return f"To activate the virtual environment, run:\nsource {venv.as_posix()}/bin/activate"
