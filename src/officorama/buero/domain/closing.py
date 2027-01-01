"""Kann der PC aus? (docs/spec.md, Abschnitt 8)

Grün ist die Ampel nur, wenn wir es wissen. Jeder Grund dagegen ist ein ganzer Satz im Katalog.
"""

from collections import Counter
from collections.abc import Collection, Iterable, Iterator, Sequence
from dataclasses import replace
from types import MappingProxyType

from officorama.board.domain.handing_over import Handed
from officorama.board.domain.tally import Tally
from officorama.buero.domain.commits import credited, inside, whose
from officorama.buero.domain.handovers import by_role
from officorama.buero.domain.readings import (
    Boards,
    Checkout,
    Checkouts,
    Closing,
    Condition,
    HandedOver,
    Obstacle,
    Office,
    Offices,
    People,
    Person,
    Teams,
    Usage,
)
from officorama.git.domain.repository import Worktree
from officorama.last.domain.processes import ENDED, unknown
from officorama.last.domain.programs import BLENDER, GODOT
from officorama.shared.language import Sentence, sentence
from officorama.team.domain.team import Role

_COPY = "team/BOARD.md"
"""So steht `docs/team/BOARD.md` in `Worktree.docs`."""

_NO_BOARDS: Boards = MappingProxyType(dict[str, Tally]())
_NOBODY: HandedOver = MappingProxyType(dict[str, Sequence[Handed]]())

UNKNOWN_CLOSING = Closing((Obstacle(None, None, sentence("closing.unknown")),))


def in_doubt(closing: Closing) -> Closing:
    """Ohne vollständige Auskunft bleibt die Ampel nie grün; bekannte Hindernisse bleiben stehen."""
    return Closing(tuple(dict.fromkeys(closing.obstacles + UNKNOWN_CLOSING.obstacles)))


def closing(
    offices: Offices,
    people: People,
    usage: Usage,
    teams: Teams,
    checkouts: Checkouts,
    copied: Collection[str] = (),
    boards: Boards = _NO_BOARDS,
    handed: HandedOver | None = _NOBODY,
) -> Closing:
    """`copied`: die Büros, in deren Projekt gerade die Kopie des Büros liegt. `handed` ist `None`,
    solange das Board nie gelesen wurde."""
    if not offices:
        return UNKNOWN_CLOSING  # Wir sehen niemandem zu, also wissen wir nichts.
    obstacles: list[Obstacle] = []
    for office in offices:
        here = [person for person in people if person.office == office.id]
        obstacles += [
            Obstacle(office.id, person.id, reason)
            for person in here
            if (reason := unfinished(person))
        ]
        team = teams.get(office.id)
        roles = team.roles if team else ()
        board = boards.get(office.id)
        obstacles += _in_git(office, here, roles, checkouts, office.id in copied)
        if handed is not None:
            obstacles += _not_handed_over(
                office, here, roles, checkouts.get(office.id), handed.get(office.id, ())
            )
        obstacles += _at_cards(office, here, board)
    known = {office.id for office in offices}
    owners = {
        session: person
        for person in people
        if person.office in known
        for session in person.all_sessions
    }
    return Closing((*obstacles, *_programs(usage, owners)))


def unfinished(person: Person) -> Sentence | None:
    """Warum sie noch nicht fertig ist; `None`, wenn sie frei oder gegangen ist."""
    match person.condition:
        case Condition.WORKING:  # auch, wenn nur noch ein Helfer oder ein Befehl läuft
            return sentence("closing.working", name=person.name)
        case Condition.WAITING_FOR_USER:
            if person.terminal and person.terminal.trouble:
                return sentence("closing.wants_terminal", name=person.name)
            if person.needs_approval:
                return sentence("closing.wants_approval", name=person.name)
            return sentence("closing.wants_answer", name=person.name)
        case Condition.ON_HOLD:
            return sentence("closing.on_hold", name=person.name)
        case Condition.UNKNOWN:
            return sentence("closing.condition_unknown", name=person.name)
        case _:
            # „Hold“ gilt schon mit dem Knopfdruck, auch wenn der Zustand noch nicht so weit ist.
            return sentence("closing.on_hold", name=person.name) if person.pause else None


def without_handover(person: Person, board: Tally | None) -> tuple[int, ...]:
    """Die Karten, die sie hat und an denen noch keine Übergabe von ihr steht."""
    return tuple(
        card.number
        for card in (board.held if board else ())
        if card.by.id == person.id and card.handed is None
    )


def _at_cards(office: Office, people: Iterable[Person], board: Tally | None) -> Iterator[Obstacle]:
    for person in people:
        if person.condition is Condition.AWAY:
            continue  # Wer gegangen ist, schreibt keine mehr.
        for number in without_handover(person, board):
            values = {"name": person.name, "number": str(number)}
            reason = sentence("closing.card_without_handover", **values)
            yield Obstacle(office.id, person.id, reason)


def _programs(usage: Usage, owners: dict[str, Person]) -> Iterator[Obstacle]:
    """Auch die einer Sitzung ohne Büro und die, die eine beendete Sitzung laufen lässt."""
    for row in usage.rows:
        if row.session is None:
            continue
        owner = owners.get(row.session)
        for program in row.load.programs:
            if program.name in (GODOT, BLENDER):
                name = owner.name if owner else _called(row.name, row.session)
                yield Obstacle(
                    owner.office if owner else None,
                    owner.id if owner else None,
                    sentence("closing.program", name=name, program=program.name),
                )


def _called(name: str, session: str) -> str | Sentence:
    """Den Namen einer Sitzung gab ein Mensch, was die Messung selbst sagt, wird übersetzt."""
    if name == unknown(session):
        return sentence("load.unknown_session", id=session[:8])
    if name.endswith(ENDED):
        return sentence("load.ended", name=name.removesuffix(ENDED))
    return name


def _in_git(
    office: Office,
    people: Sequence[Person],
    roles: Sequence[Role],
    checkouts: Checkouts,
    copied: bool,
) -> Iterator[Obstacle]:
    if not office.found:
        yield Obstacle(office.id, None, sentence("closing.no_folder", office=office.name))
        return
    if office.id not in checkouts:
        yield Obstacle(office.id, None, sentence("closing.office_unchecked", office=office.name))
        return
    checkout = checkouts[office.id]
    if checkout is None:
        return
    for person in people:
        # Wer eben erst fertig wurde, kann danach noch etwas geändert haben.
        if unfinished(person) is None and person.since > checkout.repository.asked:
            reason = sentence("closing.person_unchecked", name=person.name)
            yield Obstacle(office.id, person.id, reason)
    worktrees = checkout.repository.worktrees
    if copied:
        worktrees = without_copy(worktrees)
    yield from _unsaved(office, people, roles, worktrees)


def _not_handed_over(
    office: Office,
    people: Sequence[Person],
    roles: Sequence[Role],
    checkout: Checkout | None,
    handed: Sequence[Handed],
) -> Iterator[Obstacle]:
    if not office.found or checkout is None:
        return
    for handover in by_role(credited(checkout, people, roles), roles, people, handed):
        if handover.later:
            latest = handover.later[0]
            name = _name(latest.person, latest.role)
            yield _obstacle(office, latest.person, sentence("closing.no_handover", name=name))


def _obstacle(office: Office, person: Person | None, reason: Sentence) -> Obstacle:
    return Obstacle(office.id, person.id if person else None, reason)


def _name(person: Person | None, role: Role | None) -> str | Sentence:
    if person:
        return person.name
    return role.name if role else sentence("closing.team")


def _unsaved(
    office: Office,
    people: Sequence[Person],
    roles: Sequence[Role],
    worktrees: Sequence[Worktree],
) -> Iterator[Obstacle]:
    for worktree in worktrees:
        there = inside(worktree, worktrees, people)
        rest = whose((), there, people, roles)
        # Jede Datei für sich: Im Hauptordner liegt oft Angefangenes von mehreren.
        changed = Counter(whose((path,), there, people, roles) for path in worktree.docs)
        changed[rest] += worktree.changed - len(worktree.docs)
        for (person, role), count in changed.items():
            if count:
                yield _obstacle(office, person, uncommitted(_name(person, role), worktree, count))
        if worktree.unpushed:
            yield _obstacle(office, rest[0], unpushed(_name(*rest), worktree))


def own_work(checkout: Checkout | None) -> Checkout | None:
    if checkout is None:
        return None
    repository = checkout.repository
    worktrees = without_copy(repository.worktrees)
    return replace(checkout, repository=replace(repository, worktrees=worktrees))


def without_copy(worktrees: Iterable[Worktree]) -> tuple[Worktree, ...]:
    """Die Kopie schreibt das Büro selbst und jederzeit wieder. Sie hält niemanden auf."""
    return tuple(_without_copy(worktree) for worktree in worktrees)


def _without_copy(worktree: Worktree) -> Worktree:
    if not worktree.main or _COPY not in worktree.docs:
        return worktree
    docs = tuple(path for path in worktree.docs if path != _COPY)
    return replace(worktree, docs=docs, changed=worktree.changed - 1)


def uncommitted(name: str | Sentence, worktree: Worktree, count: int) -> Sentence:
    if worktree.main:
        return sentence("closing.uncommitted_main", name=name, count=count)
    return sentence("closing.uncommitted_worktree", name=name, worktree=worktree.name, count=count)


def unpushed(name: str | Sentence, worktree: Worktree) -> Sentence:
    count = worktree.unpushed
    if worktree.main:
        return sentence("closing.unpushed_main", name=name, count=count)
    return sentence("closing.unpushed_worktree", name=name, worktree=worktree.name, count=count)
