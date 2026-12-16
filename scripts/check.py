"""Run every check: format, lint, types, tests, build, then smoke-test the built wheel.

Usage: ``uv run scripts/check.py``

The smoke test installs the wheel into a fresh virtual environment, the way a user would get it,
then imports the package and each public subpackage and runs every console script's entry point
with ``--version``.
"""

import configparser
import email
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Runs inside the fresh venv: imports a package and its public subpackages, checks each has a
# non-empty __all__ whose names all exist, and prints one line per module.
PROBE = """
import importlib, pkgutil, sys
root = importlib.import_module(sys.argv[1])
names = [root.__name__] + [
    f"{root.__name__}.{m.name}"
    for m in pkgutil.iter_modules(root.__path__)
    if m.ispkg and not m.name.startswith("_")
]
failed = False
for name in names:
    module = importlib.import_module(name)
    exported = getattr(module, "__all__", [])
    missing = [n for n in exported if not hasattr(module, n)]
    if not exported or missing:
        failed = True
        print(f"FAIL  {name}: " + (f"missing {missing}" if missing else "__all__ is empty"))
    else:
        print(f"ok  {name}  ({len(exported)} exports)")
sys.exit(1 if failed else 0)
"""

# Runs inside the fresh venv: loads a console script's entry point from the installed metadata and
# calls it, as its launcher would. Going through Python rather than the generated launcher (an
# unsigned .exe on Windows) keeps the check working where Smart App Control blocks those.
RUN_SCRIPT = """
import sys
from importlib.metadata import entry_points
name = sys.argv[1]
(script,) = entry_points(group="console_scripts", name=name)
sys.argv = [name, *sys.argv[2:]]
sys.exit(script.load()())
"""


def step(name: str, *cmd: str | Path) -> None:
    """Run one check, stopping the whole script if it fails."""
    print(f"\n==> {name}", flush=True)
    if subprocess.run(cmd, cwd=ROOT, check=False).returncode != 0:
        sys.exit(f"\nCheck failed: {name}")


def smoke_test(wheel: Path) -> None:
    """Install the wheel into a fresh venv and use it as a consumer would."""
    print(f"\n==> smoke test ({wheel.name})", flush=True)
    with zipfile.ZipFile(wheel) as zf:
        files = zf.namelist()
        info = next(f.split("/")[0] for f in files if f.endswith(".dist-info/METADATA"))
        meta = email.message_from_bytes(zf.read(f"{info}/METADATA"))
        scripts = configparser.ConfigParser()
        if f"{info}/entry_points.txt" in files:
            scripts.read_string(zf.read(f"{info}/entry_points.txt").decode())
    packages = sorted({f.split("/")[0] for f in files if "/" in f} - {info})
    failures = [f"{p}: no py.typed marker" for p in packages if f"{p}/py.typed" not in files]

    with tempfile.TemporaryDirectory() as tmp:
        venv = Path(tmp, "venv")
        bin_dir = venv / ("Scripts" if os.name == "nt" else "bin")
        python = bin_dir / ("python.exe" if os.name == "nt" else "python")
        subprocess.run(["uv", "venv", "--quiet", "--python", sys.executable, venv], check=True)
        subprocess.run(["uv", "pip", "install", "--quiet", "--python", python, wheel], check=True)

        for package in packages:
            probe = subprocess.run([python, "-c", PROBE, package], cwd=tmp, check=False)
            if probe.returncode != 0:
                failures.append(f"{package}: import check failed")

        names = scripts["console_scripts"] if scripts.has_section("console_scripts") else {}
        for name in names:
            result = subprocess.run(
                [python, "-c", RUN_SCRIPT, name, "--version"],
                cwd=tmp,
                capture_output=True,
                text=True,
                check=False,
            )
            out = result.stdout.strip()
            if out == meta["Version"]:
                print(f"ok  script {name}  (--version -> {out})")
            else:
                failures.append(f'script {name}: printed "{out}", expected {meta["Version"]}')

    if failures:
        sys.exit("\nSmoke test failed:\n  " + "\n  ".join(failures))


def main() -> None:
    """Run all checks in order."""
    python = sys.executable
    step("format", python, "-m", "ruff", "format", "--check", ".")
    step("lint", python, "-m", "ruff", "check", ".")
    step("types", python, "-m", "mypy")
    step("tests", python, "-m", "pytest")
    shutil.rmtree(ROOT / "dist", ignore_errors=True)
    step("build", "uv", "build")
    smoke_test(next((ROOT / "dist").glob("*.whl")))
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()
