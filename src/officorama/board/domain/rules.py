"""Wer an einer Karte was darf. Jede Regel ist eine Funktion ohne Uhr und Datenbank: Sie liefert die
neue Karte oder wirft `RefusedError` (docs/adr/0026-board.md)."""

from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

from officorama.board.domain.actors import Actor, Meant
from officorama.board.domain.card import (
    Card,
    Column,
    Contents,
    Effort,
    OnlyIf,
    Priority,
    Question,
    Texts,
    Verdict,
)
from officorama.board.domain.delivery import Delivery
from officorama.board.domain.evidence import Evidence
from officorama.board.domain.gates import (
    Gate,
    check_conditions,
    condition_at,
    gate_need,
    gate_of,
    loosens,
    refused_at,
    settled,
)
from officorama.board.domain.handing_in import HandedIn, named_files
from officorama.board.domain.history import What
from officorama.board.domain.ideas import refuse_twin
from officorama.board.domain.refusals import Reason, RefusedError, StaleError
from officorama.board.domain.wording import (
    LONGEST_ANSWER,
    LONGEST_NAME,
    LONGEST_TITLE,
    block,
    line,
    note,
    tidy,
    tidy_meant,
)
from officorama.git.domain.reach import Reach
from officorama.shared.language import Sentence, sentence, together
from officorama.shared.roles import is_examiner

TITLES = {
    Column.IDEAS: sentence("cards.column_ideas"),
    Column.NEXT: sentence("cards.column_next"),
    Column.RUNNING: sentence("cards.column_running"),
    Column.CHECKING: sentence("cards.column_checking"),
    Column.DONE: sentence("cards.column_done"),
}
EFFORTS = {
    Effort.SMALL: sentence("cards.effort_small"),
    Effort.MEDIUM: sentence("cards.effort_medium"),
    Effort.LARGE: sentence("cards.effort_large"),
}


@dataclass(frozen=True, slots=True)
class Draft:
    texts: Texts
    column: Column = Column.IDEAS
    priority: Priority = Priority.NORMAL
    meant_for: Meant | None = None
    commission: int | None = None
    """Der Auftrag des Nutzers, aus dem sie entsteht. Ob es ihn gibt, prüft `Board`."""


@dataclass(frozen=True, slots=True)
class QuestionDraft:
    text: str
    answers: tuple[str, ...]
    recommendation: str
    background: str = ""
    card: int | None = None
    files: tuple[str, ...] = ()
    """Schon geprüft, siehe `ports/media.py`."""
    meant_for: str = ""
    """Welche Rolle die Antwort braucht, wenn es nicht die der Karte ist."""


class Decision(StrEnum):
    """Was der Nutzer über eine Idee sagt. Die Werte stehen in der Schnittstelle."""

    DO = "machen"
    LATER = "spaeter"
    NO = "nein"
    OPEN = "offen"
    """Er nimmt zurück, was er sagte."""
    SHELVED = "zurueckgestellt"
    """Er nimmt es zurück, und davor hatte die Leitung sie zurückgestellt."""


_VERDICTS = {
    Decision.LATER: Verdict.LATER,
    Decision.NO: Verdict.NO,
    Decision.SHELVED: Verdict.SHELVED,
}


def card_of(contents: Contents, number: int, *, hidden: bool = False) -> Card:
    """`hidden`: Auch eine ausgeblendete ist recht."""
    if number in contents.questions or number in contents.insights:
        raise RefusedError(Reason.NO_CARD, number=number)
    return _there(contents.cards, number, hidden)


def question_of(contents: Contents, number: int, *, hidden: bool = False) -> Question:
    if number in contents.cards or number in contents.insights:
        raise RefusedError(Reason.NO_QUESTION, number=number)
    return _there(contents.questions, number, hidden)


def _there[T: Card | Question](found: Mapping[int, T], number: int, hidden: bool) -> T:
    if number not in found:
        raise RefusedError(Reason.UNKNOWN, number=number)
    if found[number].hidden and not hidden:
        raise RefusedError(Reason.HIDDEN, number=number)
    return found[number]


def waits_for(card: Card, contents: Contents) -> tuple[int, ...]:
    """Was davon noch offen ist. Auf Ausgeblendetes wartet niemand, das wird nie mehr fertig.

    Eine Karte ist erst dann nicht mehr offen, wenn ihr abgegebener Stand im Hauptbranch ist
    (docs/adr/0075-abgegebener-stand.md). Sagt Git gerade nichts dazu, genügt „Fertig“.

    Nach einem Verlust kann eine Nummer aus der Sicherung inzwischen ein Eintrag im Wissen sein
    (`Return.left_out`). Auch auf den wartet niemand.

    Gibt nur eine bestimmte Antwort frei, gilt keine dieser Ausnahmen (`gates.py`).
    """
    return _open_for(card, contents, lambda handed: handed.holds_up)


def _open_for(
    card: Card, contents: Contents, holds_up: Callable[[HandedIn], bool]
) -> tuple[int, ...]:
    def is_open(number: int) -> bool:
        if only := condition_at(card, number):
            return gate_of(only, contents) is not Gate.GRANTED
        if number in contents.insights:
            return False
        if number in contents.questions:
            question = contents.questions[number]
            return question.answer is None and not question.hidden
        other = contents.cards[number]
        if other.hidden:
            return False
        if other.column is not Column.DONE:
            return True
        return other.handed_in is not None and holds_up(other.handed_in)

    return tuple(number for number in card.texts.needs if is_open(number))


def holds_back(card: Card, contents: Contents) -> tuple[int, ...]:
    """Was jemand über sie wissen muss, bevor er anfängt, und bei einer Karte in Arbeit nur, dass
    der Nutzer anders geantwortet hat, als sie es braucht."""
    if card.column in (Column.IDEAS, Column.NEXT):
        return waits_for(card, contents)
    return refused_at(card, contents) if card.column is Column.RUNNING else ()


def named_needs(waiting: Card, numbers: Iterable[int], contents: Contents) -> str | Sentence:
    """Worauf `waiting` wartet, und wo es nicht einfach noch offen ist, warum."""
    named = (named_need(waiting, each, contents) for each in numbers)
    return together(named, "cards.need_and") or ""


def named_need(waiting: Card, number: int, contents: Contents) -> str | Sentence:
    """Eine offene, eine ausgeblendete und eine, die wirklich fertig ist, heißen nur nach ihrer
    Nummer."""
    if only := condition_at(waiting, number):
        return gate_need(only, contents)
    card = contents.cards.get(number)
    if card is None or card.hidden or card.column is not Column.DONE or card.handed_in is None:
        return str(number)
    match card.handed_in.reached.reach:
        case Reach.WAITING:
            return sentence("cards.need_unmerged", number=str(number))
        case Reach.CLASHING:
            files = named_files(card.handed_in)
            return sentence("cards.need_clashing", number=str(number), files=files)
        case Reach.UNKNOWN:
            return sentence("cards.need_unknown", number=str(number))
        case _:  # Es ist dort, oder niemand führt es mehr zusammen.
            return str(number)


def shown_stand(card: Card) -> HandedIn | None:
    """Was abgegeben ist, solange es jemand wissen muss: wer prüft, und danach, wer nachsieht, warum
    andere noch warten."""
    if card.handed_in is None or card.column not in (Column.CHECKING, Column.DONE):
        return None
    settled = card.column is Column.DONE and card.handed_in.reached.is_final
    return None if settled else card.handed_in


def shown_evidence(card: Card) -> Evidence | None:
    """Der Nachweis, solange jemand danach urteilt oder noch nachsieht."""
    return card.evidence if card.column in (Column.CHECKING, Column.DONE) else None


def freed_by(number: int, before: Contents, after: Contents) -> tuple[Card, ...]:
    """Welche Karten auf `number` warteten und jetzt auf nichts mehr. Sagt Git gerade nichts, steht
    das noch nicht fest: Sonst würde dieselbe Karte zweimal frei."""

    def waits(card: Card, contents: Contents) -> bool:
        return bool(_open_for(card, contents, lambda handed: handed.is_open))

    return tuple(
        card
        for card in after.cards.values()
        if number in card.texts.needs
        and card.column in (Column.IDEAS, Column.NEXT)
        and not card.hidden
        and waits(card, before)
        and not waits(card, after)
    )


def created(draft: Draft, actor: Actor, contents: Contents, outdated: Collection[int] = ()) -> Card:
    """Sitzungen schlagen vor. Anlegen, ordnen und verteilen können die Leitung und der Nutzer.
    `outdated`: abgelehnt, bevor der Nutzer diesen Auftrag schrieb."""
    if draft.column not in (Column.IDEAS, Column.NEXT):
        raise RefusedError(Reason.START)
    usual = Column.IDEAS, Priority.NORMAL, None, None
    if (draft.column, draft.priority, draft.meant_for, draft.commission) != usual:
        _only_lead(actor)
    meant_for = receiver(draft.meant_for)
    number, texts = contents.next_number, _tidy(draft.texts, contents)
    if not actor.is_user:
        refuse_twin(texts.title, draft.column, contents, outdated)
    _check_needs(number, texts.needs, texts.needs, contents)
    check_conditions(None, texts, contents)
    return Card(
        number,
        texts,
        column=draft.column,
        priority=draft.priority,
        meant_for=meant_for,
        # Was er selbst aufschreibt, muss ihm niemand als neu zeigen.
        verdict=Verdict.LATER if draft.column is Column.IDEAS and actor.is_user else None,
        commission=draft.commission,
    )


def edited(card: Card, texts: Texts, version: int, actor: Actor, contents: Contents) -> Card:
    """`version` ist die Fassung, auf der `texts` beruht. Steht schon alles so da, ist es gut, auch
    auf einer alten: Dann kam nur die Antwort auf denselben Schritt nicht an."""
    texts = _tidy(texts, contents)
    if texts == card.texts:
        return card
    if version != card.version:
        raise StaleError(card)
    known = set(card.texts.needs)
    if known - set(texts.needs) or loosens(card.texts, texts):
        _only_lead(actor)  # Sonst käme man so an einer Karte vorbei, die noch wartet.
    _check_needs(card.number, texts.needs, set(texts.needs) - known, contents)
    check_conditions(card.texts, texts, contents)
    return replace(card, texts=texts, version=card.version + 1)


def _tidy(texts: Texts, contents: Contents) -> Texts:
    texts = tidy(texts)
    return replace(texts, only_if=settled(texts, contents))


def needing(
    card: Card,
    needs: tuple[int, ...],
    only_if: tuple[OnlyIf, ...],
    actor: Actor,
    contents: Contents,
) -> Card:
    """Worauf sie wartet, trägt an fremden Karten nur die Leitung ein. Nennt sie eine Frage ohne
    Antwort, bleibt deren Bedingung: Aus Versehen soll keine wegfallen."""
    _only_lead(actor)
    named = {each.number for each in only_if}
    kept = tuple(each for each in card.texts.only_if if each.number not in named)
    texts = replace(card.texts, needs=needs, only_if=(*kept, *only_if))
    return edited(card, texts, card.version, actor, contents)


def planned(card: Card, actor: Actor, _contents: Contents) -> Card:
    """Aus einer Idee macht nur der Nutzer eine Aufgabe (ADR 0051). Was die Leitung selbst
    zurückgestellt hat, war schon eine: Das holt sie auch selbst zurück (ADR 0064)."""
    if not (actor.leads and card.verdict is Verdict.SHELVED):
        _user_decides(actor)
    return replace(_from(card, Column.IDEAS), column=Column.NEXT, verdict=None)


def shelved(card: Card, actor: Actor, _contents: Contents) -> Card:
    """Wer sie zurückstellt, bestimmt, wer sie wieder einplanen darf."""
    _only_lead(actor)
    verdict = Verdict.LATER if actor.is_user else Verdict.SHELVED
    return replace(_from(card, Column.NEXT), column=Column.IDEAS, verdict=verdict)


def decided(card: Card, decision: Decision, actor: Actor) -> Card:
    """Auch eine Karte, die schon unter „Als Nächstes“ liegt: So nimmt er „Machen“ zurück, solange
    niemand daran arbeitet."""
    _user_decides(actor)
    _from(card, Column.IDEAS, Column.NEXT)
    if decision is Decision.DO:
        return replace(card, column=Column.NEXT, verdict=None, hidden=False)
    verdict = _VERDICTS.get(decision)
    return replace(card, column=Column.IDEAS, verdict=verdict, hidden=verdict is Verdict.NO)


def taken(card: Card, actor: Actor, contents: Contents) -> Card:
    """Wer sie schon hat, nimmt sie ohne Folgen noch einmal. Der Prüfer darf auch eine nehmen, die
    noch niemand verteilt hat: Für ihn selbst ist nie eine (ADR 0064)."""
    if card.holder:
        if card.holder.id == actor.id:
            return card
        raise RefusedError(Reason.TAKEN, number=card.number, who=_called(card.holder))
    _from(card, Column.NEXT)
    if not actor.leads:
        if card.meant_for is None and not is_examiner(actor.role):
            raise RefusedError(Reason.UNASSIGNED, number=card.number)
        if card.meant_for and not card.meant_for.means(actor):
            raise RefusedError(Reason.FOR_OTHERS, number=card.number, who=card.meant_for.name)
    if waiting := waits_for(card, contents):
        raise RefusedError(
            Reason.WAITS, number=card.number, needs=named_needs(card, waiting, contents)
        )
    others = tuple(each for each in card.builders if each.id != actor.id)
    return replace(card, column=Column.RUNNING, holder=actor, builders=(*others, actor))


def given_back(card: Card, actor: Actor, _contents: Contents) -> Card:
    """Auch Leitung und Nutzer können sie zurückholen, etwa wenn die Sitzung nicht mehr da ist."""
    holder = _holder(card)
    if holder.id != actor.id and not actor.leads:
        raise RefusedError(Reason.NOT_YOURS, number=card.number, who=_called(holder))
    return replace(card, column=Column.NEXT, holder=None)


def submitted(card: Card, actor: Actor, _contents: Contents) -> Card:
    """Von Hand verschoben sieht niemand nach: Der Nachweis vom letzten Mal gilt dann nicht mehr."""
    holder_only(card, actor)
    return replace(card, column=Column.CHECKING, holder=None, evidence=None)


def holder_only(card: Card, actor: Actor) -> None:
    """Oder der Nutzer."""
    holder = _holder(card)
    if holder.id != actor.id and not actor.is_user:
        raise RefusedError(Reason.NOT_YOURS, number=card.number, who=_called(holder))


def last_builder_only(card: Card, actor: Actor) -> None:
    """Wer sie hat, und solange sie zum Prüfen liegt, wer sie zuletzt hatte: So berichtigt er seine
    Übergabe, auch wenn er die Karte schon abgegeben hat."""
    if card.column is not Column.CHECKING or not card.builders:
        holder_only(card, actor)
    elif (last := card.builders[-1]).id != actor.id:
        raise RefusedError(Reason.NOT_LAST_BUILDER, number=card.number, who=_called(last))


def held_by(contents: Contents, person: str) -> tuple[Card, ...]:
    """In der Reihenfolge der Spalte. Eine ausgeblendete zählt nicht."""
    mine = [
        card
        for card in contents.cards.values()
        if card.holder and card.holder.id == person and not card.hidden
    ]
    return tuple(sorted(mine, key=lambda card: card.place))


def passed_on(card: Card, person: str, to: Actor) -> Card:
    """`to` macht weiter, wo `person` aufhört: Er hat ihre Karten und bekommt, was für sie bestimmt
    war. Gebaut haben an der Karte dann beide."""
    if card.holder and card.holder.id == person:
        others = tuple(each for each in card.builders if each.id != to.id)
        card = replace(card, holder=to, builders=(*others, to))
    if card.meant_for and card.meant_for.person == person:
        card = replace(card, meant_for=None if is_examiner(to.role) else Meant(to.name, to.id))
    return card


def approved(card: Card, actor: Actor, _contents: Contents) -> Card:
    _from(card, Column.CHECKING)
    _not_the_builder(card, actor)
    return replace(card, column=Column.DONE)


def reopened(card: Card, actor: Actor, _contents: Contents) -> Card:
    """Auch Fertiges: Ein Fehler fällt oft erst später auf."""
    _from(card, Column.CHECKING, Column.DONE)
    _not_the_builder(card, actor)
    return replace(card, column=Column.NEXT, reopened=card.reopened + 1)


type Step = Callable[[Card, Actor, Contents], Card]

STEPS: Mapping[tuple[Column, Column], tuple[Step, What]] = {
    (Column.IDEAS, Column.NEXT): (planned, What.PLANNED),
    (Column.NEXT, Column.IDEAS): (shelved, What.SHELVED),
    (Column.NEXT, Column.RUNNING): (taken, What.TAKEN),
    (Column.RUNNING, Column.NEXT): (given_back, What.GIVEN_BACK),
    (Column.RUNNING, Column.CHECKING): (submitted, What.SUBMITTED),
    (Column.CHECKING, Column.DONE): (approved, What.APPROVED),
    (Column.CHECKING, Column.NEXT): (reopened, What.REOPENED),
    (Column.DONE, Column.NEXT): (reopened, What.REOPENED),
}
"""Was es heißt, eine Karte von einer Spalte in eine andere zu ziehen."""


def step_to(card: Card, column: Column) -> tuple[Step, What]:
    if (card.column, column) not in STEPS:
        raise _wrong_column(card)
    return STEPS[card.column, column]


def ordered(card: Card, actor: Actor) -> Card:
    _only_lead(actor)
    return card


def prioritised(card: Card, priority: Priority, actor: Actor) -> Card:
    _only_lead(actor)
    return replace(card, priority=priority)


def assigned(card: Card, meant_for: Meant | None, actor: Actor) -> Card:
    _only_lead(actor)
    if card.holder:
        raise RefusedError(Reason.HELD, number=card.number, who=_called(card.holder))
    return replace(card, meant_for=receiver(meant_for))


def belonging(card: Card, commission: int, actor: Actor) -> Card:
    """Ein Wunsch aus einem Auftrag, den es schon als Karte gab."""
    _only_lead(actor)
    return replace(card, commission=commission)


def card_hidden(card: Card, hidden: bool, actor: Actor) -> Card:
    """Eine abgelehnte Idee ist danach wieder offen."""
    _only_lead(actor)
    back = card.verdict is Verdict.NO and not hidden
    return replace(card, hidden=hidden, verdict=None if back else card.verdict)


def asked(draft: QuestionDraft, actor: Actor, at: datetime, contents: Contents) -> Question:
    answers = tuple(
        line(answer, sentence("cards.field_answer"), LONGEST_ANSWER) for answer in draft.answers
    )
    if not 2 <= len(answers) <= 4 or len(set(answers)) < len(answers):
        raise RefusedError(Reason.ANSWERS)
    recommendation = line(
        draft.recommendation, sentence("cards.field_recommendation"), LONGEST_ANSWER
    )
    if recommendation not in answers:
        raise RefusedError(Reason.RECOMMENDATION)
    if draft.card is not None:
        card_of(contents, draft.card)
    return Question(
        number=contents.next_number,
        text=line(draft.text, sentence("cards.field_question"), 2 * LONGEST_TITLE),
        background=block(draft.background, sentence("cards.field_background")),
        answers=answers,
        recommendation=recommendation,
        asked_by=actor,
        asked_at=at,
        card=draft.card,
        files=draft.files,
        meant_for=line(draft.meant_for, sentence("cards.field_role"), LONGEST_NAME)
        if draft.meant_for.strip()
        else "",
    )


def answered(question: Question, answer: str, version: int, actor: Actor, at: datetime) -> Question:
    """Der Nutzer darf es sich anders überlegen, solange er die letzte Antwort kennt."""
    if not actor.is_user:
        raise RefusedError(Reason.ONLY_USER)
    answer = note(answer, sentence("cards.field_answer"))
    if answer == question.answer:
        return question
    if version != question.version:
        raise StaleError(question)
    version = question.version + 1
    # Auch eine geänderte geht noch einmal hinaus.
    return replace(question, answer=answer, answered_at=at, version=version, delivery=Delivery())


def question_hidden(question: Question, hidden: bool, actor: Actor) -> Question:
    """Wer gefragt hat, kann seine Frage auch zurückziehen, aber nicht wieder einblenden."""
    if not hidden or actor.id != question.asked_by.id:
        _only_lead(actor)
    return replace(question, hidden=hidden)


def _called(actor: Actor) -> str | Sentence:
    """Wie er in einem Satz heißt, den eine Sitzung liest."""
    return sentence("cards.the_user") if actor.is_user else actor.name


def receiver(meant_for: Meant | None) -> Meant | None:
    """Für wen sie sein soll. Nie für den Prüfer: Sie bliebe für immer liegen."""
    meant_for = tidy_meant(meant_for)
    if meant_for and meant_for.examines:
        raise RefusedError(Reason.EXAMINER)
    return meant_for


def _only_lead(actor: Actor) -> None:
    if not actor.leads:
        raise RefusedError(Reason.ONLY_LEAD)


def _user_decides(actor: Actor) -> None:
    if not actor.is_user:
        raise RefusedError(Reason.USER_DECIDES)


def _not_the_builder(card: Card, actor: Actor) -> None:
    """Der Nutzer darf immer: Er hat das letzte Wort."""
    if not actor.is_user and any(each.id == actor.id for each in card.builders):
        raise RefusedError(Reason.BUILT_IT, number=card.number)


def _from(card: Card, *columns: Column) -> Card:
    if card.column not in columns:
        raise _wrong_column(card)
    return card


def _holder(card: Card) -> Actor:
    if card.holder is None:
        raise _wrong_column(card)
    return card.holder


def _wrong_column(card: Card) -> RefusedError:
    column = TITLES[card.column]
    return RefusedError(Reason.WRONG_COLUMN, number=card.number, column=column)


def _check_needs(
    number: int, needs: Iterable[int], added: Iterable[int], contents: Contents
) -> None:
    for each in added:
        if each == number:
            raise RefusedError(Reason.CIRCLE, number=number, path=f"{number} → {number}")
        if each in contents.insights:
            raise RefusedError(Reason.NOTHING_TO_WAIT_FOR, number=each)
        _there({**contents.cards, **contents.questions}, each, hidden=False)
    if path := circle(number, needs, contents.cards):
        shown = " → ".join(map(str, path))
        raise RefusedError(Reason.CIRCLE, number=number, path=shown)


def circle(number: int, needs: Iterable[int], cards: Mapping[int, Card]) -> tuple[int, ...]:
    """Der Weg, auf dem die Karte auf sich selbst wartet; leer, wenn es keinen gibt.

    Ausgeblendete zählen mit: Wieder eingeblendet wäre der Kreis sonst da.
    """
    seen: set[int] = set()
    paths = [(number, need) for need in needs]
    while paths:
        path = paths.pop()
        last = path[-1]
        if last == number:
            return path
        if last in cards and last not in seen:
            seen.add(last)
            paths += [(*path, need) for need in cards[last].texts.needs]
    return ()
