"""Schreibt am Board mit, wo die Antworten des Nutzers sind. Jeder Schritt ist eine Transaktion:
Fragen zwei zugleich, bekommt sie einer (docs/adr/0071-antworten-zustellen.md)."""

from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager, suppress
from dataclasses import replace
from datetime import datetime

from officorama.board.application.answers import letter
from officorama.board.domain.actors import THE_OFFICE, Actor
from officorama.board.domain.card import Question
from officorama.board.domain.delivery import Delivery, Stand, back, received, reserved
from officorama.board.domain.history import Entry, What
from officorama.board.domain.refusals import BoardError, RefusedError
from officorama.board.domain.replies import Reply, replies_in
from officorama.board.ports.store import Sheet, Store
from officorama.shared.language import Say


class Replying:
    def __init__(self, store: Store, now: Callable[[], datetime]) -> None:
        self._store = store
        self._now = now

    def pending(self, office: str) -> Sequence[Reply]:
        with self._store.reading(office) as sheet:
            return tuple(replies_in(sheet.contents()))

    def move(self, office: str, reply: Reply, step: Callable[[Delivery], Delivery]) -> bool:
        """`False`, wenn inzwischen eine andere Antwort gilt oder jemand schneller war."""
        with self._store.changing(office) as sheet:
            known = sheet.contents().questions.get(reply.number)
            if known is None or known.hidden or known.version != reply.question.version:
                return False
            return self._move(sheet, known, step)

    @contextmanager
    def for_start(self, office: str, actor: Actor, say: Say) -> Generator[Sequence[str]]:
        """Die Nachrichten mit dem, was auf diese Person wartet, die gleich startet. Ab hier ist es
        für sie vergeben; startet sie nicht, wartet es wieder. Ein Board, das nicht zu lesen ist,
        hält keinen Start auf."""
        taken = list[Reply]()
        now = self._now()
        with suppress(BoardError, RefusedError):
            for each in self.pending(office):
                waits = each.delivery.stand is Stand.WAITING and each.wanted.fits(actor)
                if waits and self.move(office, each, lambda known: reserved(known, actor, now)):
                    taken.append(each)
        try:
            yield [say(letter(each)) for each in taken]
        except Exception:
            with suppress(BoardError, RefusedError):  # Dann merkt es die nächste Runde.
                for each in taken:
                    self.move(office, each, back)
            raise

    def receive(self, office: str, reply: Reply, actor: Actor) -> bool:
        """Er sah selbst nach."""
        now = self._now()
        return self.move(office, reply, lambda delivery: received(delivery, actor, now))

    def _move(self, sheet: Sheet, known: Question, step: Callable[[Delivery], Delivery]) -> bool:
        before = known.delivery
        new = step(before) if before else None
        if new is None or new == before:
            return False
        sheet.save_question(replace(known, delivery=new))
        who = new.to or THE_OFFICE
        sheet.add(Entry(known.number, self._now(), who, What.REPLIED, new.stand.value))
        return True
