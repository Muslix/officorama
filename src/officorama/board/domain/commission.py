"""Aufträge: Der Nutzer schreibt mehrere Wünsche in einen Text, und die Leitung macht daraus Karten
(docs/adr/0082-auftraege.md).

Wie weit einer ist, steht nirgends: Es folgt jedes Mal aus seinen Karten.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

from officorama.board.domain.actors import Actor
from officorama.board.domain.card import Card, Column, Contents, Verdict
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.board.domain.wording import cut, note
from officorama.shared.language import sentence


class Stage(StrEnum):
    """Die Werte stehen in der Schnittstelle (docs/spec.md, Abschnitt 5)."""

    NEW = "neu"
    """Die Leitung hat noch keine Karte daraus gemacht."""
    RUNNING = "laeuft"
    """Auch, wenn alle bisherigen Karten fertig sind und die Leitung noch nicht gemeldet hat, dass
    es alle sind."""
    DONE = "fertig"
    """Er ist aufgeteilt, und alle seine Karten sind es. Kommt noch eine dazu, läuft er wieder."""


@dataclass(frozen=True, slots=True)
class Commission:
    """Vom Nutzer. Sein Text ändert sich nie: Was dazukommt, ist ein neuer Auftrag."""

    number: int
    """Zählt für sich, wie bei den Beiträgen."""
    text: str
    at: datetime
    hidden: bool = False
    """Der Nutzer hat ihn zurückgezogen oder abgelegt. Seine Karten bleiben, wie sie sind."""
    split: str | None = None
    """Womit die Leitung meldete, dass alle Wünsche darin Karten sind. `None`: noch nicht. An den
    Karten allein sieht man es nicht, denn sie kann nach der ersten aufgehört haben. Verliert er
    danach eine Karte, gilt die Meldung nicht mehr (`robbed`)."""


@dataclass(frozen=True, slots=True)
class Progress:
    commission: Commission
    stage: Stage
    cards: tuple[Card, ...]
    """Ohne die ausgeblendeten, nach ihrer Nummer."""
    waiting: tuple[int, ...]
    """Fragen und Ideen, bei denen der Nutzer dran ist."""

    @property
    def done(self) -> int:
        return sum(card.column is Column.DONE for card in self.cards)


def commissioned(text: str, at: datetime, actor: Actor, known: Iterable[Commission]) -> Commission:
    if not actor.is_user:
        raise RefusedError(Reason.ONLY_USER_COMMISSIONS)
    number = max((each.number for each in known), default=0) + 1
    return Commission(number, note(text, sentence("cards.field_commission")), at)


def commission_of(known: Iterable[Commission], number: int, *, hidden: bool = False) -> Commission:
    """`hidden`: Auch ein abgelegter ist recht."""
    found = next((each for each in known if each.number == number), None)
    if found is None:
        raise RefusedError(Reason.NO_COMMISSION, number=number)
    if found.hidden and not hidden:
        raise RefusedError(Reason.COMMISSION_HIDDEN, number=number)
    return found


def put_away(commission: Commission, hidden: bool, actor: Actor, contents: Contents) -> Commission:
    """Nicht, solange noch Karten daraus laufen: Dann verschwände er bei der Leitung mitten im
    Aufteilen. Die Seite kann einen älteren Stand zeigen."""
    if not actor.is_user:
        raise RefusedError(Reason.ONLY_USER_COMMISSIONS)
    progress = progress_of(commission, contents)
    if hidden and not commission.hidden and progress.stage is Stage.RUNNING and progress.cards:
        raise RefusedError(Reason.COMMISSION_RUNS, number=commission.number)
    return replace(commission, hidden=hidden)


def split_up(commission: Commission, text: str, actor: Actor, contents: Contents) -> Commission:
    """Alle Wünsche darin sind Karten."""
    if not actor.leads:
        raise RefusedError(Reason.ONLY_LEAD)
    if progress_of(commission, contents).stage is Stage.NEW:
        raise RefusedError(Reason.COMMISSION_WITHOUT_CARDS, number=commission.number)
    return replace(commission, split=note(text, sentence("cards.field_split")))


def robbed(
    commissions: Iterable[Commission], before: Contents, after: Contents
) -> tuple[Commission, ...]:
    """Welche davon eine Karte verlieren, die vorher zu sehen war. Einem Wunsch fehlt damit seine
    Karte, und die Leitung muss noch einmal nachsehen."""
    return tuple(
        replace(each, split=None)
        for each in commissions
        if each.split is not None and _seen(each, before) - _seen(each, after)
    )


def _seen(commission: Commission, contents: Contents) -> set[int]:
    return {card.number for card in progress_of(commission, contents).cards}


def progress_of(commission: Commission, contents: Contents) -> Progress:
    every = [
        card for _, card in sorted(contents.cards.items()) if card.commission == commission.number
    ]
    cards = tuple(card for card in every if not card.hidden)
    if not every:
        stage = Stage.NEW
    elif commission.split is not None and all(card.column is Column.DONE for card in cards):
        stage = Stage.DONE  # Auch, wenn der Nutzer jede ausgeblendet oder abgelehnt hat.
    else:
        stage = Stage.RUNNING
    return Progress(commission, stage, cards, _waiting(cards, contents))


def _waiting(cards: Sequence[Card], contents: Contents) -> tuple[int, ...]:
    """Fragen an einer seiner Karten und solche, auf die eine davon wartet, dann Ideen, die nur er
    einplanen kann. Was die Leitung selbst zurückstellte, holt sie auch selbst zurück."""
    numbers = {card.number for card in cards}
    needed = {need for card in cards if card.column is not Column.DONE for need in card.texts.needs}
    questions = (
        each.number
        for each in contents.questions.values()
        if each.answer is None
        and not each.hidden
        and (each.card in numbers or each.number in needed)
    )
    return (*questions, *(card.number for card in cards if _is_up_to_the_user(card)))


def _is_up_to_the_user(card: Card) -> bool:
    return card.column is Column.IDEAS and card.verdict is not Verdict.SHELVED


def to_split(commissions: Iterable[Commission]) -> tuple[Commission, ...]:
    """Woraus die Leitung noch Karten machen soll, auch, wenn es schon welche gibt."""
    return tuple(each for each in commissions if not each.hidden and each.split is None)


def headline(commission: Commission, limit: int) -> str:
    """Seine erste Zeile."""
    return cut(commission.text.split("\n", 1)[0], limit)


def returning_commissions(
    saved: Sequence[Commission], now: Sequence[Commission]
) -> dict[int, Commission]:
    """Je Nummer in der Sicherung, welcher Auftrag das heute ist. Nach einem Verlust von `board.db`
    zählt das Board wieder von vorn: Ist die Nummer vergeben, bekommt er die nächste freie."""
    there = {(each.at, each.text): each for each in now}
    taken = {each.number for each in now}
    free = max(taken | {each.number for each in saved}, default=0)
    found = dict[int, Commission]()
    for each in saved:
        if today := there.get((each.at, each.text)):
            found[each.number] = today
        elif each.number in taken:
            free += 1
            found[each.number] = replace(each, number=free)
        else:
            found[each.number] = each
    return found
