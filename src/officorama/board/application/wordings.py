"""Was `aufgaben`, `karte` und der Einstieg gleich sagen."""

from collections.abc import Iterator, Mapping, Sequence
from datetime import datetime, timedelta

from officorama.board.application.answers import shortened
from officorama.board.domain.actors import Actor
from officorama.board.domain.card import Card, Contents, Priority, Question, called
from officorama.board.domain.observations import Observation
from officorama.board.domain.replies import is_same, wanted_at
from officorama.board.domain.wording import cut
from officorama.shared.language import Say, Sentence, sentence

ANSWERS = 3
FRESH = timedelta(days=7)
"""So lange gilt eine Antwort des Nutzers als neu. Ob die Sitzung sie schon kennt, weiß niemand."""
NUMBERS = 10
"""So viele Nummern zählt eine Zeile auf."""
SHORT = 55
"""So viele Zeichen eines Titels stehen in einer Liste."""

_PRIORITIES: Mapping[Priority, Sentence] = {
    Priority.URGENT: sentence("desk.priority_urgent"),
    Priority.HIGH: sentence("desk.priority_high"),
    Priority.LOW: sentence("desk.priority_low"),
}


def priority_of(card: Card) -> Sentence | None:
    """Eine gewöhnliche ist keine Rede wert."""
    return _PRIORITIES.get(card.priority)


def visible(contents: Contents) -> list[Card]:
    """In der Reihenfolge, in der sie in ihren Spalten liegen."""
    return sorted(
        (card for card in contents.cards.values() if not card.hidden), key=lambda card: card.place
    )


def questions_of(actor: Actor, contents: Contents) -> list[Question]:
    """Auch die von früheren Sitzungen derselben Rolle: Ihre Arbeit macht jetzt diese. Und die von
    anderen, deren Antwort sie braucht."""
    return [
        question
        for question in contents.questions.values()
        if not question.hidden
        and (is_same(question.asked_by, actor) or wanted_at(question, contents).fits(actor))
    ]


def recent_answers(
    questions: Sequence[Question], now: datetime, say: Say, limit: int
) -> Iterator[str]:
    """Was der Nutzer in den letzten Tagen geantwortet hat, das Neueste zuerst."""
    answered = [
        (each.answered_at, each)
        for each in questions
        if each.answered_at and each.answered_at >= now - FRESH
    ]
    answered.sort(key=lambda pair: pair[0], reverse=True)
    for _, each in answered[:ANSWERS]:
        yield say(
            sentence(
                "desk.answered",
                number=called(each),
                question=cut(each.text, SHORT),
                answer=shortened(each, limit),
            )
        )


def numbers_of(items: Sequence[Card | Question]) -> str:
    """Höchstens so viele, wie eine Zeile verträgt."""
    shown = ", ".join(called(each) for each in items[:NUMBERS])
    return f"{shown} …" if len(items) > NUMBERS else shown


def named(actor: Actor) -> str | Sentence:
    """„du“ hielte die Sitzung für sich selbst."""
    return sentence("cards.the_user") if actor.is_user else actor.name


def hint(observation: Observation) -> Sentence:
    """Für jemanden, den es jetzt betrifft. Dass es keine Anweisung ist, steht immer dabei."""
    text = " ".join(observation.text.split())
    author = observation.by
    # Die Rolle, nicht der Name: Den kennt außerhalb des Büros niemand.
    by = sentence("observed.by", who=author.role or author.name)
    if author.is_user:
        by = sentence("observed.by_user")
    if not observation.proof:
        return sentence("observed.hint", by=by, text=text)
    proof = " ".join(observation.proof.split())
    return sentence("observed.hint_proof", by=by, text=text, proof=proof)
