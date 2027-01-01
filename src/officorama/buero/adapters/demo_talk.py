"""Die Gespräche der Vorführung: aus dem Drehbuch und dem, was der Nutzer wirklich schreibt."""

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

from officorama.buero.adapters.demo_script import ScriptTalk
from officorama.buero.domain.readings import Person
from officorama.buero.ports.talks import Talks
from officorama.sitzungen.domain.talk import Part, PartKind, TalkPage
from officorama.steuerung.domain.post import Letter

REPLY = 3
"""So viele Sekunden nach einer Nachricht aus dem Büro kommt die Antwort."""
ON_A_PAGE = 10


@dataclass(frozen=True, slots=True)
class Talk:
    """Was an einem Tag bis jetzt gesagt wurde."""

    day: int
    parts: tuple[Part, ...] = ()
    answered: datetime | None = None
    """Wann zuletzt ein Zug mit einer Antwort endete."""


def talk_of(
    day: int,
    script: Iterable[ScriptTalk],
    letters: Iterable[Letter],
    reply: str,
    time: Callable[[float], datetime],
    now: datetime,
) -> Talk:
    """`time` sagt, wie spät es in welcher Sekunde dieses Tages ist."""
    lines: list[tuple[datetime, bool, Part]] = []
    for number, row in enumerate(script):
        at = time(row.second)
        steps = row.kind is PartKind.STEPS
        part = Part(
            f"{day}-{number}",
            row.kind,
            None if row.kind is PartKind.AFRESH else time(row.second - row.lasts),
            row.text,
            at if steps else None,
            row.count,
        )
        lines.append((at, row.final, part))
    for letter in letters:
        if letter.delivered and not letter.quiet:
            heard = Part(
                f"{day}-{letter.id}",
                PartKind.USER,
                letter.delivered,
                letter.text,
                count=letter.enclosures,
            )
            # Eine Sekunde der Vorführung ist länger als eine echte.
            at = letter.delivered + (time(REPLY) - time(0))
            answer = Part(f"{day}-{letter.id}-re", PartKind.SESSION, at, reply)
            lines += [(letter.delivered, False, heard), (at, True, answer)]
    said = sorted((line for line in lines if line[0] <= now), key=lambda line: line[0])
    return Talk(
        day,
        tuple(part for _, _, part in said),
        max((at for at, final, _ in said if final), default=None),
    )


class DemoTalks(Talks):
    """Eine Stelle ist der Tag und wie viele Teile davor stehen."""

    def __init__(self, talk: Callable[[str], Talk]) -> None:
        self._talk = talk

    def latest(self, person: Person) -> TalkPage:
        talk = self._talk(person.id)
        return _page(talk, len(talk.parts))

    def before(self, person: Person, place: str) -> TalkPage:
        talk = self._talk(person.id)
        return _page(talk, _index(talk, place) or 0)

    def after(self, person: Person, place: str) -> TalkPage:
        talk = self._talk(person.id)
        index = _index(talk, place)
        if index is None:
            newest = _page(talk, len(talk.parts))
            return TalkPage(newest.parts, newest.older, newest.newer, afresh=True)
        return TalkPage(talk.parts[index:], None, _place(talk, len(talk.parts)))


def _page(talk: Talk, end: int) -> TalkPage:
    begin = max(0, end - ON_A_PAGE)
    older = _place(talk, begin) if begin else None
    return TalkPage(talk.parts[begin:end], older, _place(talk, end))


def _place(talk: Talk, index: int) -> str:
    return f"{talk.day}:{index}"


def _index(talk: Talk, place: str) -> int | None:
    match = re.fullmatch(r"([0-9]{1,9}):([0-9]{1,9})", place)
    if not match or int(match[1]) != talk.day or int(match[2]) > len(talk.parts):
        return None
    return int(match[2])


def minutes(begin: datetime, lapse: int) -> Callable[[float], datetime]:
    """Anders als `Day.time` auch für das, was vor dem Beginn des Tages war."""
    return lambda second: begin + timedelta(seconds=second * lapse)
