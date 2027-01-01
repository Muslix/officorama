"""Nach der Karte weitermachen, mit leerem Kontext oder im selben Gespräch (Spec 8)."""

import asyncio
from collections.abc import Callable
from contextlib import suppress
from dataclasses import replace
from datetime import datetime
from threading import Lock
from typing import Protocol

from officorama.board.domain.refusals import BoardError
from officorama.buero.application.commands import Commands
from officorama.buero.domain.freshening import (
    Freshness,
    NotFreshableError,
    Stage,
    goes_alone,
)
from officorama.buero.domain.freshness import Mode, OfficeFreshness
from officorama.buero.domain.readings import Fresh
from officorama.buero.domain.state import Member, State
from officorama.buero.ports.attachments import Attachments
from officorama.buero.ports.freshness import FreshNotes
from officorama.buero.ports.roles import UnknownPersonError
from officorama.shared.language import Language, Sentence, sentence, speaking
from officorama.steuerung.domain.post import NotSteerableError


class Cards(Protocol):
    """Siehe `Dispatching`: Auch „Nächste Aufgabe von selbst“ vergibt Karten, und jede geht genau
    einmal hinaus."""

    def reserve(self, person: str, number: int, *, alone: bool) -> bool: ...

    def sent(self, person: str, number: int, letter: str) -> None: ...

    def release(self, person: str, number: int) -> None: ...


class Freshening:
    """Aus jedem Thread. Der Stand hinkt bis zu einer Sekunde nach, darum zählt für das, was schon
    geschehen ist, nur `notes`."""

    def __init__(
        self,
        notes: FreshNotes,
        attachments: Attachments,
        commands: Commands,
        cards: Cards,
        state: Callable[[], State],
        now: Callable[[], datetime],
        changed: Callable[[], None],
        before: Callable[[str, int], Sentence | None] = lambda _person, _number: None,
    ) -> None:
        """`before`: was eine Person vor dieser Karte tun soll."""
        self._before = before
        self._notes = notes
        self._attachments = attachments
        self._commands = commands
        self._cards = cards
        self._state = state
        self._now = now
        self._changed = changed
        self._lock = Lock()
        """Zwei Klicks zugleich, oder ein Klick und `tend`: Der zweite soll sehen, was der erste
        tat."""

    async def choose(self, office: str, choice: OfficeFreshness) -> None:
        await asyncio.to_thread(
            self._attachments.change, office, lambda place: replace(place, freshness=choice)
        )
        self._changed()

    def go_on(self, person: str, *, fresh: bool, alone: bool = False) -> None:
        """`fresh`: mit leerem Kontext, sonst im selben Gespräch. Gibt es eine nächste Karte, weckt
        eine Nachricht sie dazu. `alone`: Niemand hat einen Knopf gedrückt.

        Wirft `NotFreshableError`, wenn sie nicht so weit ist."""
        with self._lock:
            member, language = self._find(person)
            found = member.freshness
            if (
                found is None
                or found.stage not in (Stage.READY, Stage.WAITING, Stage.FAILED)
                or self._notes.fresh(person) != member.person.fresh
            ):
                raise NotFreshableError(sentence("fresh.not_now"))
            if found.missing:
                raise NotFreshableError(found.missing[0])
            if not fresh and found.next is None:
                raise NotFreshableError(sentence("fresh.no_next"))
            if found.next is None:
                self._begin(member, found, language, fresh=fresh)
                return
            # Erst der Eintrag am Board, dann die Nachricht (docs/adr/0050).
            self._reserve(person, found.next, alone=alone)
            try:
                letter = self._begin(member, found, language, fresh=fresh)
            except Exception:
                self._cards.release(person, found.next)
                raise
            if letter:
                self._cards.sent(person, found.next, letter)

    def tend(self) -> None:
        """Lässt alle weitermachen, die so weit sind, wo der Nutzer es eingeschaltet hat."""
        for office in self._state().offices:
            if office.office.freshness.mode is not Mode.ALONE:
                continue
            for member in office.members:
                found = member.freshness
                if found and goes_alone(member.person, office.office, found):
                    # Klappt es bei einer nicht, kommen die anderen trotzdem dran. Sie bleibt
                    # bereit, also versucht es die nächste Runde noch einmal.
                    with suppress(
                        NotFreshableError, UnknownPersonError, NotSteerableError, OSError
                    ):
                        self.go_on(member.person.id, fresh=found.keep is None, alone=True)

    def _begin(
        self, member: Member, found: Freshness, language: Language, *, fresh: bool
    ) -> str | None:
        """Liefert die Kennung der Nachricht. Nach dem Leeren gibt es sie erst später."""
        person = member.person
        before = person.fresh
        noted = Fresh(
            self._now(),
            found.card,
            found.submitted,
            tokens=person.context.tokens if person.context else None,
            next=found.next,
        )
        if fresh:
            noted = replace(noted, session=person.all_sessions[-1])
        first = self._before(person.id, found.next) if found.next else None
        words = _words(found, language, first, fresh=fresh)
        # Erst merken: Bricht das Programm danach ab, wird niemand ein zweites Mal geweckt.
        self._notes.note_fresh(person.id, noted)
        try:
            if fresh:
                order = self._commands.clear(person.id, words or None)
                self._notes.note_fresh(person.id, replace(noted, order=order))
                return None
            return self._commands.write(person.id, words)
        except Exception:
            with suppress(OSError, UnknownPersonError):
                self._notes.note_fresh(person.id, before)
            raise

    def _reserve(self, person: str, card: int, *, alone: bool) -> None:
        try:
            free = self._cards.reserve(person, card, alone=alone)
        except BoardError:
            raise NotFreshableError(sentence("fresh.board_silent")) from None
        if not free:
            raise NotFreshableError(sentence("fresh.card_given", number=str(card)))

    def _find(self, person: str) -> tuple[Member, Language]:
        for office in self._state().offices:
            for member in office.members:
                if member.person.id == person:
                    return member, office.office.language
        raise UnknownPersonError


def _words(found: Freshness, language: Language, first: Sentence | None, *, fresh: bool) -> str:
    """Leer, wenn für sie nichts bereitliegt."""
    if found.next is None:
        return ""
    next_, card = str(found.next), str(found.card)
    if found.next == found.card:
        words = sentence("fresh.wake_returned", next=next_)
    elif fresh:
        words = sentence("fresh.wake", next=next_)
    else:
        words = sentence("fresh.wake_same", card=card, next=next_)
    say = speaking(language)
    return f"{say(words)}\n\n{say(first)}" if first else say(words)
