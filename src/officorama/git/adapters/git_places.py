"""Welche Worktrees ein Repo hat und wo Git was meldet. Das brauchen alle, die es fragen."""

import contextlib
import hashlib
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from officorama.git.domain.repository import Branch, Taken
from officorama.shared.git import run_git

PATIENCE = 8.0
"""Sekunden für einen Aufruf. Mit dem Aufräumen danach bleibt er unter zehn."""
HEADS = "refs/heads/"
REMOTES = "refs/remotes/"
MAIN = (f"{HEADS}main", f"{HEADS}master")
"""So heißt der Hauptbranch, der erste, den es gibt."""
OURS = ("officorama-merge-", "teambuero-merge-")
"""So beginnt der Ordner, in dem das Büro selbst zusammenführt, und so begann er vor der
Umbenennung. Er gehört nicht zum Team."""


@dataclass(frozen=True, slots=True)
class Place:
    folder: str
    head: str | None
    """`None`, solange es noch keinen Commit gibt."""
    main: bool
    branch: str | None = None
    """Mit `refs/heads/`; `None`, wenn dort keiner ausgecheckt ist."""
    lost: bool = False
    """Der Ordner ist gelöscht, dort liegt nichts mehr."""


@dataclass(frozen=True, slots=True)
class Survey:
    """Was jede Lesung zuerst wissen muss."""

    inner: str
    """Vom Repo zum Ordner des Projekts, mit `/` am Ende; meistens leer."""
    places: tuple[Place, ...]
    lost: tuple[Place, ...]
    """Worktrees, deren Ordner gelöscht ist."""
    tips: Mapping[str, str]
    """Zu jedem Branch, jedem von drüben und jeder Marke der letzte Commit."""
    remotes: bool
    """Ob es eine Gegenstelle gibt."""

    @property
    def main(self) -> str | None:
        return next((name for name in MAIN if name in self.tips), None)

    @property
    def sign(self) -> str:
        """Ist es dasselbe, hat sich nichts bewegt."""
        facts = (self.inner, self.places, self.lost, sorted(self.tips.items()), self.remotes)
        return hashlib.sha256(repr(facts).encode()).hexdigest()[:16]

    @property
    def docs(self) -> str:
        return f"{self.inner}docs/"


def survey(folder: Path) -> Survey:
    """Wirft `GitError`, ohne Git `NoRepositoryError`."""

    def git(*arguments: str) -> str:
        return decoded(run_git(folder, *arguments, patience=PATIENCE))

    inner = git("rev-parse", "--show-prefix").strip()
    places = [
        place if place.lost or place.branch or not place.head else on_its_branch(place)
        for place in places_in(git("worktree", "list", "--porcelain", "-z"))
        if not Path(place.folder).name.startswith(OURS)
    ]
    refs = git("for-each-ref", "--format=%(objectname) %(refname)")
    tips = dict(line.split(" ", 1)[::-1] for line in refs.splitlines())
    # Ohne Branch von drüben kann es trotzdem eine Gegenstelle geben, zu der noch nichts ging.
    remotes = any(name.startswith(REMOTES) for name in tips) or bool(git("remote"))
    return Survey(
        inner,
        tuple(place for place in places if not place.lost),
        tuple(place for place in places if place.lost),
        tips,
        remotes,
    )


def branches_in(
    found: Survey, unmerged: Collection[str], taken: Callable[[str], Taken | None]
) -> tuple[Branch, ...]:
    """Alle außer dem Hauptbranch, danach die Worktrees ohne Branch. `unmerged` sind die, deren
    Commits dem Hauptbranch fehlen; `taken` sagt zu einem Commit, ob er trotzdem dort ankam."""
    main = found.main
    seats = {place.branch: place for place in (*found.lost, *found.places) if place.branch}

    def arrived(name: str, tip: str) -> Taken | None:
        if main is None:
            return None
        return taken(tip) if name in unmerged else Taken.MERGED

    branches = [
        Branch(
            name.removeprefix(HEADS),
            tip,
            seat.folder if seat else None,
            lost=bool(seat and seat.lost),
            taken=arrived(name, tip),
        )
        for name, tip in found.tips.items()
        if name.startswith(HEADS) and name != main
        for seat in (seats.get(name),)
    ]
    return (
        *branches,
        *(
            Branch(None, place.head, place.folder, taken=taken(place.head) if main else None)
            for place in found.places
            if place.head and not place.branch
        ),
    )


def places_in(listed: str) -> Iterator[Place]:
    """Ein leerer Eintrag trennt zwei Worktrees, der erste ist der Hauptordner."""
    for index, block in enumerate(listed.split("\0\0")):
        facts: dict[str, str] = {}
        for line in block.split("\0"):
            name, _, value = line.partition(" ")
            if name:
                facts[name] = value
        if facts and "bare" not in facts:  # Dann gibt es keinen Hauptordner.
            head = facts["HEAD"]
            yield Place(
                facts["worktree"],
                head if head.strip("0") else None,
                main=index == 0,
                branch=facts.get("branch"),
                lost="prunable" in facts,
            )


def on_its_branch(place: Place) -> Place:
    """Mitten in einem Rebase ist keiner ausgecheckt. Gearbeitet wird trotzdem an diesem."""
    folder = Path(place.folder)
    notes = ("rebase-merge/head-name", "rebase-apply/head-name")
    asked = [option for note in notes for option in ("--git-path", note)]
    for path in decoded(run_git(folder, "rev-parse", *asked, patience=PATIENCE)).splitlines():
        with contextlib.suppress(OSError):
            name = (folder / path).read_text(encoding="utf-8").strip()
            return replace(place, branch=name) if name.startswith(HEADS) else place
    return place


def without_others(place: Place, places: Sequence[Place]) -> Iterator[str]:
    """Worktrees liegen oft im Hauptordner. Ignoriert das Projekt sie nicht, hält Git sie dort für
    neue Dateien. Was in ihnen offen ist, steht schon bei ihnen selbst.
    """
    beginning = f"{place.folder}/"
    for other in places:
        # Windows unterscheidet Groß- und Kleinschreibung nicht.
        if other.folder[: len(beginning)].casefold() == beginning.casefold():
            yield f":(exclude,top,literal){other.folder[len(beginning) :]}"


def below(folder: str, paths: Sequence[str]) -> tuple[str, ...]:
    return tuple(path.removeprefix(folder) for path in paths if path.startswith(folder))


def decoded(output: bytes) -> str:
    return output.decode("utf-8", errors="replace")
