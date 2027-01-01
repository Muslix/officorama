"""Was aus den Dateien eines Projekts ins Wissen seines Büros gehört (docs/adr/0052-wissen.md)."""

import re
from collections.abc import Collection, Iterator
from datetime import datetime
from functools import lru_cache

from officorama.board.domain.actors import USER, Actor
from officorama.board.domain.insight import Kind
from officorama.board.domain.knowledge import Found, InsightDraft, folded
from officorama.board.domain.wording import LONGEST_NAME, LONGEST_TITLE, cut
from officorama.team.domain.team import Leftover, Note, Team

_BETWEEN = re.compile(r"\s*[,/]\s*(?:(?:und|and)\s+)?|\s+(?:und|and)\s+")


def in_files(left: Leftover, now: datetime) -> tuple[Found, ...]:
    """Die Zettel aus `BRETT.md` und was in `AUFGABEN.md` als entschieden steht."""
    return (
        *(_note(note, now) for note in left.notes),
        *(
            Found(_draft(Kind.DECISION, text), USER, now, origin_of(Kind.DECISION, text))
            for text in left.decisions
        ),
    )


def still_in_files(team: Team | None, known: Collection[str]) -> int:
    """Wie viele davon noch nicht im Wissen stehen. `known` sind die `origin` der Einträge dort."""
    if team is None:
        return 0
    return len(_origins(team.leftover.notes, team.leftover.decisions) - set(known))


def origin_of(kind: Kind, text: str) -> str:
    return f"{kind}:{folded(text)}"


@lru_cache(maxsize=32)
def _origins(notes: tuple[Note, ...], decisions: tuple[str, ...]) -> frozenset[str]:
    """Zweimal je Sekunde gefragt, die Dateien ändern sich selten."""
    return frozenset(
        (
            *(origin_of(Kind.TECHNIQUE, note.technique) for note in notes),
            *(origin_of(Kind.DECISION, text) for text in decisions),
        )
    )


def _note(note: Note, now: datetime) -> Found:
    author = note.author or "BRETT.md"
    roles = tuple(_roles(note.audience))
    return Found(
        _draft(Kind.TECHNIQUE, note.technique, note.evidence, roles),
        # Wer es damals war, weiß niemand mehr. Die Rolle steht da, und sie darf es ändern.
        Actor(f"brett:{folded(author)}", cut(author, LONGEST_NAME), cut(author, LONGEST_NAME)),
        _day(note.date) or now,
        origin_of(Kind.TECHNIQUE, note.technique),
    )


def _draft(kind: Kind, text: str, proof: str = "", roles: tuple[str, ...] = ()) -> InsightDraft:
    title = cut(text, LONGEST_TITLE)
    return InsightDraft(kind, title, "" if title == text else text, proof, roles)


def _roles(audience: str) -> Iterator[str]:
    for part in _BETWEEN.split(audience):
        if role := part.strip(" .–—-"):
            yield role


def _day(text: str) -> datetime | None:
    try:
        return datetime.strptime(text.strip()[:10], "%d.%m.%Y").astimezone()
    except ValueError:
        return None
