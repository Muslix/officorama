"""Fragt Git, nur lesend und ohne eine Sperre im Projekt zu halten (docs/spec.md, 3.4)."""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

from officorama.shared.git import run_git
from officorama.shared.git_command import GitError
from officorama.shared.language import sentence
from officorama.verlauf.domain.period import Period
from officorama.verlauf.ports.sources import Repository, RepositoryError, SharedFile

PATIENCE = 30.0
"""Sekunden für einen Aufruf."""
_MAIN = ("main", "master")


class GitRepository(Repository):
    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def commits(self, period: Period) -> Mapping[str, int]:
        found: dict[str, int] = {}
        counted: list[str] = []
        for branch in self._branches():
            written = self._git(
                "log",
                "--no-merges",
                "--format=%at",
                # Das prüft, wann er in den Branch kam. Geschrieben wurde er davor, nie danach.
                f"--since={period.begin.isoformat()}",
                f"refs/heads/{branch}",
                "--not",
                *counted,
            )
            times = (datetime.fromtimestamp(int(line), UTC) for line in written.split())
            found[branch] = sum(at in period for at in times)
            counted.append(f"refs/heads/{branch}")
        return found

    def shared_files(self, at: datetime) -> Sequence[SharedFile]:
        main, *others = self._branches()
        base = self._tip(main, at)
        if not base:
            return []
        tips: dict[str, str] = {}
        for branch in others:
            # Zwei Namen für denselben Stand sind nicht zwei Änderungen.
            if tip := self._tip(branch, at):
                tips.setdefault(tip, branch)
        changed: defaultdict[str, list[str]] = defaultdict(list)
        for tip, branch in tips.items():
            # Was schon im Hauptbranch ist, hat gegenüber der Abzweigung nichts mehr geändert.
            fork = self._fork(base, tip)
            if not fork:
                continue  # Etwa `gh-pages`: Der wird nie mit dem Hauptbranch zusammengeführt.
            for path in self._git("diff", "--name-only", "-z", fork, tip).split("\0"):
                if path:
                    changed[path].append(branch)
        return [
            SharedFile(path, tuple(branches))
            for path, branches in sorted(changed.items())
            if len(branches) > 1
        ]

    def _tip(self, branch: str, at: datetime) -> str:
        """Wo der Branch damals stand; leer, wenn es ihn noch nicht gab."""
        before = (at - timedelta(seconds=1)).isoformat()
        return self._git(
            # Sonst ginge es an einer späteren Zusammenführung vorbei in den anderen Branch.
            *("rev-list", "-1", "--first-parent", f"--before={before}"),
            f"refs/heads/{branch}",
        ).strip()

    def _fork(self, one: str, other: str) -> str:
        """Wo sich beide trennten; leer, wenn sie nichts gemeinsam haben."""
        return self._run("merge-base", one, other, nothing=1).decode().strip()

    def _branches(self) -> list[str]:
        """Der Hauptbranch zuerst."""
        listed = self._git("for-each-ref", "--format=%(refname:lstrip=2)", "refs/heads")
        names = sorted(listed.splitlines())
        main = next((name for name in _MAIN if name in names), None)
        if main is None:
            raise RepositoryError(sentence("numbers.no_main"))
        return [main, *(name for name in names if name != main)]

    def _git(self, *arguments: str) -> str:
        return self._run(*arguments).decode("utf-8", errors="replace")

    def _run(self, *arguments: str, nothing: int = 0) -> bytes:
        return _run(self._folder, *arguments, nothing=nothing)


def main_folder(folder: Path) -> Path:
    """Der Hauptordner des Projekts, auch aus einem Unterordner oder Worktree heraus."""
    try:
        listed = _run(folder, "worktree", "list", "--porcelain", "-z").decode()
    except RepositoryError:
        return folder
    return Path(listed.split("\0", 1)[0].removeprefix("worktree "))


def _run(folder: Path, *arguments: str, nothing: int = 0) -> bytes:
    try:
        return run_git(folder, *arguments, patience=PATIENCE, nothing=nothing)
    except GitError as error:
        raise RepositoryError(error.why) from error
