"""Was an offenen Karten auffallen kann, ohne dass jemand sie öffnet (ADR 0090)."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from officorama.board.domain.actors import Actor
from officorama.board.domain.card import Column, Contents
from officorama.board.domain.dispatch import MOVES
from officorama.board.domain.handing_in import HandedIn
from officorama.board.domain.history import Entry, What
from officorama.board.domain.rules import waits_for

RETURNS = (What.REOPENED, What.BOUNCED, What.CHECK_AGAIN)
"""Danach ist wieder etwas zu tun, egal was schon im Hauptbranch liegt."""
_OPEN = (Column.NEXT, Column.RUNNING, Column.CHECKING)


@dataclass(frozen=True, slots=True)
class OpenCard:
    number: int
    title: str
    column: Column
    holder: Actor | None
    handed_in: HandedIn | None
    since: datetime | None = None
    """Seit wann sie in ihrer Spalte liegt, soweit es im Verlauf steht."""
    returned: datetime | None = None
    """Wann sie zuletzt zurückkam; `None`, wenn noch nie."""
    hidden_needs: tuple[int, ...] = ()
    """Worauf sie wartet, obwohl es ausgeblendet ist."""


def open_cards(contents: Contents, moves: Iterable[Entry]) -> tuple[OpenCard, ...]:
    """`moves`: mindestens die Einträge aus `dispatch.MOVES`."""
    since: dict[int, datetime] = {}
    back: dict[int, datetime] = {}
    for entry in sorted(moves, key=lambda entry: entry.at):
        if entry.what in MOVES:
            since[entry.number] = entry.at
        if entry.what in RETURNS:
            back[entry.number] = entry.at
    return tuple(
        OpenCard(
            card.number,
            card.texts.title,
            card.column,
            card.holder,
            card.handed_in,
            since.get(card.number),
            back.get(card.number),
            tuple(each for each in waits_for(card, contents) if _is_hidden(each, contents))
            if card.column is Column.NEXT
            else (),
        )
        for card in sorted(contents.cards.values(), key=lambda card: card.number)
        if card.column in _OPEN and not card.hidden
    )


def _is_hidden(number: int, contents: Contents) -> bool:
    question = contents.questions.get(number)
    return question is not None and question.hidden
