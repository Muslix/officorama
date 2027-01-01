"""Wer die Antwort des Nutzers braucht (docs/adr/0071-antworten-zustellen.md)."""

from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from officorama.board.domain.actors import USER, Actor, Meant, same_role
from officorama.board.domain.card import Card, Contents, Question
from officorama.board.domain.delivery import Delivery, Stand
from officorama.shared.roles import LEAD

ALONE = timedelta(minutes=1)
"""So lange nach der Antwort hätte das Büro jeden gefunden, der da ist."""


@dataclass(frozen=True, slots=True)
class Wanted:
    """Zuerst einer von `first`, wenn er da ist, sonst jeder, den `meant` meint."""

    meant: Meant
    first: tuple[Actor, ...] = ()

    @property
    def name(self) -> str:
        return self.meant.name

    def fits(self, actor: Actor) -> bool:
        return self.is_first(actor) or self.meant.means(actor)

    def is_first(self, actor: Actor) -> bool:
        return any(each.id == actor.id for each in self.first)


@dataclass(frozen=True, slots=True)
class Reply:
    """Eine Antwort, mit der das Büro noch etwas zu tun hat."""

    question: Question
    delivery: Delivery
    wanted: Wanted
    title: str = ""
    """Der Karte, an der sie hängt."""
    reason: str = ""
    """Was der Nutzer dazu als Grund festhielt."""

    @property
    def number(self) -> int:
        return self.question.number


def wanted(question: Question, card: Card | None) -> Wanted:
    """Für wen sie ausdrücklich ist, sonst wer die Karte hat, sonst wessen Rolle sie bekommt, sonst
    wer gefragt hat. Gibt es eine Rolle, geht sie auch an deren nächste Sitzung.

    Der Nutzer ist es nie, auch wenn er die Karte selbst nahm: Er weiß, was er geantwortet hat."""
    asker, card = question.asked_by, _without_user(card) if card else None
    known = [card.holder] if card and card.holder else []
    known += [*reversed(card.builders)] if card else []
    if question.meant_for:
        return _for_role(Meant(question.meant_for), *known, asker)
    if card and card.holder:
        return wanted_by(card.holder)
    if card and card.meant_for and card.meant_for.person:
        person = card.meant_for.person
        same = next((each for each in (*known, asker) if each.id == person), None)
        return wanted_by(same) if same else Wanted(card.meant_for)
    if card and card.meant_for:
        return _for_role(card.meant_for, *known, asker)
    if known:
        return wanted_by(known[0])
    # Was der Nutzer selbst aus `AUFGABEN.md` mitbrachte, stand dort bei der Leitung.
    return _for_role(Meant(LEAD)) if asker.is_user else wanted_by(asker)


def _without_user(card: Card) -> Card:
    return replace(
        card,
        holder=None if card.holder and card.holder.is_user else card.holder,
        builders=tuple(each for each in card.builders if not each.is_user),
        meant_for=None if card.meant_for and card.meant_for.person == USER.id else card.meant_for,
    )


def wanted_at(question: Question, contents: Contents) -> Wanted:
    return wanted(question, _card_of(question, contents))


def reply_to(question: Question, contents: Contents) -> Reply | None:
    """`None`, solange sie offen ist oder wenn mit der Antwort nichts mehr zu tun ist."""
    if question.delivery is None or question.delivery.is_over or question.hidden:
        return None
    card = _card_of(question, contents)
    reasons = (
        each.reason
        for each in contents.insights.values()
        if each.question == question.number and each.is_valid
    )
    return Reply(
        question,
        question.delivery,
        wanted(question, card),
        card.texts.title if card else "",
        next(reasons, ""),
    )


def replies_in(contents: Contents) -> Iterator[Reply]:
    for question in contents.questions.values():
        if reply := reply_to(question, contents):
            yield reply


def may_receive(reply: Reply, actor: Actor, now: datetime) -> bool:
    """Ob er sie mitnimmt, wenn er selbst nachsieht. Wartet sie auf einen anderen, der da ist,
    bleibt sie dem: Seine Rolle allein reicht erst, wenn das Büro ihn nach `ALONE` nicht fand."""
    delivery = reply.delivery
    if not delivery.is_free:
        return False
    if reply.wanted.is_first(actor) or (delivery.to and delivery.to.id == actor.id):
        return True
    answered = reply.question.answered_at
    waited = answered is not None and now - answered >= ALONE
    return delivery.stand is Stand.WAITING and waited and reply.wanted.fits(actor)


def is_same(one: Actor, other: Actor) -> bool:
    """Dieselbe Sitzung oder eine, die ihre Arbeit weitermacht."""
    return one.id == other.id or same_role(one, other)


def _card_of(question: Question, contents: Contents) -> Card | None:
    return contents.cards.get(question.card) if question.card is not None else None


def wanted_by(actor: Actor) -> Wanted:
    """Er selbst oder, geht er, wer seine Rolle hat."""
    if actor.role:
        return Wanted(Meant(actor.role), (actor,))
    return Wanted(Meant(actor.name, actor.id), (actor,))


def _for_role(meant: Meant, *known: Actor) -> Wanted:
    return Wanted(meant, tuple(each for each in known if meant.means(each)))
