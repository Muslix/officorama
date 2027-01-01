"""Karten, die nur eine bestimmte Antwort des Nutzers freigibt (docs/adr/0087-nur-diese-antwort.md).

Anders als bei einer Frage ohne Bedingung zählt hier auch eine ausgeblendete: Sonst machte wer
gefragt hat den Weg frei, indem er seine Frage zurückzieht.
"""

from collections.abc import Iterable
from enum import StrEnum

from officorama.board.domain.card import Card, Contents, OnlyIf, Texts
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.board.domain.wording import cut
from officorama.shared.language import Sentence, sentence

SHORT = 60
"""So viele Zeichen einer Antwort stehen in dem Satz, warum eine Karte wartet."""


class Gate(StrEnum):
    """Was die Antwort des Nutzers für die Karte heißt. Die Werte stehen in der Schnittstelle."""

    OPEN = "offen"
    GRANTED = "frei"
    REFUSED = "andere_antwort"
    OWN_WORDS = "eigene_worte"
    """Freier Text gibt nie frei, auch wenn er nach Zustimmung klingt."""
    HIDDEN = "ausgeblendet"
    GONE = "keine_frage"
    """Nach einem Verlust von `board.db` kann die Nummer etwas anderes sein."""


_NEEDS = {
    Gate.OPEN: "cards.need_only",
    Gate.REFUSED: "cards.need_refused",
    Gate.OWN_WORDS: "cards.need_own_words",
    Gate.HIDDEN: "cards.need_hidden",
    Gate.GONE: "cards.need_gone",
}


def gate_of(only: OnlyIf, contents: Contents) -> Gate:
    question = contents.questions.get(only.number)
    if question is None:
        return Gate.GONE
    chosen = question.answer in question.answers
    if chosen and question.answer in only.answers:
        return Gate.GRANTED
    if question.hidden:
        return Gate.HIDDEN
    if question.answer is None:
        return Gate.OPEN
    return Gate.REFUSED if chosen else Gate.OWN_WORDS


def condition_at(card: Card, number: int) -> OnlyIf | None:
    return next((each for each in card.texts.only_if if each.number == number), None)


def refused_at(card: Card, contents: Contents) -> tuple[int, ...]:
    """Wo der Nutzer geantwortet hat, aber nicht so, dass sie frei wäre."""
    against = (Gate.REFUSED, Gate.OWN_WORDS)
    return tuple(each.number for each in card.texts.only_if if gate_of(each, contents) in against)


def gate_need(only: OnlyIf, contents: Contents) -> str | Sentence:
    """Worauf die Karte wartet, mit dem Grund."""
    gate, number = gate_of(only, contents), str(only.number)
    if gate is Gate.GRANTED:
        return number
    question = contents.questions.get(only.number)
    answer = " ".join((question.answer or "").split()) if question else ""
    return sentence(
        _NEEDS[gate], number=number, answer=cut(answer, SHORT), only=answers_in(only.answers)
    )


def answers_in(answers: Iterable[str]) -> str:
    return " / ".join(answers)


def settled(texts: Texts, contents: Contents) -> tuple[OnlyIf, ...]:
    """Je Frage eine Bedingung, in der Reihenfolge von „Braucht“, und die Antworten wie an der
    Frage. Ohne Antwort ist es keine Bedingung, und mit der Voraussetzung geht auch sie."""
    wanted: dict[int, list[str]] = {}
    for each in texts.only_if:
        wanted.setdefault(each.number, []).extend(" ".join(one.split()) for one in each.answers)
    return tuple(
        OnlyIf(number, _in_order(wanted[number], number, contents))
        for number in texts.needs
        if wanted.get(number)
    )


def _in_order(answers: Iterable[str], number: int, contents: Contents) -> tuple[str, ...]:
    question = contents.questions.get(number)
    known = question.answers if question else ()
    given = tuple(dict.fromkeys(answers))
    return (
        *(each for each in known if each in given),
        *(each for each in given if each not in known),
    )


def loosens(old: Texts, new: Texts) -> bool:
    """Ob eine Karte danach leichter frei wird. Neue Bedingungen und strengere sind keine Lücke."""
    after = {each.number: set(each.answers) for each in new.only_if}
    return any(
        each.number in new.needs
        and (each.number not in after or not after[each.number] <= set(each.answers))
        for each in old.only_if
    )


def check_conditions(old: Texts | None, new: Texts, contents: Contents) -> None:
    """Nur, was dazukam oder sich änderte: Was schon dasteht, darf auch bleiben."""
    for each in new.only_if:
        if old and each in old.only_if:
            continue
        number, question = each.number, contents.questions.get(each.number)
        if question is None:
            raise RefusedError(Reason.ONLY_QUESTIONS, number=number)
        if not question.answers:
            raise RefusedError(Reason.NO_CHOICE, number=number)
        if not set(each.answers) <= set(question.answers):
            answers = answers_in(question.answers)
            raise RefusedError(Reason.NOT_AN_ANSWER, number=number, answers=answers)
