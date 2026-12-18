"""Run system commands and write files, or only show them with ``dry_run``.

Every change an installer makes goes through a :class:`Runner`, so ``--dry-run`` shows exactly
what would run or be written and changes nothing. Read-only questions about the machine (is a
program installed, does a file exist, what does ``tailscale ip -4`` say) are methods here too, so
tests can answer them with a fake runner instead of looking at the real system.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path, PurePath

__all__ = [
    "DRY_RUN_SECRET_FILE",
    "POWERSHELL_FLAGS",
    "CommandError",
    "Runner",
    "default_sudo",
    "mask",
]

#: Shown in place of the temporary file that holds a secret during a dry run.
DRY_RUN_SECRET_FILE = Path("<temporary file>")

#: How :meth:`Runner.powershell` starts PowerShell: no profile scripts, never waiting for input.
POWERSHELL_FLAGS = ("-NoProfile", "-NonInteractive")


class CommandError(RuntimeError):
    """A command exited with a non-zero status."""

    def __init__(self, command: str, returncode: int) -> None:
        super().__init__(f"Command failed with exit code {returncode}: {command}")
        self.command = command
        self.returncode = returncode


def mask(text: str, secrets: Sequence[str]) -> str:
    """Replace every non-empty secret in ``text`` with ``****``.

    Example:
        >>> mask("login --token abc123", ["abc123", ""])
        'login --token ****'
    """
    for secret in secrets:
        if secret:
            text = text.replace(secret, "****")
    return text


def default_sudo() -> bool:
    """Whether commands that need root should be prefixed with ``sudo``.

    True on Linux and macOS unless already root. Never on Windows, which has no ``sudo``: run an
    elevated terminal there instead.
    """
    if sys.platform == "win32":
        return False
    return os.geteuid() != 0


def _stderr(line: str) -> None:
    print(line, file=sys.stderr, flush=True)


class Runner:
    """Runs commands one at a time, echoing each first as ``+ <command>``.

    Args:
        dry_run: Echo each command and file but don't run or write anything. Read-only queries
            (:meth:`capture`, :meth:`which`, :meth:`exists` and the like) still run, so the plan
            matches the machine.
        sudo: Prefix commands that need root (``sudo=True``) with ``sudo``.
        echo: Where the ``+ <command>`` lines and progress messages go. Defaults to stderr.

    Example:
        >>> lines = []
        >>> Runner(dry_run=True, echo=lines.append).run(["netplan", "apply"], sudo=True)
        >>> lines
        ['+ netplan apply']
    """

    __slots__ = ("_echo", "dry_run", "sudo")

    def __init__(
        self,
        *,
        dry_run: bool = False,
        sudo: bool = False,
        echo: Callable[[str], None] = _stderr,
    ) -> None:
        self.dry_run = dry_run
        self.sudo = sudo
        self._echo = echo

    # -- output ---------------------------------------------------------------------------------

    def say(self, message: str) -> None:
        """Show a progress message the same way commands are echoed."""
        self._echo(message)

    def _full(self, command: Sequence[str | PurePath], sudo: bool) -> list[str]:
        args = [str(part) for part in command]
        return ["sudo", *args] if sudo and self.sudo else args

    # -- changes --------------------------------------------------------------------------------

    def run(
        self,
        command: Sequence[str | PurePath],
        *,
        sudo: bool = False,
        stdin: str | None = None,
        secrets: Sequence[str] = (),
        cwd: PurePath | None = None,
        quiet: bool = False,
    ) -> None:
        """Run ``command``, raising :class:`CommandError` if it fails.

        Args:
            command: The program and its arguments.
            sudo: The command needs root: prefix it with ``sudo`` when the runner uses sudo.
            stdin: Text to send to its standard input.
            secrets: Strings to mask as ``****`` in the echoed line.
            cwd: Folder to run it in (echoed as ``cd <folder> &&``).
            quiet: Discard the command's standard output.
        """
        args = self._full(command, sudo)
        shown = mask(shlex.join(args), secrets)
        if cwd is not None:
            shown = f"cd {shlex.quote(str(cwd))} && {shown}"
        self._echo(f"+ {shown}")
        if self.dry_run:
            return
        returncode = self._execute(args, stdin=stdin, cwd=cwd, quiet=quiet)
        if returncode != 0:
            raise CommandError(shown, returncode)

    def write(
        self,
        path: PurePath,
        content: str,
        *,
        sudo: bool = False,
        mode: int | None = None,
        secrets: Sequence[str] = (),
    ) -> None:
        """Write ``content`` to ``path``, echoing it as a here-document (secrets masked).

        Files that need root (``sudo=True``) are written with ``tee`` (``sudo tee`` when the
        runner uses sudo), as the old shell scripts did. Other files are written directly.

        Args:
            path: The file to create or overwrite.
            content: Its new text.
            sudo: The file needs root to write.
            mode: Permission bits to set afterwards, such as ``0o600``.
            secrets: Strings to mask as ``****`` in the echoed content.
        """
        shown_content = mask(content, secrets).rstrip("\n")
        if sudo:
            head = shlex.join(self._full(["tee", str(path)], True))
        else:
            head = f"cat > {shlex.quote(str(path))}"
        self._echo(f"+ {head} <<'EOF'\n{shown_content}\nEOF")
        if not self.dry_run:
            if sudo:
                args = self._full(["tee", str(path)], True)
                returncode = self._execute(args, stdin=content, cwd=None, quiet=True)
                if returncode != 0:
                    raise CommandError(shlex.join(args), returncode)
            else:
                self._write(path, content)
        if mode is not None:
            self.chmod(path, mode, sudo=sudo)

    def chmod(self, path: PurePath, mode: int, *, sudo: bool = False) -> None:
        """Set the permission bits of ``path`` (``chmod``)."""
        if sudo:
            self.run(["chmod", f"{mode:o}", path], sudo=True)
            return
        self._echo(f"+ chmod {mode:o} {shlex.quote(str(path))}")
        if not self.dry_run:
            self._chmod(path, mode)

    def mkdir(self, path: PurePath, *, sudo: bool = False) -> None:
        """Create ``path`` and its parents (``mkdir -p``)."""
        if sudo:
            self.run(["mkdir", "-p", path], sudo=True)
            return
        self._echo(f"+ mkdir -p {shlex.quote(str(path))}")
        if not self.dry_run:
            self._mkdir(path)

    def copy_tree(self, src: PurePath, dest: PurePath, *, sudo: bool = False) -> None:
        """Copy the contents of the folder ``src`` into ``dest`` (``cp -r src/. dest/``)."""
        if sudo:
            self.run(["cp", "-r", f"{src}/.", f"{dest}/"], sudo=True)
            return
        self._echo(f"+ cp -r {shlex.quote(f'{src}/.')} {shlex.quote(f'{dest}/')}")
        if not self.dry_run:
            self._copy_tree(src, dest)

    def powershell(self, script: str) -> None:
        """Run a PowerShell script with ``powershell -NoProfile -NonInteractive -Command``.

        It is echoed as ``powershell ... -Command { <script> }``, which also runs as-is when pasted
        into PowerShell.
        """
        args = ["powershell", *POWERSHELL_FLAGS, "-Command", script]
        body = "\n".join(f"    {line}" for line in script.splitlines())
        shown = f"powershell {' '.join(POWERSHELL_FLAGS)} -Command {{\n{body}\n}}"
        self._echo(f"+ {shown}")
        if self.dry_run:
            return
        returncode = self._execute(args, stdin=None, cwd=None, quiet=False)
        if returncode != 0:
            raise CommandError(shown, returncode)

    @contextmanager
    def secret_file(self, secret: str) -> Iterator[Path]:
        """A private temporary file holding ``secret``, deleted afterwards.

        Lets a secret reach a program as a file path instead of on its command line, where any
        user could read it with ``ps``. In a dry run nothing is written and the path is
        :data:`DRY_RUN_SECRET_FILE`.
        """
        if self.dry_run:
            yield DRY_RUN_SECRET_FILE
            return
        path = self._make_secret_file(secret)
        try:
            yield path
        finally:
            self._remove(path)

    # -- read-only queries (run even in a dry run) ----------------------------------------------

    def capture(self, command: Sequence[str | PurePath], *, sudo: bool = False) -> tuple[int, str]:
        """Run a read-only query and return ``(exit_code, stdout)``, even in a dry run.

        A missing program gives exit code 127 and no output instead of an exception. ``sudo`` is
        ignored in a dry run, so a dry run never asks for a password.
        """
        try:
            result = subprocess.run(
                self._full(command, sudo and not self.dry_run),
                capture_output=True,
                text=True,
                check=False,
            )
        except FileNotFoundError:
            return 127, ""
        return result.returncode, result.stdout.strip()

    def which(self, program: str) -> str | None:
        """The full path of ``program`` on the ``PATH``, or ``None``."""
        return shutil.which(program)

    def exists(self, path: PurePath) -> bool:
        """Whether ``path`` exists."""
        return Path(path).exists()

    def glob(self, folder: PurePath, pattern: str) -> list[PurePath]:
        """The files in ``folder`` matching ``pattern``, sorted."""
        return sorted(Path(folder).glob(pattern))

    def is_admin(self) -> bool:
        """Whether this process runs as root (Linux, macOS) or elevated (Windows)."""
        if sys.platform == "win32":
            import ctypes

            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        return os.geteuid() == 0

    def url_exists(self, url: str) -> bool:
        """Whether an HTTP ``HEAD`` of ``url`` succeeds (like ``curl -f -I``)."""
        if not url.startswith(("https://", "http://")):
            return False
        try:
            with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30):
                return True
        except (urllib.error.URLError, OSError, ValueError):
            return False

    def fetch_text(self, url: str) -> str | None:
        """The body of ``url`` as text, or ``None`` if it can't be fetched."""
        if not url.startswith(("https://", "http://")):
            return None
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                body: bytes = response.read()
        except (urllib.error.URLError, OSError, ValueError):
            return None
        return body.decode("utf-8", errors="replace")

    # -- the side effects themselves; a fake runner overrides these ------------------------------

    def _execute(
        self, args: list[str], *, stdin: str | None, cwd: PurePath | None, quiet: bool
    ) -> int:
        result = subprocess.run(
            args,
            input=stdin,
            text=True,
            cwd=cwd,
            stdout=subprocess.DEVNULL if quiet else None,
            check=False,
        )
        return result.returncode

    def _write(self, path: PurePath, content: str) -> None:
        Path(path).write_text(content, encoding="utf-8", newline="\n")

    def _chmod(self, path: PurePath, mode: int) -> None:
        Path(path).chmod(mode)

    def _mkdir(self, path: PurePath) -> None:
        Path(path).mkdir(parents=True, exist_ok=True)

    def _copy_tree(self, src: PurePath, dest: PurePath) -> None:
        shutil.copytree(src, dest, dirs_exist_ok=True)

    def _make_secret_file(self, secret: str) -> Path:
        handle, name = tempfile.mkstemp(prefix="network-kit-")
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(secret)
        os.chmod(name, 0o600)
        return Path(name)

    def _remove(self, path: PurePath) -> None:
        Path(path).unlink(missing_ok=True)
