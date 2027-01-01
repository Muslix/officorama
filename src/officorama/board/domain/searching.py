"""Was die Suche des Nutzers am Board findet und an welcher Stelle einer Karte es steht
(docs/adr/0076-suche-am-board.md)."""

import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from enum import StrEnum
from itertools import islice

from officorama.board.domain.actors import Actor
from officorama.board.domain.card import Card, called
from officorama.board.domain.history import Entry, What

BEFORE = 24
"""So viele Zeichen stehen im Ausschnitt höchstens vor dem Wort."""
AFTER = 72
"""Und so viele höchstens ab seinem Anfang, außer das Wort selbst ist länger."""
_MOST_TRIED = 50
"""So viele Vorkommen je Wort vergleicht ein Ausschnitt: „e“ steht tausendmal in einem Text."""
_NUMBER = re.compile(r"#(\d+)")


class Field(StrEnum):
    """Die deutschen Werte stehen so in der Schnittstelle (docs/spec.md, Abschnitt 5)."""

    DONE_WHEN = "fertig_wenn"
    DESCRIPTION = "beschreibung"
    FILES = "dateien"
    BENEFIT = "nutzen"
    FIRST_STEP = "erster_schritt"
    HANDOVER = "uebergabe"
    COMMENT = "kommentar"


@dataclass(frozen=True, slots=True)
class Place:
    """Wo an der Karte ein Wort steht, das ihre Nummer und ihr Titel nicht zeigen."""

    field: Field
    excerpt: str
    who: Actor | None = None
    """Von wem der Kommentar oder die Übergabe ist."""
    comment: int | None = None
    """Der wievielte Kommentar es ist, der älteste ist 0."""


@dataclass(frozen=True, slots=True)
class Hit:
    number: int
    places: tuple[Place, ...]
    """So wenige, dass jedes Wort zu sehen ist. Leer, wenn alle in Nummer und Titel stehen."""


@dataclass(frozen=True, slots=True)
class _Passage:
    field: Field
    text: str
    who: Actor | None = None
    comment: int | None = None


type _Held = tuple[_Passage, int, int, list[str]]
"""Ein Text der Karte, wo er im Ganzen beginnt und endet, und welche Wörter darin stehen."""


def wanted(words: str) -> tuple[str, ...]:
    """Die einzelnen Suchwörter. „#12“ meint die Nummer 12."""
    found = (
        _NUMBER.sub(r"\1", word) if _NUMBER.fullmatch(word) else word for word in words.split()
    )
    return tuple(dict.fromkeys(_small(word) for word in found))


def hit(card: Card, entries: Iterable[Entry], words: Sequence[str]) -> Hit | None:
    """Ob jedes Wort irgendwo an der Karte steht, auch jedes in einem anderen Feld. `entries` sind
    ihre Kommentare und Übergaben, das Älteste zuerst."""
    seen = _small(f"{called(card)} {card.texts.title}")
    missing = [word for word in words if word not in seen]
    if not missing:
        return Hit(card.number, ())
    written = list(_passages(card, entries))
    # Alles auf einmal: So kosten die vielen Karten, die nicht passen, am wenigsten.
    whole = _small("\n".join([each.text for each in written]))
    for word in missing:
        if word not in whole:
            return None
    held: list[_Held] = []
    at = 0
    for each in written:
        end = at + len(each.text)
        held.append((each, at, end, [word for word in missing if whole.find(word, at, end) >= 0]))
        at = end + 1
    places: list[Place] = []
    left = missing
    while left:
        best = _richest(whole, held, left)
        said = excerpt(best.text, [word for word in left if word in _small(best.text)])
        places.append(Place(best.field, said, best.who, best.comment))
        # Was im selben Text zu weit weg steht, zeigt er nicht: Das braucht einen eigenen.
        small = _small(said)
        left = [word for word in left if word not in small]
    return Hit(card.number, tuple(places))


def _richest(whole: str, held: Iterable[_Held], words: Sequence[str]) -> _Passage:
    """Der Text, in dem die meisten Wörter beieinanderstehen. Bei gleich vielen gewinnt der, in dem
    mehr davon stehen, dann der erste."""
    some = [(each, at, end, [word for word in words if word in has]) for each, at, end, has in held]
    # Der reichste zuerst: Meist zeigt er gleich alle, und die übrigen braucht niemand.
    some.sort(key=lambda each: len(each[3]), reverse=True)
    best, most = some[0][0], 0
    for each, at, end, here in some:
        if len(here) <= most:
            break
        near = len(here) if end - at <= BEFORE + AFTER else _densest(whole, here, at, end)[1]
        if near > most:
            best, most = each, near
    return best


def excerpt(text: str, words: Sequence[str]) -> str:
    """Eine Zeile rund um die Stelle, an der die meisten Wörter beieinanderstehen."""
    flat = " ".join(text.split())
    if len(flat) <= BEFORE + AFTER:
        return flat
    small = _small(flat)
    at, _ = _densest(small, words, 0, len(small))
    longest = max(len(word) for word in words if small.startswith(word, at))
    start, end = max(0, at - BEFORE), at + max(AFTER, longest)
    # So weit reichen die Wörter, die hier beieinanderstehen: Davor darf nichts wegfallen.
    last = max(
        small.find(word, at, end) + len(word) for word in words if small.find(word, at, end) >= 0
    )
    # An ganzen Wörtern trennen, wenn dort eines endet.
    if start:
        start = flat.find(" ", start, at) + 1 or start
    if end < len(flat):
        gap = flat.rfind(" ", last, end + 1)
        end = end if gap < 0 else gap
    return ("… " if start else "") + flat[start:end] + (" …" if end < len(flat) else "")


def _densest(small: str, words: Sequence[str], begin: int, end: int) -> tuple[int, int]:
    """Wo das erste Wort der Stelle beginnt, ab der die meisten beieinanderstehen, und wie viele."""
    best, most = begin, 0
    reach = [(word, max(AFTER, len(word))) for word in words]
    starts = [
        at for word in words for at in islice(_places_of(word, small, begin, end), _MOST_TRIED)
    ]
    for at in sorted(starts):
        near = 0
        for word, far in reach:
            if small.find(word, at, min(end, at + far)) >= 0:
                near += 1
        if near > most:
            best, most = at, near
        if near == len(words):
            break
    return best, most


def _passages(card: Card, entries: Iterable[Entry]) -> Iterator[_Passage]:
    """In der Reihenfolge, in der eine Stelle vorgeht. Von den Übergaben gilt nur die neueste."""
    texts = card.texts
    yield _Passage(Field.DONE_WHEN, texts.done_when)
    yield _Passage(Field.DESCRIPTION, texts.description)
    for file in texts.files:
        yield _Passage(Field.FILES, file)
    yield _Passage(Field.BENEFIT, texts.benefit)
    yield _Passage(Field.FIRST_STEP, texts.first_step)
    comments: list[Entry] = []
    handover: Entry | None = None
    for entry in entries:
        if entry.what is What.COMMENTED:
            comments.append(entry)
        else:
            handover = entry
    if handover:
        yield _Passage(Field.HANDOVER, _said(handover), handover.who)
    for index, entry in reversed(list(enumerate(comments))):
        yield _Passage(Field.COMMENT, _said(entry), entry.who, index)


def _said(entry: Entry) -> str:
    """Mit den Dateien, die daran hängen: Auch ihre Namen sind dort zu lesen."""
    return "\n".join((entry.text, *entry.files))


def _places_of(word: str, text: str, begin: int, end: int) -> Iterator[int]:
    at = text.find(word, begin, end)
    while at >= 0:
        yield at
        at = text.find(word, at + 1, end)


def _small(text: str) -> str:
    """Klein geschrieben und genauso lang: Sonst zeigte ein Ausschnitt nach einem „İ“ daneben.
    Und jeder Buchstabe für sich: „Σ“ hieße am Ende eines Worts sonst anders als mittendrin, und
    ein Ausschnitt endet woanders als sein Text."""
    small = text.lower().replace("ς", "σ")
    if len(small) == len(text):
        return small
    return "".join(low if len(low := each.lower()) == 1 else each for each in text)
