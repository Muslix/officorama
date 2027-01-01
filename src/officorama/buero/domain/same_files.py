"""Wer gerade die Dateien ändert, die eine Karte braucht (docs/adr/0091-dieselben-dateien.md).

Es zählt beides: was an den Karten steht und was Git an den Branches sieht. Ohne Angabe ist
unbekannt, ob sich zwei in die Quere kommen; das hält niemanden auf und heißt nie, dass es passt.
"""

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from datetime import timedelta
from functools import lru_cache

from officorama.board.domain.actors import Actor
from officorama.board.domain.dispatch import Dispatch, Ready, Stake, fits
from officorama.board.domain.named_files import meeting, touching
from officorama.buero.domain.commits import is_working_there, seated
from officorama.buero.domain.overlaps import SHARED_FILES, is_shared, listed
from officorama.buero.domain.readings import Checkout, Office, Person
from officorama.shared.language import Sentence, sentence, together

LONGEST_WAIT = timedelta(hours=4)
"""Wartet eine Karte länger nur deswegen, sieht die Leitung sie an."""


@dataclass(frozen=True, slots=True)
class Ground:
    """Was Git an einem Branch oder in einem Worktree geändert sieht."""

    files: frozenset[str]
    branch: str | None = None
    """`None` im Hauptordner und wo keiner ausgecheckt ist."""
    people: frozenset[str] = frozenset()
    """Kennungen derer, die dort sitzen oder zuletzt saßen."""
    uncommitted: frozenset[str] = frozenset()
    """Der Teil von `files`, der dort noch offen liegt."""
    present: frozenset[str] = frozenset()
    """Der Teil von `people`, der noch da ist."""


@dataclass(frozen=True, slots=True)
class Work:
    """Woran in einem Büro gearbeitet wird. `rules` sind Dateien, die dort alle ständig ändern."""

    grounds: tuple[Ground, ...] = ()
    rules: tuple[str, ...] = SHARED_FILES


NO_WORK = Work()


@dataclass(frozen=True, slots=True)
class InTheWay:
    """Eine Karte oder ein Branch ohne Karte, und welche Dateien beide ändern."""

    files: tuple[str, ...]
    card: int | None = None
    branch: str | None = None
    """Bei beidem `None`: Es liegt uncommittet im Hauptordner."""

    @property
    def words(self) -> Sentence:
        files = listed(self.files)
        if self.card is not None:
            return sentence("files.card_changes", number=str(self.card), files=files)
        if self.branch is not None:
            return sentence("files.branch_changes", branch=self.branch, files=files)
        return sentence("files.folder_changes", files=files)


type Obstacles = tuple[InTheWay, ...]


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
        place = next((each for each in worktrees if each.folder == touched.strand.worktree), None)
        there = seated(place, worktrees, here) if place else []
        present = frozenset(person.id for person in there if is_working_there(person))
        uncommitted = _besides(touched.uncommitted, rules) if present else frozenset[str]()
        if files := _besides(touched.committed, rules) | uncommitted:
            ids = frozenset(person.id for person in there)
            grounds.append(Ground(files, touched.strand.branch, ids, uncommitted, present))
    return Work(tuple(grounds), rules)


def in_the_way(card: Ready, person: str | None, dispatch: Dispatch, work: Work) -> Obstacles:
    """Wer außer `person` gerade ändert, was diese Karte braucht. Wer prüft, ändert nichts."""
    if card.checking:
        return ()
    stakes = {stake.number: stake for stake in dispatch.stakes}
    owners = [(ground, _owner(ground, dispatch.stakes)) for ground in work.grounds]
    mine = _own(card.files, work.rules)
    # Kam sie schon einmal zurück, sagt ihr Branch mehr als ihre Angabe.
    built = frozenset[str]().union(
        *(ground.files for ground, owner in owners if owner and owner.number == card.number)
    )
    if not (mine or built):
        return ()
    found: dict[int | str | None, set[str]] = {}
    for stake in dispatch.stakes:
        if stake.at_work and stake.number != card.number and not _is_mine(stake, person):
            theirs = _own(stake.files, work.rules)
            files = {*meeting(mine, theirs), *touching(theirs, built)}
            found.setdefault(stake.number, set()).update(files)
    # Nur wenn auch von ihr schon ein Branch da ist, können zwei aufeinander warten.
    order = _order(dispatch.ready) if built else {}
    for ground, owner in owners:
        changed, others = ground.files, _has_others(ground, card, person, dispatch)
        if person in ground.people or (owner and _is_hers(owner, card, person)):
            # Darauf baut sie weiter. Was andere dort offen haben, kommt ihr trotzdem in die Quere,
            # und wem eine Datei gehört, sieht Git nicht: Darum steht keine Karte dabei.
            changed, owner = ground.uncommitted if others else frozenset[str](), None
        elif owner and not _counts(owner, card, order):
            continue
        files = {*touching(mine, changed), *built.intersection(changed)}
        found.setdefault(owner.number if owner else ground.branch, set()).update(files)
    return tuple(
        InTheWay(
            tuple(sorted(files)),
            card=key if key in stakes else None,
            branch=key if isinstance(key, str) else None,
        )
        for key, files in sorted(found.items(), key=lambda row: _first_cards(row[0]))
        if files
    )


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


def in_words(obstacles: Obstacles) -> Sentence | str:
    return together([each.words for each in obstacles], "files.and") or ""


def files_of(obstacles: Obstacles) -> str:
    """Für den Verlauf, ohne Sprache."""
    return ", ".join(dict.fromkeys(file for each in obstacles for file in each.files))


@lru_cache(maxsize=256)
def _besides(files: frozenset[str], rules: tuple[str, ...]) -> frozenset[str]:
    """Git liest alle halbe Minute, der Stand entsteht jede Sekunde."""
    return frozenset(file for file in files if not is_shared(file, rules))


def _own(files: tuple[str, ...], rules: Collection[str]) -> tuple[str, ...]:
    return tuple(file for file in files if not is_shared(file, rules))


def _owner(ground: Ground, stakes: Sequence[Stake]) -> Stake | None:
    """Zu welcher Karte dieser Branch gehört. Wer gerade daran arbeitet, geht vor: Ein Branch kann
    nacheinander mehrere gehabt haben."""
    for stake in stakes:
        if stake.running and ground.branch and stake.worker in ground.people:
            return stake
    return next((each for each in stakes if each.branch and each.branch == ground.branch), None)


def _is_mine(stake: Stake, person: str | None) -> bool:
    return person is not None and stake.worker == person


def _is_hers(owner: Stake, card: Ready, person: str | None) -> bool:
    return owner.number == card.number or _is_mine(owner, person)


def _has_others(ground: Ground, card: Ready, person: str | None, dispatch: Dispatch) -> bool:
    """Ob dort noch jemand sitzt, an dessen Karte gerade gearbeitet oder geprüft wird."""
    return any(
        stake.at_work and stake.worker in ground.present and not _is_hers(stake, card, person)
        for stake in dispatch.stakes
    )


def _counts(owner: Stake, card: Ready, order: dict[int, int]) -> bool:
    """Liegen beide Karten noch da, und jede hat schon einen Branch, warteten sie sonst für immer
    aufeinander. Darum hält nur die auf, die zuerst dran ist, und nie eine, die auf diese wartet."""
    if card.number in owner.behind:
        return False
    if owner.at_work or owner.number not in order:
        return True
    return order[owner.number] < order.get(card.number, len(order))


def _order(ready: Sequence[Ready]) -> dict[int, int]:
    """Was vom Zusammenführen zurückkam, zuerst: Es ist fast fertig."""
    cards = sorted((card for card in ready if not card.checking), key=lambda card: not card.bounced)
    return {card.number: place for place, card in enumerate(cards)}


def _first_cards(key: int | str | None) -> tuple[int, int, str]:
    if isinstance(key, int):
        return 0, key, ""
    return 1, 0, key or ""
