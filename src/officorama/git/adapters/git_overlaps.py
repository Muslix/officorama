"""Wo zwei offene Branches oder Worktrees zusammenstoßen (docs/adr/0030).

Alles nur lesend. Was viel kostet, fragt es erst, wenn zwei wirklich dieselbe Datei nennen.
"""

import contextlib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

from officorama.git.adapters.git_places import decoded
from officorama.git.domain.repository import Overlap, Strand, Taken
from officorama.shared.git import run_git
from officorama.shared.git_command import GitError

type Files = frozenset[str]

STORAGE = (
    *("rev-parse", "--path-format=absolute"),
    *("--absolute-git-dir", "--git-path", "objects"),
)
"""Die Frage, wo ein Repo liegt und wo seine Objekte."""


@dataclass(frozen=True, slots=True)
class Work:
    strand: Strand
    tip: str | None
    """Der letzte Commit; `None`, wenn alles Committete schon im Hauptbranch ist."""
    open: Files = frozenset()
    """Was nicht committet ist. Ein neuer Ordner steht darin nur mit seinem Namen und `/`."""
    committed: Files = frozenset()
    folders: Files = frozenset()
    """Neue Ordner, in die niemand hineinsah, weil anderswo nichts darin liegt."""

    @property
    def files(self) -> Files:
        return self.open | self.committed


class Overlaps:
    def __init__(self, folder: Path, patience: float) -> None:
        self._folder = folder
        self._patience = patience
        self._answers: dict[tuple[str, ...], str] = {}
        """Was Git über zwei Commits sagt, gilt für immer. Gemerkt ist, was zuletzt gefragt war."""
        self._before: dict[tuple[str, ...], str] = {}

    def looked_at(self, main: str | None, works: Sequence[Work]) -> list[Work]:
        """Mit dem, was jeder geändert hat. Gehört vor `among`. `main` ist der letzte Commit des
        Hauptbranches; ohne ihn zählt nur Uncommittetes."""
        self._before, self._answers = self._answers, {}
        if main:
            works = [replace(work, committed=self._committed(main, work.tip)) for work in works]
        return [
            self._closer(work, frozenset[str]().union(*(o.files for o in works if o is not work)))
            for work in works
        ]

    def among(self, main: str | None, works: Sequence[Work]) -> tuple[Overlap, ...]:
        """`works` kommen aus `looked_at`."""
        found = (self._overlap(main, one, other) for one, other in combinations(works, 2))
        return tuple(each for each in found if each.conflicts or each.uncommitted)

    def taken(self, main: str, tip: str) -> Taken | None:
        """Ob alles davon im Hauptbranch steht. Fragt nichts, was `looked_at` nicht schon weiß."""
        fork = self._fork(main, tip)
        if fork == tip:
            return Taken.MERGED
        return Taken.BY_CONTENT if fork and not self._committed(main, tip) else None

    def _committed(self, main: str, tip: str | None) -> Files:
        """Wie `git diff --name-only main...<branch>`, ohne das, was in `main` schon genauso
        dasteht, etwa nach einem Squash. Hat der Branch mit `main` nichts gemeinsam (`gh-pages`),
        führt ihn niemand zusammen.
        """
        fork = self._fork(main, tip) if tip else ""
        if not tip or fork in ("", tip):
            return frozenset()
        return self._between(fork, tip) & self._between(main, tip)

    def _overlap(self, main: str | None, one: Work, other: Work) -> Overlap:
        mine, others = one.committed, other.committed
        fork = ""
        if one.files & other.files and main and one.tip and other.tip:
            fork = self._fork(one.tip, other.tip)
            if fork and self._fork(main, fork) != fork:
                # Der eine baut auf dem anderen auf: Was beide schon haben, stößt nicht zusammen.
                mine &= self._between(fork, one.tip)
                others &= self._between(fork, other.tip)
        uncommitted = (one.open & (other.open | others)) | (other.open & mine)
        conflicts, tried = mine & others, True
        if conflicts and one.tip and other.tip:
            found = self._conflicts(*sorted((one.tip, other.tip)))
            if found is None:
                tried = False
            else:
                conflicts = found
            for work, tip in ((one, one.tip), (other, other.tip)) if found else ():
                # Was bei einem nur noch so dasteht wie in `main`, ist dort fertig.
                conflicts -= self._between(fork, tip) - work.committed
        return Overlap(
            one.strand, other.strand, tuple(sorted(conflicts)), tuple(sorted(uncommitted)), tried
        )

    def _conflicts(self, one: str, other: str) -> Files | None:
        """Wo die beiden Commits zusammenstoßen; `None`, wenn Git es nicht sagt: Es ist älter als
        2.38, oder es dauert zu lange. Daran soll nicht alles andere hängen.
        """
        question = ("merge-tree", one, other)
        answer = self._before.get(question)
        if answer is None:
            try:
                answer = tried_merge(self._ask(*STORAGE), one, other, self._patience)
            except GitError:
                answer = ""
        self._answers[question] = answer
        tree, conflicts = merged(answer)
        return conflicts if tree else None

    def _closer(self, work: Work, elsewhere: Files) -> Work:
        """Sieht in neue Ordner genauer hin, wenn auch anderswo etwas darin liegt. Was nur ein
        Merge hereinholt, hat hier niemand geändert."""
        folders = [
            path
            for path in work.open
            if path.endswith("/") and any(_meets(path, other) for other in elsewhere)
        ]
        files = frozenset(path for path in work.open if not path.endswith("/"))
        if work.strand.worktree and folders:
            files |= self._inside(Path(work.strand.worktree), folders)
        if work.strand.worktree and files:
            files -= self._merged_in(Path(work.strand.worktree))
        unopened = frozenset(path for path in work.open if path.endswith("/")) - set(folders)
        return replace(work, open=files, folders=unopened)

    def _inside(self, worktree: Path, folders: Iterable[str]) -> Files:
        try:
            listed = self._git(
                *("ls-files", "--others", "--exclude-standard", "-z", "--"),
                *(f":(top,literal){folder}" for folder in folders),
                folder=worktree,
            )
        except GitError:
            # Sehr viele Dateien, die niemand committet. Daran soll nicht alles andere hängen.
            return frozenset()
        return _paths(listed)

    def _merged_in(self, worktree: Path) -> Files:
        """Mitten in einer Zusammenführung ist auch uncommittet, was nur von drüben kommt."""
        there = _coming_in(worktree)
        if not there:
            return frozenset()
        here = self._git("rev-parse", "--verify", "--quiet", "HEAD", folder=worktree).strip()
        differs = self._git(
            *("diff", "--name-only", "--no-renames", "--no-relative", "--no-ext-diff", "-z"),
            *(there, "--"),
            folder=worktree,
        )
        return self._between(here, there) - _paths(differs)

    def _fork(self, one: str, other: str) -> str:
        """Wo sich beide trennten; leer, wenn sie nichts gemeinsam haben."""
        return self._ask("merge-base", one, other).strip()

    def _between(self, one: str, other: str) -> Files:
        """Ohne Umbenennungen: So ist die alte Datei geändert und die neue auch."""
        options = ("-r", "--name-only", "--no-renames", "--no-relative", "-z")
        return _paths(self._ask("diff-tree", *options, one, other))

    def _ask(self, *question: str) -> str:
        if question not in self._answers:
            known = self._before.get(question)
            self._answers[question] = self._git(*question, nothing=1) if known is None else known
        return self._answers[question]

    def _git(self, *arguments: str, folder: Path | None = None, nothing: int = 0) -> str:
        answer = run_git(
            folder or self._folder, *arguments, patience=self._patience, nothing=nothing
        )
        return decoded(answer)


def tried_merge(storage: str, one: str, other: str, patience: float) -> str:
    """Führt zwei Commits zur Probe zusammen. Was `merged` liest; `storage` antwortet Git auf
    `STORAGE`. Wirft `GitError`.

    Was Git dabei schreibt, landet nie im Repo, sondern in einem eigenen Ordner, den es danach nicht
    mehr gibt. Der steht auch für den Ordner des Projekts: Sonst liefen dort Programme, die der
    Nutzer zum Zusammenführen eingerichtet hat.
    """
    repository, _, known = storage.partition("\n")
    with TemporaryDirectory(prefix="officorama-", ignore_cleanup_errors=True) as own:
        objects = Path(own) / "objects"
        objects.mkdir()
        answer = run_git(
            Path(own),
            *("merge-tree", "--write-tree", "--name-only", "--no-messages", "-z", one, other),
            patience=patience,
            nothing=1,
            places={
                "GIT_DIR": repository,
                "GIT_WORK_TREE": own,
                "GIT_OBJECT_DIRECTORY": str(objects),
                "GIT_ALTERNATE_OBJECT_DIRECTORIES": _quoted(known.removesuffix("\n")),
            },
        )
    return decoded(answer)


def merged(answer: str) -> tuple[str, Files]:
    """Der Baum, der herauskäme, und wo es zusammenstößt. Ohne Baum hat Git es nicht versucht."""
    tree, _, conflicts = answer.partition("\0")
    return tree, _paths(conflicts)


def _coming_in(worktree: Path) -> str:
    """Welcher Commit gerade hereingeholt wird, sonst leer. Das sagt schon eine Datei; Git zu fragen
    hieße, in jeder Runde je Worktree ein Programm zu starten.
    """
    place = worktree / ".git"
    with contextlib.suppress(OSError):
        if place.is_file():  # In einem Worktree steht darin nur, wo seine Angaben liegen.
            place = worktree / place.read_text(encoding="utf-8").removeprefix("gitdir:").strip()
        return (place / "MERGE_HEAD").read_text(encoding="utf-8").partition("\n")[0]
    return ""


def _quoted(folder: str) -> str:
    """Ohne Anführungszeichen trennt Git dort an jedem `:`, unter Windows an jedem `;`."""
    escaped = folder.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _meets(folder: str, other: str) -> bool:
    return other.startswith(folder) or (other.endswith("/") and folder.startswith(other))


def _paths(listed: str) -> Files:
    """Ein Ordner darin ist ein fremdes Repo."""
    return frozenset(path for path in listed.split("\0") if path and not path.endswith("/"))
