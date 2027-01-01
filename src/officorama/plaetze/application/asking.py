"""Wie eine Sitzung mit dem Werkzeug `platz` einen Platz holt und zurückgibt."""

from collections.abc import Callable
from contextlib import suppress
from dataclasses import replace
from datetime import datetime

from officorama.plaetze.domain.limits import called, same
from officorama.plaetze.domain.line import LAPSES, Request, Stand
from officorama.plaetze.ports.line_store import LineError, LineStore, Sheet, Wait
from officorama.shared.language import Say, Sentence, sentence

PATIENCE = 5
"""Sekunden. So lange wartet das Werkzeug auf das Büro; ein offenes antwortet vorher."""
STEP = 0.25


class SlotDesk:
    def __init__(
        self,
        store: LineStore,
        person: str,
        say: Say,
        now: Callable[[], datetime],
        *,
        wait: Wait,
        new_id: Callable[[], str],
        command: str = "",
    ) -> None:
        """`command`: wie ein Skript auf diesem PC wartet und startet."""
        self._store = store
        self._person = person
        self._say = say
        self._now = now
        self._wait = wait
        self._new_id = new_id
        self._command = command

    def ask(self, program: str, count: int) -> str:
        name = called(program)
        try:
            request = self._asked(name, count)
            for _ in range(round(PATIENCE / STEP)):
                if request.stand is not Stand.ASKED:
                    break
                self._wait(STEP)
                with self._store.changing() as sheet:
                    request = sheet.find(request.id) or request
            return self._answer(request)
        except LineError:
            return self._say(sentence("slots.closed", program=name))

    def give_back(self, program: str) -> str:
        """Auch eine Anfrage, die noch wartet."""
        name = called(program)
        with suppress(LineError), self._store.changing() as sheet:
            mine = [each.id for each in self._mine(sheet, name)]
            sheet.drop(mine)
            if mine:
                return self._say(sentence("slots.given_back", program=name))
        return self._say(sentence("slots.none_to_give_back", program=name))

    def _mine(self, sheet: Sheet, program: str) -> list[Request]:
        return [
            each
            for each in sheet.requests()
            if each.person == self._person and not each.by_command and same(each.program, program)
        ]

    def _asked(self, program: str, count: int) -> Request:
        """Fragt sie noch einmal, bleibt sie, wo sie in der Schlange steht."""
        with self._store.changing() as sheet:
            before = next((each for each in self._mine(sheet, program) if not each.used), None)
            if before and before.count == count:
                return before
            asked = before.asked if before else self._now()
            request = Request(self._new_id(), program, count, asked, person=self._person)
            sheet.drop([before.id] if before else [])
            sheet.put(request)
        return request

    def _answer(self, request: Request) -> str:
        """In einem Zug mit dem letzten Blick: Ist sie jetzt noch nicht dran, weckt sie das Büro."""
        with self._store.changing() as sheet:
            now = sheet.find(request.id) or request
            if now.stand in (Stand.ASKED, Stand.UNLIMITED, Stand.TOO_MANY):
                sheet.drop([now.id])
            elif now.stand is Stand.WAITING:
                sheet.put(replace(now, leaves=True))
            else:
                sheet.put(replace(now, told=True))
        said = self._say(self._words(now))
        if self._command and now.stand in (Stand.GRANTED, Stand.WAITING):
            script = sentence("slots.by_command", command=self._command)
            return f"{said}\n{self._say(script)}"
        return said

    def _words(self, request: Request) -> Sentence:
        match request.stand:
            case Stand.ASKED:
                return sentence("slots.closed", program=request.program)
            case Stand.UNLIMITED:
                return sentence("slots.unlimited", program=request.program)
            case Stand.TOO_MANY:
                return too_many(request)
            case Stand.WAITING:
                return sentence(
                    "slots.wait", program=request.program, rank=request.rank, count=request.count
                )
            case _:
                return yours("slots.granted", request)


def too_many(request: Request) -> Sentence:
    return sentence("slots.too_many", program=request.program, count=request.most)


def yours(key: str, request: Request) -> Sentence:
    """Bis wann sie ihn benutzen muss."""
    until = (request.granted or request.asked) + LAPSES
    return sentence(key, program=request.program, until=f"{until:%H:%M}", count=request.count)


def woken(request: Request) -> Sentence:
    """Was das Büro ihr schreibt, wenn sie dran ist."""
    match request.stand:
        case Stand.TOO_MANY:
            return too_many(request)
        case Stand.UNLIMITED:
            return sentence("slots.unlimited", program=request.program)
        case _:
            return yours("slots.your_turn", request)
