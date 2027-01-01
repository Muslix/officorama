"""Legt einen Worktree mit eigenem Branch an, damit Sitzungen einander nicht in die Quere kommen
(docs/adr/0083-eigener-ordner-je-karte.md). Nie mit `--force`: Weg kommt nur, worin noch nichts
liegt."""

import contextlib
import shutil
from collections.abc import Callable, Collection
from dataclasses import dataclass
from itertools import count
from pathlib import Path
from threading import Lock

from officorama.git.adapters.git_bench import ANSWER, TRANSFER, good, writable, writing
from officorama.git.adapters.git_drift import Drifts
from officorama.git.adapters.git_places import (
    HEADS,
    PATIENCE,
    REMOTES,
    Place,
    Survey,
    decoded,
    survey,
)
from officorama.git.domain.drift import Drift
from officorama.git.domain.ground import Ground, GroundError
from officorama.git.domain.merging import MergeError
from officorama.shared.git import run_git
from officorama.shared.git_command import GitError
from officorama.shared.language import sentence

PLACE = Path(".claude", "worktrees")
"""Dort legt auch Claude Code seine an, und nur dort erkennt das Büro die Protokolle wieder."""
OURS = "officorama: worktree"
"""Steht im Verlauf des Branches. Daran erkennt das Büro auch nach einem Neustart, was es selbst
anlegte."""
ORIGIN = "origin/"
_THERE = f"{REMOTES}{ORIGIN}"


@dataclass(frozen=True, slots=True)
class _Empty:
    """Ein Ordner, den das Büro anlegte und in dem niemand begann."""

    folder: str
    branch: str
    tip: str


class GitGrounds:
    """Aus jedem Thread."""

    def __init__(self, patience: float = TRANSFER) -> None:
        """`patience`: Sekunden für alle Dateien des Projekts."""
        self._patience = patience
        self._lock = Lock()
        """Zwei Klicks zugleich: Der zweite soll den Branch des ersten sehen."""

    def lay(
        self, project: str, name: str, mine: Callable[[str], bool], used: Collection[str] = ()
    ) -> Ground:
        """Ein neuer Branch `name` vom neuesten Hauptbranch, den dieser PC kennt. Ist der Name
        vergeben, bekommt er eine Nummer. `mine` erkennt Branches zu derselben Arbeit: Steht davon
        etwas noch nicht im Hauptbranch, legt es keinen zweiten daneben. Begann dort noch niemand,
        nimmt es den von damals wieder. `used`: die Ordner, in denen jemand sitzt. Wirft
        `GroundError`."""
        folder = Path(project)
        with self._lock:
            try:
                found = survey(folder)
                theirs = _of_the_same(found, mine)
                drift = Drifts(folder).drift(found, theirs)
                empty = _laid(found, theirs, folder / PLACE, used)
            except GitError as error:
                raise GroundError(error.why) from None
            if drift is None:
                raise GroundError(sentence("ground.no_main"))
            again = empty[0] if empty else None
            _refuse_a_second([each for each in theirs if not again or each != again.branch], drift)
            if again:
                return self._again(project, again, found, drift.main.commit)
            place = folder / PLACE
            if place.resolve() != folder.resolve() / PLACE:
                raise GroundError(sentence("ground.elsewhere"))
            root = _claimed(name, found, place)
            begins = str(root / found.inner)
            ground = Ground(project, str(root), begins, root.name, drift.main.commit)
            self._fill(ground)
            return ground

    def _again(self, project: str, seat: _Empty, found: Survey, newest: str) -> Ground:
        """Der Start von damals scheiterte erst im Fenster. Mitgenommen wird nur, was seitdem im
        Hauptbranch dazukam."""
        if seat.tip != newest:
            try:
                forward = ("merge", "--quiet", "--ff-only", newest)
                good(writing(Path(seat.folder), self._patience, None, *forward))
            except MergeError:
                raise GroundError(sentence("ground.exists", branch=seat.branch)) from None
        root = Path(seat.folder)
        return Ground(
            project, str(root), str(root / found.inner), seat.branch, newest, is_new=False
        )

    def _fill(self, ground: Ground) -> None:
        """Der leere Ordner gehört schon uns. Auch der Branch entsteht für sich: Nur wenn Git ihn
        gerade neu anlegte, darf er wieder weg."""
        folder, branch = Path(ground.project), ground.branch
        try:
            # Leer am Ende: Es darf ihn noch nicht geben.
            new = ("update-ref", "--create-reflog", "-m", OURS, f"{HEADS}{branch}", ground.commit)
            good(writing(folder, ANSWER, None, *new, ""))
        except MergeError as error:
            _drop_folder(ground)
            raise GroundError(error.why) from None
        try:
            add = ("worktree", "add", "--quiet", ground.folder, branch)
            good(writing(folder, self._patience, None, *add))
        except MergeError as error:
            # Brach es ab, hält Git den halben Ordner noch für gesperrt.
            with contextlib.suppress(MergeError):
                writing(folder, ANSWER, None, "worktree", "unlock", ground.folder)
            _drop_folder(ground)
            _drop_worktree(ground)
            if Path(ground.folder).exists():  # Unter Windows hält ihn vielleicht noch jemand offen.
                left = sentence("ground.left", why=error.why, folder=ground.folder)
                raise GroundError(left) from None
            raise GroundError(error.why) from None

    def clear(self, ground: Ground) -> None:
        """Dort begann doch niemand. Liegt schon etwas darin, bleibt alles stehen, und auch ein
        Ordner von einem früheren Versuch: Vielleicht wurde dort schon etwas eingerichtet."""
        with self._lock:
            if ground.is_new:
                _drop_worktree(ground)


def _drop_folder(ground: Ground) -> None:
    """Nur, solange noch niemand dort war."""
    shutil.rmtree(ground.folder, onexc=writable)


def _drop_worktree(ground: Ground) -> None:
    """Nur diesen einen, und nur, wenn nichts darin liegt. `git worktree prune` vergäße auch alle
    anderen, deren Ordner gerade fehlt, etwa auf einer abgezogenen Platte."""
    project, ref = Path(ground.project), f"{HEADS}{ground.branch}"
    with contextlib.suppress(MergeError):
        writing(project, ANSWER, None, "worktree", "remove", ground.folder)
        if not Path(ground.folder).exists():
            # Nur, solange er noch dort steht, wo er begann.
            writing(project, ANSWER, None, "update-ref", "-d", ref, ground.commit)


def _of_the_same(found: Survey, mine: Callable[[str], bool]) -> list[str]:
    """Erst die von hier, dann die auf der Gegenstelle: Die kann es hier schon nicht mehr geben."""
    here = [name.removeprefix(HEADS) for name in found.tips if name.startswith(HEADS)]
    there = [name.removeprefix(REMOTES) for name in found.tips if name.startswith(_THERE)]
    return [
        *(name for name in here if mine(name)),
        *(name for name in there if mine(name.removeprefix(ORIGIN))),
    ]


def _laid(
    found: Survey, theirs: Collection[str], place: Path, used: Collection[str]
) -> list[_Empty]:
    """Eigene Ordner des Büros, in denen nichts liegt, noch nie etwas entstand und niemand sitzt."""
    return [
        _Empty(each.folder, name, found.tips[each.branch])
        for each in found.places
        if each.branch
        and (name := each.branch.removeprefix(HEADS)) in theirs
        and name == Path(each.folder).name
        and Path(each.folder).parent.resolve() == place.resolve()
        and not any(Path(one).resolve().is_relative_to(Path(each.folder).resolve()) for one in used)
        and _never_began(each)
    ]


def _never_began(place: Place) -> bool:
    def git(*arguments: str) -> str:
        return decoded(run_git(Path(place.folder), *arguments, patience=PATIENCE))

    # Das Neueste zuerst. Ohne Verlauf ist nicht zu sagen, ob dort schon jemand war.
    *since, first = [
        "",
        *git("reflog", "show", "--format=%gs", f"{place.branch}", "--").splitlines(),
    ]
    return (
        first == OURS
        and all(each.endswith(": Fast-forward") for each in since if each)
        and not git("status", "--porcelain", "--untracked-files=normal")
    )


def _refuse_a_second(theirs: list[str], drift: Drift) -> None:
    for branch in theirs:
        if not drift.lags[branch].taken:
            raise GroundError(sentence("ground.exists", branch=branch))


def _claimed(name: str, found: Survey, place: Path) -> Path:
    """Ein leerer Ordner, den es eben noch nicht gab: Kommt jemand zuvor, bleibt seiner stehen."""
    try:
        place.mkdir(parents=True, exist_ok=True)
        names = (name if number == 1 else f"{name}-{number}" for number in count(1))
        roots = (place / each for each in names if not _is_taken(each, found))
        return next(root for root in roots if _is_new(root))
    except OSError as error:
        why = error.strerror or type(error).__name__
        raise GroundError(sentence("ground.no_folder", why=why)) from None


def _is_taken(name: str, found: Survey) -> bool:
    return f"{HEADS}{name}" in found.tips or f"{_THERE}{name}" in found.tips


def _is_new(root: Path) -> bool:
    try:
        root.mkdir()
    except FileExistsError:
        return False
    return True
