"""Wer am Wissen was darf und wie man es findet. Alles ohne Uhr und Datenbank, wie `rules.py`
(docs/adr/0052-wissen.md)."""

import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from officorama.board.domain.actors import USER, Actor, same_role
from officorama.board.domain.card import Contents, Question
from officorama.board.domain.insight import Insight, Kind
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.board.domain.wording import (
    LONGEST_NAME,
    LONGEST_TITLE,
    block,
    cut,
    few,
    line,
)
from officorama.shared.language import sentence

LONGEST_TEXT = 600
LONGEST_REASON = 300
LONGEST_PROOF = 300
MOST_ROLES = 10

_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue"})  # kein Text: Buchstaben.
_WORD = re.compile(r"[^\W_]+")
_EVERYONE = {"alle", "all", "everyone"}
_READ_AGAIN = timedelta(days=1)


@dataclass(frozen=True, slots=True)
class InsightDraft:
    kind: Kind
    title: str
    text: str = ""
    proof: str = ""
    roles: tuple[str, ...] = ()
    replaces: int | None = None
    proposed: bool = False


@dataclass(frozen=True, slots=True)
class Found:
    """Ein Eintrag aus einer Datei des Projekts."""

    draft: InsightDraft
    by: Actor
    at: datetime
    origin: str


def insight_of(contents: Contents, number: int, *, hidden: bool = False) -> Insight:
    """`hidden`: Auch ein ausgeblendeter ist recht."""
    if number not in contents.insights:
        there = number in contents.items
        raise RefusedError(Reason.NO_INSIGHT if there else Reason.UNKNOWN, number=number)
    if contents.insights[number].hidden and not hidden:
        raise RefusedError(Reason.HIDDEN, number=number)
    return contents.insights[number]


def noted(
    draft: InsightDraft, actor: Actor, at: datetime, contents: Contents
) -> tuple[Insight, ...]:
    """Der neue Eintrag, und wenn er einen ersetzt, danach dieser."""
    if draft.kind is Kind.DECISION and not actor.is_user:
        raise RefusedError(Reason.USER_DECIDED)
    names = (line(role, sentence("cards.field_role"), LONGEST_NAME) for role in draft.roles if role)
    roles = few(names, sentence("cards.field_roles"), MOST_ROLES)
    new = Insight(
        number=contents.next_number,
        kind=draft.kind,
        title=line(draft.title, sentence("cards.field_title"), LONGEST_TITLE),
        text=block(draft.text, sentence("cards.field_text"), LONGEST_TEXT),
        by=actor,
        at=at,
        read=at,
        proof=block(draft.proof, sentence("cards.field_proof"), LONGEST_PROOF),
        roles=() if is_everyone(roles) else roles,
        proposed=draft.proposed,
    )
    if draft.replaces is None:
        return (new,)
    return new, replaced(insight_of(contents, draft.replaces), new.number, actor)


def from_file(found: Found, contents: Contents) -> Insight:
    """Was in der Datei stand, hat dort schon jemand geschrieben: Es gilt von ihm und von damals."""
    [new] = noted(found.draft, USER, found.at, contents)
    return replace(new, by=found.by, origin=found.origin)


def origins(contents: Contents) -> frozenset[str]:
    """Was schon aus den Dateien kam. Ausgeblendetes zählt nicht: Das ist es nur, wenn der Nutzer
    eine Sicherung zurückholte, und niemand sähe es je wieder."""
    known = contents.insights.values()
    return frozenset(each.origin for each in known if each.origin and not each.hidden)


def remembered(
    question: Question, reason: str | None, at: datetime, contents: Contents
) -> tuple[Insight, ...]:
    """Was von einer beantworteten Frage ins Wissen kommt. `reason` ist `None`, wenn der Nutzer das
    nicht will.

    Steht schon eine frühere Antwort dort, muss die neue sie auch ohne seinen Wunsch ersetzen: Sonst
    gälte beides."""
    known = next(
        (
            each
            for each in contents.insights.values()
            if each.question == question.number and each.is_valid
        ),
        None,
    )
    if reason is None and known is None:
        return ()
    why = block(reason or "", sentence("cards.field_reason"), LONGEST_REASON)
    text = cut(question.answer or "", LONGEST_TEXT - len(why))
    same = known and known.text == cut(question.answer or "", LONGEST_TEXT - len(known.reason))
    if known and same and why in ("", known.reason):
        return ()
    new = Insight(
        number=contents.next_number,
        kind=Kind.DECISION,
        title=cut(question.text, LONGEST_TITLE),
        text=text,
        by=USER,
        at=at,
        read=at,
        reason=why,
        question=question.number,
    )
    return (new, replaced(known, new.number, USER)) if known else (new,)


def replaced(insight: Insight, by: int, actor: Actor) -> Insight:
    _may_change(insight, actor)
    if insight.replaced_by is not None:
        raise _already(insight)
    return replace(insight, outdated=True, replaced_by=by)


def outdated(insight: Insight, actor: Actor) -> Insight:
    """Wer ihn schon für überholt hält, ändert damit nichts."""
    _may_change(insight, actor)
    return replace(insight, outdated=True)


def confirmed(insight: Insight, actor: Actor, at: datetime) -> Insight:
    """Er gilt noch oder wieder."""
    _may_change(insight, actor)
    if insight.replaced_by is not None:
        raise _already(insight)
    return replace(insight, outdated=False, proposed=False, read=at)


def read(insight: Insight, at: datetime) -> Insight:
    """Einmal am Tag genügt: Sonst schriebe jedes Lesen in die Datei."""
    return replace(insight, read=at) if at - insight.read >= _READ_AGAIN else insight


def search(insights: Iterable[Insight], words: str) -> list[Insight]:
    """Was gilt und jedes Wort enthält, auch mitten in einem anderen. Zuerst, wo alle im Titel
    stehen, dann das Neueste."""
    wanted = words_of(words)
    found = [
        (all(word in folded(each.title) for word in wanted), each.at, each.number, each)
        for each in insights
        if each.is_valid and all(word in _content(each) for word in wanted)
    ]
    return [each for *_, each in sorted(found, key=lambda row: row[:3], reverse=True)]


def fitting(
    insights: Iterable[Insight],
    actor: Actor,
    about: str,
    voices: Mapping[int, int] | None = None,
) -> list[Insight]:
    """Was dieser Rolle nützt. Zuerst, was am meisten mit `about` gemeinsam hat, dann was
    ausdrücklich für sie ist, dann was mehreren auffiel, dann das Neueste. `voices`: wie vielen es
    unabhängig vom Verfasser auch auffiel."""
    weight = voices or {}
    # Kurze Wörter wie „der“ und „von“ stehen überall.
    wanted = {word for word in words_of(about) if len(word) > 3}
    role = (actor.role or "").casefold()

    def rank(each: Insight) -> tuple[int, bool, int, datetime, int]:
        common = len(wanted & set(words_of(each.title)))
        return common, bool(each.roles), weight.get(each.number, 0), each.at, each.number

    mine = (
        each
        for each in insights
        if each.is_valid and (not each.roles or role in {name.casefold() for name in each.roles})
    )
    return sorted(mine, key=rank, reverse=True)


def together(roles: tuple[str, ...], more: Iterable[str]) -> tuple[str, ...]:
    """Für alle, für die eines von beiden ist. Leer heißt „für alle“ und gewinnt darum."""
    added = tuple(more)
    if not roles or not added:
        return ()
    known = {role.casefold() for role in roles}
    return (*roles, *(role for role in added if role.casefold() not in known))


def widened(insight: Insight, roles: Iterable[str]) -> Insight:
    """Wem dasselbe auffiel, der weiß auch, wer es noch braucht. Der Text bleibt, wie er ist, darum
    darf das jeder."""
    return replace(insight, roles=together(insight.roles, roles))


def is_everyone(roles: Iterable[str]) -> bool:
    return any(folded(role) in _EVERYONE for role in roles)


def folded(text: str) -> str:
    """Zum Suchen: „Türen“, „TÜREN“ und „tueren“ sind gleich, egal wie ein Programm das „ü“ baut."""
    return unicodedata.normalize("NFC", text).casefold().translate(_UMLAUTS)


def words_of(text: str) -> list[str]:
    return _WORD.findall(folded(text))


def _content(insight: Insight) -> str:
    texts = (insight.title, insight.text, insight.reason, insight.proof, *insight.roles)
    return folded("\n".join((str(insight.number), *texts)))


def _may_change(insight: Insight, actor: Actor) -> None:
    if actor.is_user:
        return
    if insight.kind is Kind.DECISION:
        raise RefusedError(Reason.USER_DECIDED)
    if not (actor.leads or insight.by.id == actor.id or same_role(insight.by, actor)):
        raise RefusedError(Reason.NOT_YOUR_INSIGHT, number=insight.number, who=insight.by.name)


def _already(insight: Insight) -> RefusedError:
    return RefusedError(Reason.REPLACED, number=insight.number, by=str(insight.replaced_by))
