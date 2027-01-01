"""Wer gerade die Dateien ändert, die eine Karte braucht (docs/adr/0091-dieselben-dateien.md).

Es zählt beides: was an den Karten steht und was Git an den Branches sieht. Ohne Angabe ist
unbekannt, ob sich zwei in die Quere kommen; das hält niemanden auf und heißt nie, dass es passt.

Das Büro fragt beim Zustellen danach und das Werkzeug `nehmen`, wenn sich jemand selbst eine nimmt.
"""

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, replace

from officorama.board.domain.catching_up import named_files
from officorama.board.domain.dispatch import Dispatch, Ready, Stake
from officorama.board.domain.named_files import SHARED_FILES, is_shared, meeting, touching
from officorama.shared.language import Sentence, sentence, together


@dataclass(frozen=True, slots=True)
class Ground:
    """Was Git an einem Branch oder in einem Worktree geändert sieht."""

    files: frozenset[str]
    branch: str | None = None
    """`None`, wo der Hauptbranch oder keiner ausgecheckt ist."""
    worktree: str | None = None
    """Wie der Ordner heißt; `None` im Hauptordner und wo der Branch in keinem liegt."""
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
    worktree: str | None = None
    """Nur, wenn dort kein Branch liegt. Ist alles drei `None`, liegt es offen im Hauptordner."""

    @property
    def words(self) -> Sentence:
        files = named_files(self.files)
        if self.card is not None:
            return sentence("files.card_changes", number=str(self.card), files=files)
        if self.branch is not None:
            return sentence("files.branch_changes", branch=self.branch, files=files)
        if self.worktree is not None:
            return sentence("files.worktree_changes", worktree=self.worktree, files=files)
        return sentence("files.folder_changes", files=files)


type Obstacles = tuple[InTheWay, ...]
type _Owned = Sequence[tuple[Ground, Stake | None]]
"""Je Branch oder Ordner die Karte, zu der er gehört."""


def in_the_way(card: Ready, person: str | None, dispatch: Dispatch, work: Work) -> Obstacles:
    """Wer außer `person` gerade ändert, was diese Karte braucht. Wer prüft, ändert nichts."""
    if card.checking:
        return ()
    owned = [(ground, _owner(ground, dispatch.stakes)) for ground in work.grounds]
    mine = _own(card.files, work.rules)
    # Kam sie schon einmal zurück, sagt ihr Branch mehr als ihre Angabe.
    built = _built(card.number, owned)
    if not (mine or built):
        return ()
    found: dict[InTheWay, set[str]] = {}
    for stake in dispatch.stakes:
        if stake.at_work and not _is_hers(stake, card, person):
            theirs = _own(stake.files, work.rules)
            files = {*meeting(mine, theirs), *touching(theirs, built)}
            found.setdefault(InTheWay((), card=stake.number), set()).update(files)
    for ground, owner in owned:
        changed, others = ground.files, _has_others(ground, card, person, dispatch)
        if person in ground.people or (owner and _is_hers(owner, card, person)):
            # Darauf baut sie weiter. Was andere dort offen haben, kommt ihr trotzdem in die Quere,
            # und wem eine Datei gehört, sieht Git nicht: Darum steht keine Karte dabei.
            changed, owner = ground.uncommitted if others else frozenset[str](), None
        elif owner and not _counts(owner, card, dispatch, owned, work.rules):
            continue
        files = {*touching(mine, changed), *(built & changed)}
        found.setdefault(_place(ground, owner), set()).update(files)
    return tuple(
        replace(where, files=tuple(sorted(files)))
        for where, files in sorted(found.items(), key=lambda row: _cards_first(row[0]))
        if files
    )


def who_changes(obstacles: Obstacles) -> Sentence | str:
    return together([each.words for each in obstacles], "files.and") or ""


def files_of(obstacles: Obstacles) -> str:
    """Für den Verlauf, ohne Sprache."""
    return ", ".join(dict.fromkeys(file for each in obstacles for file in each.files))


def _own(files: tuple[str, ...], rules: Collection[str]) -> tuple[str, ...]:
    return tuple(file for file in files if not is_shared(file, rules))


def _built(number: int, owned: _Owned) -> frozenset[str]:
    """Was der Branch dieser Karte ändert."""
    hers = (ground.files for ground, owner in owned if owner and owner.number == number)
    return frozenset[str]().union(*hers)


def _place(ground: Ground, owner: Stake | None) -> InTheWay:
    if owner:
        return InTheWay((), card=owner.number)
    return InTheWay((), None, ground.branch, None if ground.branch else ground.worktree)


def _owner(ground: Ground, stakes: Iterable[Stake]) -> Stake | None:
    """Zu welcher Karte dieser Branch gehört. Wer gerade daran arbeitet, geht vor: Ein Branch kann
    nacheinander mehrere gehabt haben."""
    for stake in stakes:
        if stake.running and ground.branch and stake.worker in ground.people:
            return stake
    return next((each for each in stakes if each.branch and each.branch == ground.branch), None)


def _is_hers(stake: Stake, card: Ready, person: str | None) -> bool:
    return stake.number == card.number or (person is not None and stake.worker == person)


def _has_others(ground: Ground, card: Ready, person: str | None, dispatch: Dispatch) -> bool:
    """Ob dort noch jemand sitzt, an dessen Karte gerade gearbeitet oder geprüft wird."""
    return any(
        stake.at_work and stake.worker in ground.present and not _is_hers(stake, card, person)
        for stake in dispatch.stakes
    )


def _counts(
    owner: Stake, card: Ready, dispatch: Dispatch, owned: _Owned, rules: Collection[str]
) -> bool:
    """Liegen beide Karten noch da, und jede hat schon einen Branch, warteten sie sonst vielleicht
    für immer aufeinander. Nur dann entscheidet, welche zuerst dran ist. Und nie hält eine auf, die
    auf diese wartet."""
    if card.number in owner.behind:
        return False
    order = _order(dispatch.ready)
    if owner.at_work or owner.number not in order:
        return True
    if not _waits_too(owner.number, card.number, dispatch, owned, rules):
        return True
    return order[owner.number] < order.get(card.number, len(order))


def _waits_too(
    number: int, for_card: int, dispatch: Dispatch, owned: _Owned, rules: Collection[str]
) -> bool:
    """Ob `number` wegen derselben Dateien auf `for_card` warten würde, auch über andere hinweg."""
    files = {each.number: _own(each.files, rules) for each in dispatch.ready if not each.checking}
    seen, left = {number}, [number]
    while left:
        each = left.pop()
        mine, built = files.get(each, ()), _built(each, owned)
        for ground, owner in owned:
            if owner is None or owner.number in seen:
                continue
            if touching(mine, ground.files) or built & ground.files:
                if owner.number == for_card:
                    return True
                seen.add(owner.number)
                left.append(owner.number)
    return False


def _order(ready: Iterable[Ready]) -> dict[int, int]:
    """Was vom Zusammenführen zurückkam, zuerst: Es ist fast fertig."""
    cards = sorted((card for card in ready if not card.checking), key=lambda card: not card.bounced)
    return {card.number: place for place, card in enumerate(cards)}


def _cards_first(where: InTheWay) -> tuple[bool, int, str, str]:
    return where.card is None, where.card or 0, where.branch or "", where.worktree or ""
