"""Was die Sitzung in ihrem Ordner committet hat (docs/adr/0075-abgegebener-stand.md).

Der Worktree führt darüber Buch (`git reflog`), auch wenn dort inzwischen ein anderer Branch liegt.
Eigenes statt `shared/git.py`: Hier gibt es nur die Standardbibliothek.
"""

import re
import subprocess
from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime
from functools import partial
from pathlib import Path
from tempfile import TemporaryFile
from time import monotonic

from officorama.board.domain.evidence import Around, Made, Seen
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
_NAMES = ("--name-only", "-z", "--no-renames", "--no-relative", "--no-show-signature")
"""Was Git sagt, soll nicht von den Einstellungen des Nutzers abhängen."""
_BROUGHT = re.compile(r"commit \(merge\)|.*: (?:Merge made|Fast-forward)")
"""So kommt etwas per Merge herein, mit und ohne eigenen Commit dafür."""
_HERE, _REMOTES, _THERE = "refs/heads/", "refs/remotes/", "refs/remotes/origin/"
_MAINS = (f"{_THERE}HEAD", f"{_THERE}main", f"{_THERE}master", f"{_HERE}main", f"{_HERE}master")
MOST_COMMITS = 200
"""Mehr zählt es nicht: Ihre Kennungen müssen in einen Aufruf passen."""
MOST_MADE = 10
"""So viele Commits stehen mit Titel an der Karte."""


class SessionGit(Workplace):
    def __init__(
        self, folder: Path, began: Path | None = None, around: Around | None = None
    ) -> None:
        """`folder` ist, wo sie gerade baut, `began`, wo ihre Sitzung begann. Dort liegt vielleicht
        noch etwas von ihr. Das zählt nur in einem eigenen Worktree: Im Hauptordner arbeiten oft
        mehrere, und das Reflog sagt nicht, von wem ein Schritt ist. `around`: was das Büro eben
        über sie wusste, `None`, wenn es gerade nichts weiß."""
        self._folder = folder
        self._began = began
        self._around = around

    def seen(self, since: datetime | None, first: datetime | None, before: HandedIn | None) -> Seen:
        end = monotonic() + TOGETHER
        here = place = _Place(self._folder, end)
        handed = None
        if since is not None:
            again = before is not None
            handed = place.handed_in(since, again=again)
            if handed is None and self._began is not None:
                began = _Place(self._began, end, shared=False)
                handed = began.handed_in(since, again=again)
                place = began if handed else place
        silent = since is None or handed == UNANSWERED
        commands = self._around.commands if self._around else None
        seen = Seen(handed, silent=silent, commands=commands)
        looks = [
            partial(place.sized, since=since, first=first or since, before=before),
            partial(place.pushed, before=before),
            # Was das Büro über andere im Ordner weiß, gilt nur da, wo sie jetzt baut.
            partial(here.tidied, shared=self._around is not None and self._around.shared),
        ]
        if place is not here:
            looks.append(partial(place.tidied, shared=False))
        for look in looks:
            try:
                seen = look(seen)
            except NoRepositoryError:
                if place is here:
                    return replace(seen, silent=False)
            except GitError:
                seen = replace(seen, silent=True)
        return seen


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

    def sized(
        self,
        seen: Seen,
        since: datetime | None,
        first: datetime | None,
        before: HandedIn | None,
    ) -> Seen:
        """Welche Commits zur Karte gehören und wie viele Dateien sie ändern. Auf einem Branch sind
        es die, die kein Hauptbranch hat, auch nicht der hier, der vor `origin` liegen kann; baute
        sie direkt auf ihm, ihre eigenen. Kam seit dem letzten Nehmen nichts dazu, gilt der Stand,
        der schon abgegeben war."""
        if first is None:
            return seen
        begun, tip = int(first.timestamp()), before and before.tip
        if seen.handed:
            tip = seen.handed.tip
        else:
            # War schon etwas abgegeben, ist ein Merge von davor darin enthalten.
            latest = since if tip and since else first
            merged = self._brought(seen, begun, int(latest.timestamp()), tip)
            if merged:
                return self._counted(merged, self._beyond_main(begun, "HEAD"))
        if tip is None:
            return seen
        found = self._beyond_main(begun, tip.commit)
        if not found:
            reachable = set(self._reachable(tip.commit))
            own = [commit for commit in self._written(begun) if commit in reachable]
            found = self._made(begun, "--no-walk", *own) if own else []
        return self._counted(seen, found)

    def _written(self, begun: int) -> list[str]:
        """Ihre eigenen Commits, das Neueste zuerst."""
        wrote = (commit for commit, what in self._steps(begun) if _WROTE.match(what))
        return list(dict.fromkeys(wrote))

    def _brought(self, seen: Seen, begun: int, latest: int, tip: Tip | None) -> Seen | None:
        """Ein eigener Commit ist nicht neu dabei. Vielleicht bauten Helfer in eigenen Worktrees,
        und sie holte deren Branches seit `latest` herein: Das weiß Git nicht, also ist es nur
        unklar. `None`, wenn nichts hereinkam außer dem Hauptbranch."""
        if not any(_BROUGHT.match(what) for _, what in self._steps(latest)):
            return None
        known = (f"^{tip.commit}",) if tip else ()
        came = {commit for commit, _ in self._beyond_main(begun, "HEAD", *known)}
        return replace(seen, merged=True) if came.difference(self._written(begun)) else None

    def _beyond_main(self, begun: int, head: str, *known: str) -> list[tuple[str, str]]:
        mains = filter(None, map(self._commit_of, _MAINS))
        return self._made(begun, head, *known, *(f"^{main}" for main in dict.fromkeys(mains)))

    def _counted(self, seen: Seen, found: Sequence[tuple[str, str]]) -> Seen:
        if not found:
            return seen
        commits = [commit for commit, _ in found]
        listed = self._git("log", "--no-walk", "--format=", *_NAMES, *commits)
        files = {name.strip("\n") for name in listed.split("\0")} - {""}
        made = tuple(Made(commit, title) for commit, title in found[:MOST_MADE])
        return replace(seen, made=made, commits=len(found), files=len(files))

    def pushed(self, seen: Seen, before: HandedIn | None) -> Seen:
        """Gefragt ist nur, was hier von der Gegenstelle bekannt ist: Ins Netz geht es nie."""
        handed = seen.handed or before
        if seen.merged:
            commit = "HEAD"
        elif handed and handed.tip and not handed.reached.is_final:
            commit = handed.tip.commit
        else:
            return seen
        if not self._git("remote"):
            return seen
        there = ("for-each-ref", "--count=1", f"--contains={commit}", _REMOTES)
        return replace(seen, unpushed=not self._git(*there))

    def tidied(self, seen: Seen, *, shared: bool) -> Seen:
        listed = self._git(
            *("status", "--porcelain", "-z", "--no-renames", "--untracked-files=normal"),
            stripped=False,
        )
        names = tuple(row[3:] for row in listed.split("\0") if row)
        if not names:
            return seen
        if shared or not self._is_worktree():
            return replace(seen, shared=True)
        return replace(seen, uncommitted=(*seen.uncommitted, *names))

    def _made(self, since: int, *which: str) -> list[tuple[str, str]]:
        """Das Datum zählt, weil auf einem Branch oft mehrere Karten liegen."""
        found: list[tuple[str, str]] = []
        for row in self._rows(
            *("log", "--no-merges", f"--max-count={MOST_COMMITS}", "--format=%H %ct %s", *which)
        ):
            commit, _, rest = row.partition(" ")
            at, _, title = rest.partition(" ")
            if int(at) >= since:
                found.append((commit, title))
        return found

    def _commit_of(self, name: str) -> str:
        return self._git("rev-parse", "--verify", "--quiet", f"{name}^{{commit}}", nothing=1)

    def _reachable(self, head: str) -> list[str]:
        return self._git("rev-list", f"--max-count={REMEMBERED_STEPS}", head).split()

    def _is_worktree(self) -> bool:
        where = ("rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir")
        own, common = self._git(*where).split("\n")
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
        here = set(self._reachable(head))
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
        refs = [line.split(" ", 1) for line in listed.split("\n") if line]
        found = (
            Tip(tip, name.removeprefix(place))
            for place in (_HERE, _THERE)
            for tip, name in refs
            if name.startswith(place) and name != f"{_THERE}HEAD"
        )
        return next(found, None)

    def _steps(self, since: int) -> Sequence[tuple[str, str]]:
        """Was hier seitdem geschah, je Schritt Commit und Beschreibung; das Neueste zuerst."""
        steps: list[tuple[str, str]] = []
        for step in self._rows(
            *("reflog", "show", f"--max-count={REMEMBERED_STEPS}", "--date=unix"),
            *("--format=%H %gd %gs", "HEAD"),
        ):
            commit, _, rest = step.partition(" ")
            at, _, what = rest.partition(" ")
            if int(at.partition("{")[2].rstrip("}")) < since:
                break
            steps.append((commit, what))
        return steps

    def _rows(self, *arguments: str) -> list[str]:
        """Je Commit eine Zeile. Mit `-z`, denn in einem Titel kann alles stehen, woran
        `splitlines` trennt, und er kann fehlen."""
        listed = self._git(*arguments, "-z", "--no-show-signature", stripped=False)
        return [row for row in listed.split("\0") if row]

    def _git(self, *arguments: str, nothing: int = 0, stripped: bool = True) -> str:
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
            said = answer.read().decode("utf-8", errors="replace")
            return said.strip() if stripped else said
