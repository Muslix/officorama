"""Welche Karten nur warten, weil jemand dieselben Dateien ändert
(docs/adr/0091-dieselben-dateien.md). Wer wem im Weg ist, steht in `board/domain/same_files.py`."""

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import timedelta
from functools import lru_cache

from officorama.board.domain.actors import Actor
from officorama.board.domain.dispatch import Dispatch, Ready, fits
from officorama.board.domain.named_files import SHARED_FILES, is_shared
from officorama.board.domain.same_files import Ground, Obstacles, Work, in_the_way
from officorama.buero.domain.commits import is_working_there, seated
from officorama.buero.domain.readings import Checkout, Office, Person
from officorama.git.domain.repository import Worktree

LONGEST_WAIT = timedelta(hours=4)
"""Wartet eine Karte länger nur deswegen, sieht die Leitung sie an."""


@dataclass(frozen=True, slots=True)
class FileWait:
    """Was an einer Karte unter „Als Nächstes“ dazu steht."""

    number: int
    obstacles: Obstacles


def work_in(office: Office, checkout: Checkout | None, people: Iterable[Person]) -> Work:
    """`people` dürfen auch aus anderen Büros sein. Was niemand committet hat, zählt nur, solange
    dort jemand arbeitet, wie bei den Überschneidungen (docs/adr/0030-ueberschneidungen.md)."""
    rules = SHARED_FILES if office.shared_files is None else office.shared_files
    if checkout is None:
        return Work(rules=rules)
    worktrees = checkout.repository.worktrees
    here = [person for person in people if person.office == office.id]
    grounds: list[Ground] = []
    for touched in checkout.repository.touched:
        strand = touched.strand
        place = next((each for each in worktrees if each.folder == strand.worktree), None)
        there = seated(place, worktrees, here) if place else []
        present = frozenset(person.id for person in there if is_working_there(person))
        uncommitted = _besides(touched.uncommitted, rules) if present else frozenset[str]()
        if files := _besides(touched.committed, rules) | uncommitted:
            grounds.append(
                Ground(
                    files,
                    strand.branch,
                    _name_of(strand.worktree, place),
                    frozenset(person.id for person in there),
                    uncommitted,
                    present,
                )
            )
    return Work(tuple(grounds), rules)


def held_by_files(
    card: Ready, crew: Collection[Actor], dispatch: Dispatch, work: Work, spared: Collection[str]
) -> Obstacles:
    """Wer der Karte im Weg ist, egal wer von `crew` sie bekäme. Leer, sobald einer sie nehmen
    könnte, ohne jemandem in die Quere zu kommen: Dann wartet sie nur noch auf ihn. Hat die Leitung
    schon entschieden, wartet sie auch nicht mehr."""
    if card.waived:
        return ()
    able = [actor.id for actor in crew if fits(card, actor, crew, spared)]
    each = [in_the_way(card, person, dispatch, work) for person in able or [None]]
    return each[0] if all(each) else ()


def waits_in(
    dispatch: Dispatch, crew: Collection[Actor], work: Work, spared: Collection[str]
) -> tuple[FileWait, ...]:
    return tuple(
        FileWait(card.number, obstacles)
        for card in dispatch.ready
        if (obstacles := held_by_files(card, crew, dispatch, work, spared))
    )


def _name_of(folder: str | None, place: Worktree | None) -> str | None:
    return None if folder is None or (place and place.main) else Worktree(folder).name


@lru_cache(maxsize=256)
def _besides(files: frozenset[str], rules: tuple[str, ...]) -> frozenset[str]:
    """Git liest alle halbe Minute, der Stand entsteht jede Sekunde."""
    return frozenset(file for file in files if not is_shared(file, rules))
