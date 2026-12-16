"""A Runner that never touches the real system, for tests."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from fnmatch import fnmatch
from pathlib import Path, PurePath, PurePosixPath

from network_kit import Runner

#: The path a FakeRunner hands out for secret files.
FAKE_SECRET_FILE = Path("/tmp/network-kit-secret")


def _key(path: PurePath | str) -> str:
    return PurePath(path).as_posix()


class FakeRunner(Runner):
    """A :class:`Runner` whose questions about the machine are answered from the arguments, and
    whose side effects are recorded instead of done, even when ``dry_run`` is false.

    Args:
        dry_run: As for :class:`Runner`.
        sudo: As for :class:`Runner`.
        programs: Programs that :meth:`which` finds.
        paths: Paths that :meth:`exists` (and :meth:`glob`) find.
        captures: ``"command line" -> (exit_code, stdout)`` for :meth:`capture`.
        admin: What :meth:`is_admin` says.
        urls: URLs that :meth:`url_exists` finds.
        pages: ``url -> body`` for :meth:`fetch_text`.
        fail: Command lines that exit with status 1 when "run".
    """

    def __init__(
        self,
        *,
        dry_run: bool = True,
        sudo: bool = True,
        programs: Iterable[str] = (),
        paths: Iterable[PurePath | str] = (),
        captures: dict[str, tuple[int, str]] | None = None,
        admin: bool = False,
        urls: Iterable[str] = (),
        pages: dict[str, str] | None = None,
        fail: Iterable[str] = (),
    ) -> None:
        self.lines: list[str] = []
        super().__init__(dry_run=dry_run, sudo=sudo, echo=self.lines.append)
        self.programs = set(programs)
        self.paths = {_key(path) for path in paths}
        self.captures = dict(captures or {})
        self.admin = admin
        self.urls = set(urls)
        self.pages = dict(pages or {})
        self.fail = set(fail)
        self.captured: list[str] = []
        self.executed: list[str] = []
        self.stdin: dict[str, str] = {}
        self.written: dict[str, str] = {}
        self.secrets: list[str] = []
        self.removed: list[str] = []

    @property
    def commands(self) -> list[str]:
        """The echoed ``+`` lines, without the ``+ `` and only their first line."""
        return [line[2:].split("\n")[0] for line in self.lines if line.startswith("+ ")]

    @property
    def output(self) -> str:
        """Everything echoed, one entry per line."""
        return "\n".join(self.lines)

    # -- probes --
    def which(self, program: str) -> str | None:
        return f"/usr/bin/{program}" if program in self.programs else None

    def exists(self, path: PurePath) -> bool:
        return _key(path) in self.paths

    def glob(self, folder: PurePath, pattern: str) -> list[PurePath]:
        return sorted(
            PurePosixPath(path)
            for path in self.paths
            if PurePosixPath(path).parent.as_posix() == _key(folder)
            and fnmatch(PurePosixPath(path).name, pattern)
        )

    def capture(self, command: Iterable[str | PurePath], *, sudo: bool = False) -> tuple[int, str]:
        line = " ".join(str(part) for part in command)
        self.captured.append(line)
        return self.captures.get(line, (1, ""))

    def is_admin(self) -> bool:
        return self.admin

    def url_exists(self, url: str) -> bool:
        return url in self.urls

    def fetch_text(self, url: str) -> str | None:
        return self.pages.get(url)

    # -- side effects, recorded --
    def _execute(
        self, args: list[str], *, stdin: str | None, cwd: PurePath | None, quiet: bool
    ) -> int:
        line = " ".join(args)
        self.executed.append(line)
        if stdin is not None:
            self.stdin[line] = stdin
        return 1 if line in self.fail else 0

    def _write(self, path: PurePath, content: str) -> None:
        self.written[_key(path)] = content

    def _chmod(self, path: PurePath, mode: int) -> None:
        self.executed.append(f"chmod {mode:o} {_key(path)}")

    def _mkdir(self, path: PurePath) -> None:
        self.executed.append(f"mkdir -p {_key(path)}")

    def _copy_tree(self, src: PurePath, dest: PurePath) -> None:
        self.executed.append(f"copytree {_key(dest)}")

    def _make_secret_file(self, secret: str) -> Path:
        self.secrets.append(secret)
        return FAKE_SECRET_FILE

    def _remove(self, path: PurePath) -> None:
        self.removed.append(_key(path))


class Prompter:
    """A prompt that gives scripted replies in order and records the questions."""

    def __init__(self, *replies: str) -> None:
        self._replies: Iterator[str] = iter(replies)
        self.asked: list[tuple[str, bool]] = []

    def __call__(self, question: str, secret: bool) -> str:
        self.asked.append((question, secret))
        return next(self._replies)
