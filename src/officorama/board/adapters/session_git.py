"""Was die Sitzung in ihrem Ordner committet hat (docs/adr/0075-abgegebener-stand.md).

Der Worktree führt darüber Buch (`git reflog`), auch wenn dort inzwischen ein anderer Branch liegt.
Eigenes statt `shared/git.py`: Hier gibt es nur die Standardbibliothek.
"""

import re
import subprocess
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryFile
from time import monotonic

from officorama.board.domain.handing_in import UNANSWERED, HandedIn
from officorama.board.ports.workplace import Workplace
from officorama.git.domain.reach import Tip
from officorama.shared.git_command import (
    NO_WINDOW,
    GitError,
    NoRepositoryError,
    complained,
    git_command,
    git_surroundings,
)
from officorama.shared.language import sentence

PATIENCE = 3.0
"""Sekunden für einen Aufruf."""
TOGETHER = 15.0
"""Sekunden für alle zusammen: Eine Nachricht hat höchstens 30 (`mcp_server.LONGEST`)."""
REMEMBERED_STEPS = 1000
MOST_LOST = 3
"""So viele eigene Commits, die hier nicht mehr liegen, sucht es auf anderen Branches."""

_WROTE = re.compile(r"commit(?! \(merge\))|(?:cherry-pick|revert|am)\b")
"""Damit entsteht ein eigener Commit. Bei einem Rebase entstehen auch die von früheren Karten neu,
und `commit (merge)` holt nur den Hauptbranch herein, mit gelöstem Konflikt: Beides zählt hier
nicht."""
_CHANGED = re.compile(
    r"(?:commit|cherry-pick|revert|am)\b"
    r"|.*\((?:pick|reword|edit|squash|fixup|continue|finish)\):|.*: Merge made"
)
"""Davor steht der Befehl, und darin kann ein Doppelpunkt stehen: `pull --rebase C:/Spiel main`.
Das genügt, wenn von der Karte schon etwas abgegeben wurde. Und es sagt, wo ein eigener Commit
nach einem Rebase liegt: Seine alte Kennung hat dann kein Branch mehr."""
_HERE, _THERE = "refs/heads/", "refs/remotes/origin/"


class SessionGit(Workplace):
    def __init__(self, folder: Path, began: Path | None = None) -> None:
        """`folder` ist, wo sie gerade baut, `began`, wo ihre Sitzung begann. Dort liegt vielleicht
        noch etwas von ihr. Das zählt nur in einem eigenen Worktree: Im Hauptordner arbeiten oft
        mehrere, und das Reflog sagt nicht, von wem ein Schritt ist."""
        self._folder = folder
        self._began = began

    def handed_in(self, since: datetime, *, again: bool) -> HandedIn | None:
        end = monotonic() + TOGETHER
        here = _Place(self._folder, end).handed_in(since, again=again)
        if here or self._began is None:
            return here
        return _Place(self._began, end, shared=False).handed_in(since, again=again)


class _Place:
    def __init__(self, folder: Path, end: float, *, shared: bool = True) -> None:
        """`shared`: Es darf auch der Hauptordner sein."""
        self._folder = folder
        self._end = end
        self._shared = shared

    def handed_in(self, since: datetime, *, again: bool) -> HandedIn | None:
        try:
            tip = self._tip(since, again=again) if self._shared or self._is_worktree() else None
        except NoRepositoryError:
            return None
        except GitError:
            return UNANSWERED
        return HandedIn(tip) if tip else None

    def _is_worktree(self) -> bool:
        where = ("rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir")
        own, common = self._git(*where).splitlines()
        return own != common

    def _tip(self, since: datetime, *, again: bool) -> Tip | None:
        head = self._git("rev-parse", "--verify", "--quiet", "HEAD", nothing=1)
        if not head:
            return None  # Es gibt noch gar keinen Commit.
        steps = self._steps(int(since.timestamp()))
        wrote = [at for at, (_, what) in enumerate(steps) if _WROTE.match(what)]
        if not wrote and not again:
            return None
        # Was vor ihrem ersten eigenen Commit geschah, gehört noch nicht zur Karte.
        later = steps if again else steps[: wrote[-1] + 1]
        # Zuerst ihre eigenen: Danach arbeitete sie vielleicht auf einem anderen Branch weiter.
        written = self._place_of(head, [steps[at][0] for at in wrote])
        return written or self._place_of(
            head, [each for each, what in later if _CHANGED.match(what)]
        )

    def _place_of(self, head: str, commits: Sequence[str]) -> Tip | None:
        """Wo einer dieser Commits jetzt liegt; das Neueste zuerst."""
        if not commits:
            return None
        here = set(self._git("rev-list", f"--max-count={REMEMBERED_STEPS}", head).split())
        if not here.isdisjoint(commits):
            branch = self._git("symbolic-ref", "--quiet", "--short", "HEAD", nothing=1)
            return Tip(head, branch)
        # Sie wechselte danach den Branch: Ihre Arbeit liegt noch auf dem anderen.
        for commit in list(dict.fromkeys(commits))[:MOST_LOST]:
            if tip := self._branch_with(commit):
                return tip
        return None

    def _branch_with(self, commit: str) -> Tip | None:
        """Hier, oder nur noch bei `origin`: Der Pull Request ist offen, der Branch hier weg."""
        listed = self._git(
            *("for-each-ref", "--sort=-committerdate", "--format=%(objectname) %(refname)"),
            *(f"--contains={commit}", _HERE, _THERE),
        )
        refs = [line.split(" ", 1) for line in listed.splitlines()]
        found = (
            Tip(tip, name.removeprefix(place))
            for place in (_HERE, _THERE)
            for tip, name in refs
            if name.startswith(place) and name != f"{_THERE}HEAD"
        )
        return next(found, None)

    def _steps(self, since: int) -> Sequence[tuple[str, str]]:
        """Was hier seitdem geschah, je Schritt Commit und Beschreibung; das Neueste zuerst."""
        listed = self._git(
            *("reflog", "show", f"--max-count={REMEMBERED_STEPS}", "--date=unix"),
            *("--format=%H %gd %gs", "HEAD"),
        )
        steps: list[tuple[str, str]] = []
        for step in listed.splitlines():
            commit, _, rest = step.partition(" ")
            at, _, what = rest.partition(" ")
            if int(at.partition("{")[2].rstrip("}")) < since:
                break
            steps.append((commit, what))
        return steps

    def _git(self, *arguments: str, nothing: int = 0) -> str:
        # Dateien statt Pipes, aus demselben Grund wie in `shared/git.py`.
        with TemporaryFile() as answer, TemporaryFile() as complaint:
            try:
                done = subprocess.run(  # noqa: S603 (feste Befehle, keine Shell)
                    git_command(self._folder, arguments),
                    stdin=subprocess.DEVNULL,
                    stdout=answer,
                    stderr=complaint,
                    timeout=min(PATIENCE, max(0, self._end - monotonic())),
                    creationflags=NO_WINDOW,
                    env=git_surroundings(),
                    check=False,
                )
            except OSError:
                raise GitError(sentence("git.missing")) from None
            except subprocess.TimeoutExpired:
                raise GitError(sentence("git.slow", seconds=round(PATIENCE))) from None
            answer.seek(0)
            complaint.seek(0)
            if done.returncode not in (0, nothing):
                raise complained(complaint.read().decode("utf-8", errors="replace").strip())
            return answer.read().decode("utf-8", errors="replace").strip()
