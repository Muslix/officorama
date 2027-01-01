"""Ein Büro, dessen Hauptbranch weitergeht. Git steht im Speicher, alles andere sind die echten
Regeln (docs/adr/0066)."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, override

from officorama.board.domain.card import Texts
from officorama.board.domain.catching_up import CatchUp
from officorama.buero.application.branching import Branching
from officorama.buero.application.catching_up import CatchingUp
from officorama.buero.application.heralding import Heralding
from officorama.buero.application.trailing import Trailing
from officorama.buero.domain.catching import OfficeCatching
from officorama.buero.domain.catching_up import Turn
from officorama.buero.domain.readings import Checkout, Condition, Office
from officorama.buero.domain.state import Readings
from officorama.buero.ports.branches import GitBook
from officorama.buero.ports.steps import StepNotes
from officorama.git.domain.branches import (
    BranchState,
    CommitContent,
    FileChange,
    Outcome,
    Overview,
    RepositoryError,
    Trial,
)
from officorama.git.domain.drift import Arrival, Drift, Lag, Newest
from officorama.git.domain.reach import Tip, Whereabouts
from officorama.git.domain.repository import Branch, Commit, Repository, Worktree
from officorama.shared.language import sentence
from tests.unit.offices import NOON
from tests.unit.test_dispatching import World

HOME = "D:\\Hafen"


@dataclass
class Line:
    """Ein Branch: was er ändert, und bis wohin er den Hauptbranch hat."""

    files: set[str] = field(default_factory=set[str])
    has: int = 0
    conflicts: tuple[str, ...] = ()
    unrelated: bool = False
    taken: bool = False
    """Beim neuesten Hauptbranch ist er schon angekommen."""
    maker: str | None = None
    """Die Person, die ihn machte."""


class FakeGit(GitBook):
    def __init__(self) -> None:
        self.landed: list[Arrival] = [Arrival("m0", "Anfang", ())]
        self.lines: dict[str, Line] = {}
        self.places: dict[str, str] = {}
        """Je Worktree sein Branch."""
        self.broken = False
        self.headless = False
        """Es gibt keinen Hauptbranch."""
        self.asked = 0
        self.reaches: dict[str, Whereabouts] = {}
        """Je Commit, ob er im Hauptbranch ist."""

    def lands(self, title: str, *files: str) -> str:
        commit = f"m{len(self.landed)}aaaaaaaa"
        self.landed.append(Arrival(commit, title, files))
        return commit

    def branch(self, name: str, *files: str, behind: int = 0, **values: Any) -> None:
        self.lines[name] = Line(set(files), len(self.landed) - behind, **values)

    def catches_up(self, name: str) -> None:
        self.lines[name] = replace(self.lines[name], has=len(self.landed), conflicts=())

    def checkout(self) -> Checkout:
        worktrees = (Worktree(HOME, main=True), *(Worktree(_folder(each)) for each in self.places))
        lying = {name: _folder(place) for place, name in self.places.items()}
        branches = tuple(Branch(each, f"t-{each}", lying.get(each)) for each in self.lines)
        sign = repr((self.landed, self.lines, self.places, self.reaches))
        repository = Repository(NOON, worktrees, branches=branches, sign=sign)
        makers = {f"t-{name}": (line.maker,) for name, line in self.lines.items() if line.maker}
        return Checkout(repository, makers)

    @override
    def overview(self, office: Office, count: int) -> Overview:
        self._answers()
        states = (
            BranchState(
                branch,
                Commit(branch.tip, NOON, "Arbeit"),
                ahead=1,
                behind=self._behind(line := self.lines[branch.name or ""]),
                trial=_trial(line),
                lag=self._lag(line),
            )
            for branch in self.checkout().repository.branches
        )
        newest = Commit(self.landed[-1].commit, NOON, "Neu")
        return Overview(BranchState(Branch("main", newest.id, HOME), newest), tuple(states))

    @override
    def content(self, office: Office, commit: str) -> CommitContent:
        raise NotImplementedError

    @override
    def change(self, office: Office, commit: str, path: str) -> FileChange:
        raise NotImplementedError

    @override
    def picture(self, office: Office, commit: str, path: str) -> bytes:
        raise NotImplementedError

    @override
    def drift(self, office: Office, branches: Collection[str]) -> Drift | None:
        self._answers()
        if self.headless:
            return None
        lags = {name: self._lag(line) for name, line in self.lines.items() if name in branches}
        return Drift(Newest("main", self.landed[-1].commit), lags)

    @override
    def arrivals(
        self, office: Office, branch: str, since: str | None, until: str
    ) -> tuple[Arrival, ...]:
        self._answers()
        order = [each.commit for each in self.landed]
        first = order.index(since) + 1 if since else 0
        line = self.lines[branch]
        return tuple(
            replace(each, files=shared)
            for each in self.landed[max(first, line.has) : order.index(until) + 1]
            if (shared := tuple(sorted(line.files.intersection(each.files))))
        )

    @override
    def holds(self, office: Office, branch: str, commit: str) -> bool:
        self._answers()
        return [each.commit for each in self.landed].index(commit) < self.lines[branch].has

    @override
    def reached(self, office: Office, tips: Collection[Tip]) -> Mapping[Tip, Whereabouts]:
        self._answers()
        return {tip: self.reaches.get(tip.commit, Whereabouts()) for tip in tips}

    def _lag(self, line: Line) -> Lag:
        return Lag(self._behind(line), line.conflicts, line.taken, line.unrelated)

    def _behind(self, line: Line) -> int:
        return len(self.landed) - line.has

    def _answers(self) -> None:
        self.asked += 1
        if self.broken:
            raise RepositoryError(sentence("git.no_repository"))


def _folder(place: str) -> str:
    return f"{HOME}\\.claude\\worktrees\\{place}"


def _trial(line: Line) -> Trial:
    if line.unrelated:
        return Trial(Outcome.UNRELATED)
    if line.conflicts:
        return Trial(Outcome.CONFLICT, line.conflicts)
    return Trial(Outcome.CLEAN)


class Notes(StepNotes):
    """Was für den Einstieg jeder Person dasteht."""

    def __init__(self) -> None:
        self.steps: dict[str, CatchUp | None] = {}
        self.full = False
        self.written = 0

    def note(self, person: str, step: CatchUp | None) -> None:
        if self.full:
            raise PermissionError
        self.written += 1
        self.steps[person] = step


class Quay(World):
    """Das Büro „hafen“ mit Git. `a` (Spiel) sitzt im Hauptordner, bis der Test sie umsetzt."""

    def __init__(self, folder: Path) -> None:
        self.git = FakeGit()
        self.notes = Notes()
        super().__init__(folder)

    @override
    def restart(self) -> None:
        super().restart()
        self.trailing = Trailing(self.git, self.readings, self.notes)
        self.heralding = Heralding(
            self.git, self.trailing, self.commands, self.readings, self.clock
        )
        branching = Branching(self.git, self.readings, self.clock, lambda: None)
        self.catching = CatchingUp(
            self.git, branching, self.board, self.commands, self.readings, self.clock
        )

    @override
    def readings(self) -> Readings:
        found = super().readings()
        return replace(found, checkouts={"hafen": self.git.checkout()})

    def sits(self, who: str, branch: str, *files: str, role: str | None = "Spiel") -> None:
        """`who` arbeitet in einem eigenen Worktree an diesem Branch."""
        self.git.branch(branch, *files)
        self.git.places[branch] = branch
        self.comes(who, role, folder=f"{_folder(branch)}\\game", condition=Condition.WORKING)

    def chooses(self, **values: Any) -> None:
        self.office = replace(self.office, catching=OfficeCatching(**values))

    # Hinweise

    def round(self, seconds: float = 5) -> None:
        self.later(seconds)
        self.trailing.look()
        self.heralding.tend()

    def gathers(self) -> None:
        """Lang genug, dass aus allem ein Hinweis wird."""
        self.round()
        self.round(60)

    def hints(self, who: str) -> list[str]:
        return [each.text for each in self.letters(who) if each.quiet]

    # Aufholen

    def old(self, name: str, role: str | None = "Spiel", *, waiting: int = 0, **values: Any) -> str:
        """Ein Branch, an dem niemand mehr arbeitet. Er gehört zu einer Karte für `role`, und auf
        die warten `waiting` weitere."""
        card = self.add(name, role)
        for each in range(waiting):
            self.add(role="Ton", texts=Texts(f"{name} {each}", needs=(card,)))
        branch = f"karte-{card}-{name}"
        self.git.branch(branch, **({"behind": 40} | values))
        return branch

    def queue(self) -> list[tuple[str, str, str | None]]:
        return [
            (turn.branch, turn.stage.value, turn.hitch and turn.hitch.value)
            for turn in self.turns()
        ]

    def turns(self) -> tuple[Turn, ...]:
        return self.catching.shown().get("hafen", ())
