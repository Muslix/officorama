"""Bittet die Rollen, ihre alten Branches aufzuholen, einen nach dem anderen (docs/spec.md, 3.4,
und docs/adr/0066). Beginnt nur auf Klick, und hereinholen tut es immer die Sitzung."""

import asyncio
import logging
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field, replace
from datetime import datetime
from threading import Lock

from officorama.board.application.board import Board
from officorama.board.domain.card import Card, Contents
from officorama.board.domain.catching_up import CatchUp, state_of
from officorama.board.domain.tally import Tally
from officorama.buero.application.branching import Branching
from officorama.buero.application.commands import Commands
from officorama.buero.domain.branches import BranchRow
from officorama.buero.domain.catching_up import Hitch, Need, Stage, Turn, cards_waiting, need_of
from officorama.buero.domain.commits import is_working_there
from officorama.buero.domain.dispatching import PATIENCE, is_idle, stands_still
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.readings import Checkout, Condition, Office, Person
from officorama.buero.domain.responsible import is_meant
from officorama.buero.domain.state import Readings
from officorama.buero.ports.branches import GitBook
from officorama.buero.ports.roles import UnknownPersonError
from officorama.git.domain.branches import RepositoryError
from officorama.git.domain.drift import Drift
from officorama.shared.language import SpokenError, sentence, speaking
from officorama.steuerung.domain.post import (
    DeliveredError,
    NotSteerableError,
    UnknownLetterError,
)

logger = logging.getLogger(__name__)

LOOKED = 200
"""So viele Commits will die Git-Ansicht meistens: Dann hat Git die Antwort schon."""
_NO_BOARD = Tally(0, {}, 0, 0)


class NothingBehindError(SpokenError):
    """Es gibt nichts aufzuholen."""


@dataclass(frozen=True, slots=True)
class _Asked:
    person: str
    mailbox: str
    letter: str
    at: datetime
    commit: str
    """Bis zu diesem Commit soll der Branch aufholen. Danach geht der Hauptbranch weiter."""
    cards: frozenset[int]
    """Welche Karten sie da schon hatte."""


@dataclass(slots=True)
class _Wish:
    turn: Turn
    behind: int
    person: str | None
    role: str | None
    owner: str | None
    """Wem er gehört, solange niemand gebeten ist."""
    asked: _Asked | None = None
    ended: datetime | None = None
    """Seit wann die Gebetene ununterbrochen frei ist, obwohl er noch fehlt."""


@dataclass(slots=True)
class _Queue:
    wishes: list[_Wish] = field(default_factory=list[_Wish])
    sign: str = ""
    """Bei welchem Stand von Git wir zuletzt nachsahen, wer aufgeholt hat."""


class CatchingUp:
    """Aus jedem Thread, `tend` ruft immer derselbe. Die Reihe steht nur im Speicher: Nach einem
    Neustart beginnt sie wieder mit einem Klick."""

    def __init__(
        self,
        book: GitBook,
        branching: Branching,
        board: Board,
        commands: Commands,
        readings: Callable[[], Readings],
        now: Callable[[], datetime],
    ) -> None:
        self._book = book
        self._branching = branching
        self._board = board
        self._commands = commands
        self._readings = readings
        self._now = now
        self._lock = Lock()
        """Wer ihn hält, fragt vielleicht gerade Git. Der Stand wartet darauf nie."""
        self._queues: dict[str, _Queue] = {}
        self._shown: Mapping[str, tuple[Turn, ...]] = {}

    async def ask(self, office: str, branches: Sequence[str] = ()) -> None:
        """Ohne `branches` alle, die es nötig haben. Wer schon an der Reihe ist, bleibt es einmal.

        Wirft `UnknownOfficeError`, `NothingBehindError`, `RepositoryError` und `BoardError`."""
        view = await self._branching.look(office, LOOKED)
        after = self._office(office).catching.after
        needs = {row.state.branch.name: (row, need_of(row, after)) for row in view.rows}
        rows = [
            row
            for name, (row, need) in needs.items()
            if (need and name in branches if branches else need is Need.DUE)
        ]
        if not rows:
            raise NothingBehindError(sentence("catchup.nothing"))
        await asyncio.to_thread(self._line_up, office, rows)

    def _line_up(self, office: str, rows: Sequence[BranchRow]) -> None:
        contents = self._board.look(office).contents
        waiting = cards_waiting(contents)
        with self._changing():
            queue = self._queues.setdefault(office, _Queue())
            there = {each.turn.branch for each in queue.wishes if each.turn.stage is not Stage.LEFT}
            new = [_wish(row, contents, waiting) for row in rows]
            new = [each for each in new if each.turn.branch not in there]
            again = {each.turn.branch for each in new}
            kept = [each for each in queue.wishes if each.turn.branch not in again]
            # Zuerst, worauf die meisten Karten warten, dann, was am weitesten zurückliegt.
            queue.wishes = sorted(
                [*kept, *new], key=lambda each: (-each.turn.waiting, -each.behind)
            )

    def stop(self, office: str) -> None:
        """Bittet niemanden mehr. Was noch niemand gelesen hat, kommt zurück."""
        self._office(office)
        with self._changing():
            queue = self._queues.pop(office, None)
            for wish in queue.wishes if queue else ():
                with suppress(DeliveredError, OSError):
                    self._take_back(wish)

    def withdrawn(self, person: str, letter: str) -> None:
        """Der Nutzer zog die Bitte selbst zurück."""
        with self._changing():
            for queue in self._queues.values():
                queue.wishes = [
                    each
                    for each in queue.wishes
                    if not (
                        each.asked and (each.asked.person, each.asked.letter) == (person, letter)
                    )
                ]

    def shown(self) -> Mapping[str, tuple[Turn, ...]]:
        """Aus jedem Thread, auch während `tend` Git fragt."""
        return self._shown

    @contextmanager
    def _changing(self) -> Generator[None]:
        with self._lock:
            try:
                yield
            finally:
                self._shown = {
                    office: tuple(each.turn for each in queue.wishes)
                    for office, queue in self._queues.items()
                    if queue.wishes
                }

    def tend(self) -> None:
        """Eine Runde: Wer ist fertig, und wer ist als Nächstes dran?"""
        with self._changing():
            readings = self._readings()
            for office in readings.offices:
                queue, checkout = self._queues.get(office.id), readings.checkouts.get(office.id)
                if queue and queue.wishes and checkout:
                    self._look_after(office, queue, checkout, readings)
                    if not office.evening:  # Zum Feierabend fängt niemand etwas Neues an.
                        self._go_on(office, queue, readings)

    def _look_after(
        self, office: Office, queue: _Queue, checkout: Checkout, readings: Readings
    ) -> None:
        moved = queue.sign != checkout.repository.sign
        try:
            for wish in tuple(queue.wishes):
                asked = wish.asked
                if asked is None:
                    continue
                over = wish.turn.stage is Stage.ASKED and self._is_over(wish, asked, readings)
                if wish.asked is None:  # Sie kam eben ungelesen zurück.
                    continue
                if (moved or over) and self._is_done(office, wish.turn.branch, asked.commit):
                    with suppress(DeliveredError, OSError):  # Ungelesen bäte sie noch darum.
                        self._take_back(wish)
                    queue.wishes.remove(wish)
                elif over:
                    wish.turn = replace(wish.turn, stage=Stage.LEFT)
            if moved:
                self._drop_what_is_up_to_date(office, queue)
        except RepositoryError:
            return  # Git sagt es vielleicht in der nächsten Runde.
        queue.sign = checkout.repository.sign

    def _drop_what_is_up_to_date(self, office: Office, queue: _Queue) -> None:
        """Wen noch niemand bat, den hat vielleicht jemand von sich aus aufgeholt."""
        waiting = [each for each in queue.wishes if each.turn.stage is Stage.WAITING]
        if waiting:
            drift = self._book.drift(office, [each.turn.branch for each in waiting])
            for wish in waiting:
                if _step(wish.turn.branch, drift) is None:
                    queue.wishes.remove(wish)

    def _is_over(self, wish: _Wish, asked: _Asked, readings: Readings) -> bool:
        """Ob von der Gebetenen nichts mehr kommt. Las sie es nie, ist jemand anderes dran."""
        person = next((each for each in readings.people if each.id == asked.person), None)
        now = self._now()
        if not self._commands.is_delivered(asked.mailbox, asked.letter):
            waited = now - asked.at >= PATIENCE
            stuck = person is not None and person.condition is Condition.FREE and waited
            if _is_gone(person) or stuck or (person and person.pause):
                with suppress(DeliveredError, OSError):  # Die nächste Runde sieht es dann.
                    self._take_back(wish)
                    if stuck:
                        return True
                    wish.asked = None
                    wish.turn = replace(wish.turn, stage=Stage.WAITING, who=wish.owner)
            return False
        if person is None or _is_gone(person):
            return True
        if _has_time(person, readings, now):  # Auch, wer stillsteht: Die anderen warten nicht mit.
            wish.ended = wish.ended or now
            return now - wish.ended >= PATIENCE
        if wish.ended and _cards_of(person, readings) - asked.cards:
            return True  # Sie war fertig und sitzt schon an etwas Neuem.
        wish.ended = None  # Es geht weiter, etwa nach einer Antwort des Nutzers.
        return False

    def _is_done(self, office: Office, branch: str, commit: str) -> bool:
        drift = self._book.drift(office, [branch])
        # Gibt es ihn nicht mehr oder ist er schon übernommen, gibt es auch nichts aufzuholen.
        gone = drift is None or branch not in drift.lags or drift.lags[branch].taken
        return gone or self._book.holds(office, branch, commit)

    def _go_on(self, office: Office, queue: _Queue, readings: Readings) -> None:
        if any(each.turn.stage is Stage.ASKED for each in queue.wishes):
            return
        for wish in tuple(queue.wishes):
            if wish.turn.stage is not Stage.WAITING:
                continue
            person, hitch = self._whom(wish, office, readings)
            wish.turn = replace(wish.turn, hitch=hitch)
            if person is None:
                continue
            try:
                drift = self._book.drift(office, [wish.turn.branch])
            except RepositoryError:
                return  # Dann in der nächsten Runde.
            step = _step(wish.turn.branch, drift)
            if step is None or drift is None:
                queue.wishes.remove(wish)
            elif self._write(office, wish, person, step, drift.main.commit, readings):
                return

    def _whom(
        self, wish: _Wish, office: Office, readings: Readings
    ) -> tuple[Person | None, Hitch | None]:
        if wish.person is None and wish.role is None:
            return None, Hitch.NOBODYS
        here = [
            person
            for person in readings.people
            if person.office == office.id
            and person.mailbox
            and is_working_there(person)
            and (person.id == wish.person or (wish.role and is_meant(wish.role, person)))
        ]
        if not here:
            return None, Hitch.AWAY
        now = self._now()
        free = (
            person
            for person in sorted(here, key=lambda each: each.id != wish.person)
            if not person.mute and not stands_still(person) and _has_time(person, readings, now)
        )
        found = next(free, None)
        return found, None if found else Hitch.BUSY

    def _write(
        self,
        office: Office,
        wish: _Wish,
        person: Person,
        step: CatchUp,
        commit: str,
        readings: Readings,
    ) -> bool:
        words = sentence("catchup.ask", state=state_of(step), main=step.main, branch=step.branch)
        try:
            letter = self._commands.write(person.id, speaking(office.language)(words))
        except (NotSteerableError, UnknownPersonError, OSError) as error:
            logger.info("Die Bitte aufzuholen ging nicht hinaus: %s", error)
            wish.turn = replace(wish.turn, hitch=Hitch.BUSY)
            return False
        cards = _cards_of(person, readings)
        wish.asked = _Asked(person.id, person.mailbox or "", letter, self._now(), commit, cards)
        wish.ended = None
        wish.turn = replace(wish.turn, stage=Stage.ASKED, who=person.name)
        return True

    def _take_back(self, wish: _Wish) -> None:
        if wish.asked and wish.turn.stage is Stage.ASKED:
            with suppress(UnknownLetterError, NotSteerableError):
                self._commands.retract(wish.asked.mailbox, wish.asked.letter)

    def _office(self, office: str) -> Office:
        found = next((each for each in self._readings().offices if each.id == office), None)
        if found is None:
            raise UnknownOfficeError
        return found


def _has_time(person: Person, readings: Readings, now: datetime) -> bool:
    """Auch, wer an einer eigenen Karte sitzt und gerade nichts tut: Der Nutzer will es so."""
    board = readings.at_board.get(person.office, _NO_BOARD)
    return is_idle(person, replace(board, held=()), readings.helpers, now)


def _is_gone(person: Person | None) -> bool:
    return person is None or person.condition is Condition.AWAY


def _cards_of(person: Person, readings: Readings) -> frozenset[int]:
    """Was sie hat oder eben zugestellt bekam."""
    board = readings.at_board.get(person.office, _NO_BOARD)
    held = (each.number for each in board.held if each.by.id == person.id)
    return frozenset(held) | {out.number for out in board.dispatch.out if out.to.id == person.id}


def _wish(row: BranchRow, contents: Contents, waiting: Mapping[int, int]) -> _Wish:
    """Wem der Branch gehört: wer ihn machte, sonst, wer seine Karte baute."""
    card = contents.cards.get(row.card) if row.card else None
    maker = row.maker
    person = maker.person.id if maker.person else None
    role = maker.role.name if maker.role else maker.person.own_role if maker.person else None
    role = role or (_builder(card) if card else None)
    owner, lag = role or maker.name, row.state.lag
    turn = Turn(
        row.state.branch.name or "",
        owner,
        # Das ändert keine Runde mehr: Der Nutzer soll es gleich sehen.
        hitch=None if person or role else Hitch.NOBODYS,
        waiting=waiting.get(row.card or 0, 0),
    )
    return _Wish(turn, lag.behind if lag else 0, person, role, owner)


def _builder(card: Card) -> str | None:
    built = next((each.role for each in reversed(card.builders) if each.role), None)
    return built or (card.meant_for.name if card.meant_for else None)


def _step(branch: str, drift: Drift | None) -> CatchUp | None:
    lag = drift.lags.get(branch) if drift else None
    if drift is None or lag is None or not lag.can_be_asked:
        return None
    return CatchUp(branch, drift.main.name, lag.behind, lag.conflicts)
