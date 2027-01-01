"""Fragt das Git eines Projekts (docs/spec.md, 3.4)."""

import contextlib
import re
from collections.abc import Callable, Collection, Generator, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

from officorama.git.adapters.git_branches import Branches
from officorama.git.adapters.git_drift import Drifts
from officorama.git.adapters.git_overlaps import Overlaps, Work
from officorama.git.adapters.git_places import (
    HEADS,
    PATIENCE,
    Place,
    Survey,
    below,
    branches_in,
    decoded,
    survey,
    without_others,
)
from officorama.git.adapters.git_reach import Reaches
from officorama.git.domain.branches import CommitContent, FileChange, Overview
from officorama.git.domain.drift import Arrival, Drift
from officorama.git.domain.reach import Tip, Whereabouts
from officorama.git.domain.repository import (
    Commit,
    Repository,
    Strand,
    Taken,
    Touched,
    Worktree,
)
from officorama.git.ports.project import Project, UnreadableError
from officorama.shared.git import run_git
from officorama.shared.git_command import GitError, NoRepositoryError
from officorama.shared.language import sentence

REMEMBERED_STEPS = 1000
"""So weit zurück lesen wir, was in einem Worktree geschah. Das reicht für zwei Tage."""

_MADE_HERE = re.compile(
    r"(?:commit|cherry-pick|revert|am)\b|[^:]*\((?:pick|reword|edit|squash|fixup|continue)\):"
)
"""Schritte, mit denen ein Commit entsteht. Bei den anderen kommt man nur bei einem vorbei, den es
schon gab: `checkout`, `reset`, `merge …: Fast-forward`, `rebase (start)`."""


@dataclass(frozen=True, slots=True)
class _History:
    """Was sich nur ändert, wenn sich ein Branch bewegt."""

    commits: tuple[Commit, ...]
    unpushed: Mapping[str, int]
    """Je Ordner eines Worktrees."""
    unmerged: Mapping[str, str]
    """Je Branch, der noch nicht im Hauptbranch ist, sein letzter Commit."""


class GitProject(Project):
    def __init__(self, folder: Path, now: Callable[[], datetime]) -> None:
        self._folder = folder
        self._now = now
        self._known: tuple[object, _History] | None = None
        """Woran man merkt, dass sich nichts bewegt hat, und was dann noch gilt."""
        self._overlaps = Overlaps(folder, PATIENCE)
        self._branches = Branches(folder)
        self._drifts = Drifts(folder)
        self._reaches = Reaches(folder)

    def read(self, since: datetime) -> Repository | None:
        asked = self._now()
        try:
            return self._read(asked, since, survey(self._folder))
        except NoRepositoryError as error:
            # Dasselbe meldet Git, wenn es `.git` findet, aber nichts damit anfangen kann.
            if any((folder / ".git").exists() for folder in (self._folder, *self._folder.parents)):
                raise UnreadableError(sentence("git.damaged")) from error
            return None
        except GitError as error:
            raise UnreadableError(error.why) from error

    def overview(self, count: int) -> Overview:
        with _told():
            return self._branches.overview(survey(self._folder), count)

    def content(self, commit: str) -> CommitContent:
        with _told():
            return self._branches.content(commit)

    def change(self, commit: str, path: str) -> FileChange:
        with _told():
            return self._branches.change(commit, path)

    def picture(self, commit: str, path: str) -> bytes:
        with _told():
            return self._branches.picture(commit, path)

    def drift(self, branches: Collection[str]) -> Drift | None:
        with _told():
            return self._drifts.drift(survey(self._folder), branches)

    def arrivals(self, branch: str, since: str | None, until: str) -> tuple[Arrival, ...]:
        with _told():
            return self._drifts.arrivals(survey(self._folder), branch, since, until)

    def holds(self, branch: str, commit: str) -> bool:
        with _told():
            return self._drifts.holds(survey(self._folder), branch, commit)

    def reached(self, tips: Collection[Tip]) -> Mapping[Tip, Whereabouts]:
        with _told():
            return self._reaches.reached(survey(self._folder), tips)

    def origin(self) -> str | None:
        with _told():
            # `remote get-url` rechnet mit `insteadOf`, ein bloßes `config` nicht.
            names = run_git(self._folder, "remote", patience=PATIENCE).decode().split()
            if "origin" not in names:
                return None
            said = run_git(self._folder, "remote", "get-url", "origin", patience=PATIENCE)
            return said.decode(errors="replace").strip()

    def _read(self, asked: datetime, since: datetime, found: Survey) -> Repository:
        inner, docs, places, main = found.inner, found.docs, found.places, found.main
        signs = (found, since)
        if self._known is None or self._known[0] != signs:
            history = _History(
                commits=tuple(self._commits(places, since, docs)),
                unpushed=self._unpushed(places) if found.remotes else {},
                unmerged=self._branches.unmerged(main) if main else {},
            )
            self._known = (signs, history)
        history = self._known[1]
        changed = {place: self._changed(place, places) for place in places}
        base = found.tips[main] if main else None
        works = self._overlaps.looked_at(base, _works(changed, history.unmerged, main))
        overlaps = self._overlaps.among(base, works)

        def taken(tip: str) -> Taken | None:
            if base is None:  # pragma: no cover (ohne Hauptbranch fragt niemand)
                return None
            # Hat die Git-Ansicht genauer hingesehen, gilt das auch hier.
            return self._overlaps.taken(base, tip) or self._branches.taken(base, tip)

        return Repository(
            asked=asked,
            worktrees=tuple(
                Worktree(
                    place.folder,
                    place.main,
                    len(paths),
                    below(docs, paths),
                    history.unpushed.get(place.folder, 0),
                )
                for place, paths in changed.items()
            ),
            commits=history.commits,
            overlaps=tuple(
                replace(found, conflicts=conflicts, uncommitted=uncommitted)
                for found in overlaps
                for conflicts in (below(inner, found.conflicts),)
                for uncommitted in (below(inner, found.uncommitted),)
                if conflicts or uncommitted
            ),
            touched=tuple(
                Touched(work.strand, committed, uncommitted)
                for work in works
                for committed in (frozenset(below(inner, [*work.committed])),)
                for uncommitted in (frozenset(below(inner, [*work.open, *work.folders])),)
                if committed or uncommitted
            ),
            branches=branches_in(found, history.unmerged, taken),
            sign=found.sign,
        )

    def _changed(self, place: Place, places: Sequence[Place]) -> tuple[str, ...]:
        """Was dort nicht committet ist."""
        listed = run_git(
            Path(place.folder),
            *("status", "--porcelain", "-z", "--untracked-files=normal", "--no-renames"),
            *("--", ".", *without_others(place, places)),
            patience=PATIENCE,
        )
        # Vor jedem Pfad stehen zwei Zeichen für den Zustand und ein Leerzeichen.
        return tuple(entry[3:] for entry in decoded(listed).split("\0") if entry)

    def _commits(self, places: Sequence[Place], since: datetime, docs: str) -> Iterator[Commit]:
        written = self._git(
            *("log", "--branches", *(place.head for place in places if place.head)),
            *("--no-merges", f"--since={since.isoformat()}", "--format=%x01%H%x00%at%x00%s"),
            *("--name-only", "-z", "--no-renames", "--no-relative", "--no-show-signature"),
        )
        made_in = {
            commit: place.folder
            for place in places
            if place.head and not place.main
            for commit in self._made_in(place)
        }
        for entry in written.split("\x01")[1:]:
            commit, at, title, *paths = entry.split("\0")
            yield Commit(
                id=commit,
                at=datetime.fromtimestamp(int(at), UTC),
                title=title,
                # Vor dem ersten Pfad steht noch ein Zeilenumbruch.
                docs=below(docs, [path.removeprefix("\n") for path in paths]),
                worktree=made_in.get(commit),
            )

    def _made_in(self, place: Place) -> Iterator[str]:
        """Auch wenn der Branch längst im Hauptbranch ist: Der Worktree führt darüber Buch."""
        steps = run_git(
            Path(place.folder),
            *("reflog", "show", f"--max-count={REMEMBERED_STEPS}", "--format=%H %gs", "HEAD"),
            patience=PATIENCE,
        )
        for step in decoded(steps).splitlines():
            commit, _, what = step.partition(" ")
            if _MADE_HERE.match(what):
                yield commit

    def _unpushed(self, places: Sequence[Place]) -> dict[str, int]:
        main = [place.head for place in places if place.main and place.head]
        return {
            place.folder: int(
                self._git(
                    *("rev-list", "--count", place.head, "--not", "--remotes"),
                    *(() if place.main else main),
                )
            )
            for place in places
            if place.head
        }

    def _git(self, *arguments: str) -> str:
        return decoded(run_git(self._folder, *arguments, patience=PATIENCE))


@contextlib.contextmanager
def _told() -> Generator[None]:
    try:
        yield
    except GitError as error:
        raise UnreadableError(error.why) from error


def _works(
    changed: Mapping[Place, tuple[str, ...]], unmerged: Mapping[str, str], main: str | None
) -> list[Work]:
    """Zuerst die Worktrees, dann die Branches, die in keinem liegen."""
    works: list[Work] = []
    for place, paths in changed.items():
        branch = None if place.branch in (None, main) else place.branch
        tip = unmerged.get(branch) if branch else place.head
        strand = Strand(branch and branch.removeprefix(HEADS), place.folder)
        works.append(Work(strand, tip, frozenset(paths)))
    checked_out = {place.branch for place in changed}
    return works + [
        Work(Strand(branch.removeprefix(HEADS)), tip)
        for branch, tip in unmerged.items()
        if branch not in checked_out
    ]
