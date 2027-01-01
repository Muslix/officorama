"""Das Gespräch zwischen Nutzer und Sitzung, herausgelesen aus den Einträgen ihres Protokolls."""

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

from officorama.shared.language import Sentence
from officorama.sitzungen.domain.events import (
    QUESTION,
    Ending,
    Entry,
    Said,
    Told,
    ToolFinished,
    ToolStarted,
    TurnEnded,
    UserWrote,
    Woken,
)


class PartKind(StrEnum):
    USER = "du"
    SESSION = "sitzung"
    STEPS = "schritte"
    """Werkzeuge zwischen zwei Texten, nur gezählt."""
    QUESTION = "frage"
    """Eine Rückfrage. Beantwortet wird sie nicht hier."""
    INTERRUPTED = "abgebrochen"
    BROKEN = "fehler"
    AFRESH = "neubeginn"
    """Hier begann nach `/clear` ein neues Gespräch."""


@dataclass(frozen=True, slots=True)
class Part:
    id: str
    """Bleibt gleich, so oft man dieselbe Stelle liest."""
    kind: PartKind
    at: datetime | None
    """`None` nur beim Neubeginn."""
    text: str | Sentence = ""
    until: datetime | None = None
    """Bei Schritten: wann der letzte zu Ende war oder begann."""
    count: int = 0
    """So viele Schritte, oder so viele Anhänge an einer Nachricht."""


@dataclass(frozen=True, slots=True)
class TalkPage:
    parts: tuple[Part, ...]
    """Das Neueste zuletzt."""
    older: str | None
    """Hier geht es nach oben weiter; `None`, wenn nichts mehr davor steht."""
    newer: str
    """Ab hier steht, was noch dazukommt."""
    afresh: bool = False
    """Was die Seite schon zeigt, gilt nicht mehr: Diese Teile treten an seine Stelle."""


@dataclass(frozen=True, slots=True)
class Letter:
    """Was der Nutzer aus dem Büro schrieb."""

    text: str
    enclosures: int = 0


type ReadLetters = Callable[[str], Sequence[Letter]]
"""Findet die Nachrichten aus dem Büro in dem, was ein Hook der Sitzung gesagt hat."""


def parts_of(lines: Iterable[tuple[str, Iterable[Entry]]], letters: ReadLetters) -> list[Part]:
    """`lines` nennt je Zeile ihre Kennung und ihre Einträge."""
    found: list[Part] = []
    for line, entries in lines:
        number = 0
        for entry in entries:
            for part in _parts(entry, letters):
                found = joined(found, [replace(part, id=f"{line}:{number}")])
                number += 1
            if isinstance(entry, ToolFinished) and found and found[-1].kind is PartKind.STEPS:
                found[-1] = _longer(found[-1], entry.at)
    return found


def joined(before: Sequence[Part], after: Sequence[Part]) -> list[Part]:
    """Hintereinander. Schritte, zwischen denen nichts gesagt wurde, sind eine Zeile."""
    if not (before and after and before[-1].kind is after[0].kind is PartKind.STEPS):
        return [*before, *after]
    last, first = before[-1], after[0]
    both = replace(last, count=last.count + first.count)
    return [*before[:-1], _longer(both, first.until), *after[1:]]


def said_something(part: Part) -> bool:
    return part.kind not in (PartKind.STEPS, PartKind.AFRESH)


def _longer(steps: Part, until: datetime | None) -> Part:
    return replace(steps, until=max(filter(None, (steps.until, until)), default=None))


def _parts(entry: Entry, letters: ReadLetters) -> Iterable[Part]:
    match entry:
        case UserWrote(at=at, text=text) if text.strip():
            yield Part("", PartKind.USER, at, text.strip())
        case Woken(at=at, text=text) | Told(at=at, text=text):
            for letter in letters(text):
                yield Part("", PartKind.USER, at, letter.text, count=letter.enclosures)
        case Said(at=at, text=text):
            yield Part("", PartKind.SESSION, at, text.strip())
        case ToolStarted(at=at, helper=None, answer=str()):
            # Ohne Antwort ist es `call-started`: Derselbe Aufruf steht noch einmal da.
            if entry.tool == QUESTION:
                yield Part("", PartKind.QUESTION, at, entry.asks or entry.sentence)
            else:
                yield Part("", PartKind.STEPS, at, until=at, count=1)
        case TurnEnded(at=at, ending=Ending.INTERRUPTED):
            yield Part("", PartKind.INTERRUPTED, at)
        case TurnEnded(at=at, ending=Ending.BROKEN, reason=reason):
            yield Part("", PartKind.BROKEN, at, reason)
        case _:
            pass
