"""Wem ein Branch gehört und ob ihn noch jemand braucht (docs/adr/0041-git-ansicht.md).

Git sagt, wie ein Branch zum Hauptbranch steht. Hier kommt dazu, wer dort arbeitet.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from hashlib import sha256

from officorama.buero.domain.catching import AFTER
from officorama.buero.domain.commits import (
    card_in,
    card_of_branch,
    credited,
    inside,
    is_working_there,
    seated,
)
from officorama.buero.domain.readings import Checkout, Person
from officorama.git.domain.branches import BranchState, Logged, Overview
from officorama.git.domain.repository import Branch, Commit, Worktree
from officorama.team.domain.team import Role


class Standing(StrEnum):
    WORKING = "arbeit"
    """Dort läuft eine Sitzung, oder etwas ist nicht committet. Auch der Hauptordner ohne Branch:
    Ihn braucht das Projekt immer."""
    WAITING = "wartet"
    """Niemand arbeitet mehr daran, und im Hauptbranch fehlt es noch."""
    DONE = "fertig"
    """Alles ist im Hauptbranch, und niemand braucht ihn mehr."""


@dataclass(frozen=True, slots=True)
class GitInBrief:
    """Was der Bildschirm an der Wand zeigt."""

    open: int
    """Alle Branches außer denen, die weg können."""
    sign: str
    """Ändert sich, sobald die Ansicht etwas anderes zeigen würde."""
    connected: bool = False
    """Ob das Büro GitHub oder Forgejo fragen darf."""


@dataclass(frozen=True, slots=True)
class Maker:
    """Beide `None` heißt: das Team."""

    person: Person | None = None
    role: Role | None = None

    @property
    def name(self) -> str | None:
        return self.person.name if self.person else self.role and self.role.name


@dataclass(frozen=True, slots=True)
class BranchRow:
    state: BranchState
    standing: Standing
    maker: Maker
    present: bool
    """In seinem Worktree läuft gerade eine Sitzung."""
    place: Worktree | None
    """Sein Worktree; `None`, wenn er in keinem liegt oder der Ordner fehlt."""
    card: int | None


@dataclass(frozen=True, slots=True)
class CommitRow:
    logged: Logged
    maker: Maker
    card: int | None
    """Die Nummer, die der Commit nennt. Ob es die Karte gibt, weiß das Board."""
    tips: tuple[str, ...] = ()
    """Die Branches, die hier enden."""


@dataclass(frozen=True, slots=True)
class GitView:
    main: BranchState | None
    main_folder: Worktree | None
    """`None`, solange das Büro ihn noch nicht gelesen hat."""
    rows: tuple[BranchRow, ...]
    commits: tuple[CommitRow, ...]
    more: bool
    after: int = AFTER
    """Fehlen einem Branch mehr Commits, soll er aufholen."""


def in_brief(checkout: Checkout, people: Sequence[Person]) -> GitInBrief:
    """`people` sind die des Büros."""
    repository = checkout.repository
    worktrees = repository.worktrees
    standings = [_standing(branch, worktrees, people) for branch in repository.branches]
    sign = (
        repository.sign,
        [(each.folder, each.changed, each.unpushed) for each in worktrees],
        [
            (branch.taken, standing.value)
            for branch, standing in zip(repository.branches, standings, strict=True)
        ],
        [[person.id for person in inside(each, worktrees, people)] for each in worktrees],
    )
    return GitInBrief(
        open=sum(standing is not Standing.DONE for standing in standings),
        sign=sha256(repr(sign).encode()).hexdigest()[:16],
    )


def viewed(
    overview: Overview, checkout: Checkout, people: Sequence[Person], roles: Sequence[Role]
) -> GitView:
    """`checkout` ist die letzte Runde des Büros: Sie weiß, was in den Worktrees offen ist."""
    worktrees = checkout.repository.worktrees
    states = (*((overview.main,) if overview.main else ()), *overview.branches)
    commits = [each.commit for each in overview.log] + [state.last for state in states]
    makers = _makers(commits, checkout, people, roles)
    base = overview.main.branch.tip if overview.main else None

    def row(state: BranchState) -> BranchRow:
        branch = state.branch
        place = _place(branch, worktrees)
        there = inside(place, worktrees, people) if place else []
        # Ein frischer Branch endet noch am Hauptbranch. Wer dort zuletzt committet hat, hat mit
        # ihm nichts zu tun.
        maker = Maker() if branch.tip == base else makers[state.last.id]
        return BranchRow(
            state=state,
            standing=_standing(branch, worktrees, people),
            maker=Maker(there[0]) if len(there) == 1 else maker,
            present=_is_present(place, worktrees, people),
            place=place,
            card=card_of_branch(branch.name or "")
            or (None if branch.tip == base else card_in(state.last.title)),
        )

    tips: dict[str, list[str]] = {}
    for state in states:
        if state.branch.name:
            tips.setdefault(state.branch.tip, []).append(state.branch.name)
    return GitView(
        main=overview.main,
        main_folder=next((each for each in worktrees if each.main), None),
        rows=tuple(map(row, overview.branches)),
        commits=tuple(
            CommitRow(
                each,
                makers[each.commit.id],
                card_in(each.commit.title),
                tuple(tips.get(each.commit.id, ())),
            )
            for each in overview.log
        ),
        more=overview.more,
    )


def maker_of(
    commit: Commit, checkout: Checkout, people: Sequence[Person], roles: Sequence[Role]
) -> Maker:
    return _makers([commit], checkout, people, roles)[commit.id]


def sitting_at(branch: str, checkout: Checkout, people: Sequence[Person]) -> Person | None:
    """Wer im Worktree dieses Branches sitzt, wenn es genau eine Person ist."""
    worktrees = checkout.repository.worktrees
    found = next((each for each in checkout.repository.branches if each.name == branch), None)
    place = _place(found, worktrees) if found else None
    there = inside(place, worktrees, people) if place else []
    return there[0] if len(there) == 1 else None


def is_news(overview: Overview, checkout: Checkout) -> bool:
    """Die Ansicht sieht genauer hin als jede Runde des Büros: Vielleicht zeigt die Wand jetzt eine
    andere Zahl."""
    return [state.branch for state in overview.branches] != list(checkout.repository.branches)


def _makers(
    commits: Iterable[Commit], checkout: Checkout, people: Sequence[Person], roles: Sequence[Role]
) -> Mapping[str, Maker]:
    seen = replace(checkout, repository=replace(checkout.repository, commits=tuple(commits)))
    return {
        credit.commit.id: Maker(credit.person, credit.role)
        for credit in credited(seen, people, roles)
    }


def _standing(branch: Branch, worktrees: Sequence[Worktree], people: Sequence[Person]) -> Standing:
    place = _place(branch, worktrees)
    if (place and place.changed) or _is_present(place, worktrees, people):
        return Standing.WORKING
    if not branch.taken:
        return Standing.WAITING
    return Standing.WORKING if place and place.main and not branch.name else Standing.DONE


def _place(branch: Branch, worktrees: Iterable[Worktree]) -> Worktree | None:
    return next((each for each in worktrees if each.folder == branch.worktree), None)


def _is_present(
    place: Worktree | None, worktrees: Sequence[Worktree], people: Sequence[Person]
) -> bool:
    return place is not None and any(map(is_working_there, seated(place, worktrees, people)))
