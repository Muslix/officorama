"""Die Arbeitsregeln eines Büros: wie das Team arbeitet, vom Nutzer
(docs/adr/0078-arbeitsregeln-am-board.md).

Eine Regel aus einem Meeting bleibt eine Änderung mit Messung und Urteil (`rule.py`). Gelesen und
geordnet werden beide als eine Liste.
"""

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum

from officorama.board.domain.actors import Actor, Meant
from officorama.board.domain.meetings import tidy_roles
from officorama.board.domain.reforms import Reform
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.board.domain.rule import Decided, Decision, Standing
from officorama.board.domain.wording import block, note, text_length
from officorama.shared.language import sentence

LONGEST = 1_000
"""Zeichen. Ein Absatz, kein Aufsatz: Sie bleibt im Kontext jeder Sitzung, für die sie gilt."""
MOST = 60
"""So viele eigene gelten oder warten höchstens zugleich."""
ALL_TOGETHER = 30_000
"""So viele Zeichen haben alle zusammen höchstens. Dann passen sie noch in eine Antwort von
`regeln`."""
LONGEST_REASON = 600
LETTER = 6_000
"""So viele Zeichen Regeln trägt ein Hinweis, so wie Claude Code zählt. Ab 10.000
reicht es nur den Anfang weiter."""


class Step(StrEnum):
    """Was mit einer Regel geschah. So steht es im Verlauf und in der Schnittstelle."""

    CREATED = "angelegt"
    PROPOSED = "vorgeschlagen"
    CHANGED = "geaendert"
    RENAMED = "rolle_umbenannt"
    ORDERED = "geordnet"
    CONFIRMED = "bestaetigt"
    DECLINED = "abgelehnt"
    DROPPED = "abgeschafft"
    RETURNED = "zurueckgeholt"


@dataclass(frozen=True, slots=True)
class Guideline:
    number: int
    """Eigene Zählung: Regel 3 ist nicht Karte 3."""
    key: str
    """Bleibt gleich, auch wenn sie nach einem Verlust eine andere Nummer bekommt."""
    text: str
    by: Actor
    since: datetime
    """Seit wann sie gilt, bei einem Vorschlag, seit wann er wartet."""
    roles: tuple[str, ...] = ()
    """Für wen sie ist. Leer: für alle."""
    place: int = 0
    standing: Standing = Standing.VALID
    version: int = 1
    """Steigt mit jeder Änderung: Wer auf einer alten schreibt, erfährt es."""
    edition: int = 1
    """Steigt nur mit dem Text. Wer diese Ausgabe kennt, muss nichts mehr hören."""
    decided: Decided | None = None

    def is_for(self, actor: Actor) -> bool:
        return self.standing is Standing.VALID and _meant(self.roles, actor)

    @property
    def is_open(self) -> bool:
        return self.standing is Standing.PROPOSED


@dataclass(frozen=True, slots=True)
class Pace:
    """„Nächste Aufgabe von selbst“, wie der Nutzer es einstellte. Eine Regel ist das nicht."""

    on: bool
    at_once: int


@dataclass(frozen=True, slots=True)
class Heard:
    """Was eine Sitzung schon weiß."""

    known: Mapping[int, int] = field(default_factory=dict[int, int])
    """Je Regel die Ausgabe, die sie zuletzt las."""
    spared: Mapping[int, int] = field(default_factory=dict[int, int])
    """Je Regel die Ausgabe, deren Hinweis der Nutzer zurückzog."""
    pace: Pace | None = None


NOTHING_HEARD = Heard()


@dataclass(frozen=True, slots=True)
class News:
    """Was eine Sitzung noch hören muss."""

    over: tuple[Guideline, ...] = ()
    """Galten für sie und tun es nicht mehr."""
    changed: tuple[Guideline, ...] = ()
    fresh: tuple[Guideline, ...] = ()
    pace: Pace | None = None
    later: int = 0
    """So viele passten nicht mehr hinein und kommen danach."""

    def __bool__(self) -> bool:
        return bool(self.over or self.changed or self.fresh or self.pace)


@dataclass(frozen=True, slots=True)
class Listed:
    """Eine Zeile der einen Liste: eine eigene Regel oder eine aus einem Meeting."""

    text: str
    roles: tuple[str, ...]
    source: Guideline | Reform

    @property
    def id(self) -> str:
        """Beide zählen für sich."""
        letter = "r" if isinstance(self.source, Guideline) else "m"
        return f"{letter}{self.source.number}"

    def is_for(self, actor: Actor) -> bool:
        return _meant(self.roles, actor)


def _meant(roles: Collection[str], actor: Actor) -> bool:
    return not roles or any(Meant(role).means(actor) for role in roles)


def in_force(guidelines: Iterable[Guideline], reforms: Iterable[Reform]) -> tuple[Listed, ...]:
    """Was gilt, in der Reihenfolge des Nutzers. Was er noch nicht einordnete, steht am Ende."""
    own = [
        ((0, each.place, each.number), Listed(each.text, each.roles, each))
        for each in guidelines
        if each.standing is Standing.VALID
    ]
    met = [
        (
            (0, rule.place, each.number) if rule.place is not None else (1, 0, each.number),
            Listed(each.change, rule.roles, each),
        )
        for each in reforms
        if (rule := each.rule) and rule.is_valid
    ]
    return tuple(listed for _, listed in sorted((*own, *met), key=lambda pair: pair[0]))


def added(
    text: str,
    roles: Iterable[str],
    known: Sequence[Guideline],
    reforms: Iterable[Reform],
    actor: Actor,
    now: datetime,
) -> Guideline:
    """Vom Nutzer gilt sie sofort, von der Leitung wartet sie auf sein Ja."""
    if not actor.leads:
        raise RefusedError(Reason.ONLY_LEAD)
    standing = Standing.VALID if actor.is_user else Standing.PROPOSED
    if room_for(known) <= 0:
        raise RefusedError(Reason.TOO_MANY, field=sentence("guide.field_rules"), limit=MOST)
    text = _tidy(text)
    not_twice(text, known, reforms)
    _fits(text, known)
    number = next_number(known)
    return Guideline(
        number=number,
        key=f"{now.isoformat()}#{number}",
        text=text,
        by=actor,
        since=now,
        roles=tidy_roles(roles),
        place=_last_place(known, reforms) + 1,
        standing=standing,
    )


_ALIVE = (Standing.VALID, Standing.PROPOSED)


def room_for(known: Iterable[Guideline]) -> int:
    return MOST - sum(each.standing in _ALIVE for each in known)


def is_same(one: str, other: str) -> bool:
    return _folded(one) == _folded(other)


def next_number(known: Iterable[Guideline]) -> int:
    return max((each.number for each in known), default=0) + 1


def _last_place(known: Iterable[Guideline], reforms: Iterable[Reform]) -> int:
    met = (each.rule.place or 0 for each in reforms if each.rule)
    return max((*(each.place for each in known), *met), default=0)


def _tidy(text: str) -> str:
    return note(text, sentence("guide.field_text"), LONGEST)


def not_twice(
    text: str, known: Iterable[Guideline], reforms: Iterable[Reform], but: int | None = None
) -> None:
    """Dieselbe Regel gilt nie doppelt, auch nicht einmal eigen und einmal aus einem Meeting."""
    same = _folded(text)
    for each in known:
        if each.number != but and each.standing in _ALIVE and _folded(each.text) == same:
            raise RefusedError(Reason.GUIDELINE_KNOWN)
    if any(each.rule and each.rule.is_valid and _folded(each.change) == same for each in reforms):
        raise RefusedError(Reason.GUIDELINE_KNOWN)


def same_as(
    text: str, known: Iterable[Guideline], reforms: Iterable[Reform]
) -> Guideline | Reform | None:
    """Welche eigene oder aus einem Meeting das schon sagt. Eine geltende geht vor."""
    known = tuple(known)
    valid = next((each for each in in_force(known, reforms) if is_same(each.text, text)), None)
    if valid:
        return valid.source
    return next((each for each in known if each.is_open and is_same(each.text, text)), None)


def _fits(text: str, known: Iterable[Guideline]) -> None:
    if len(text) + sum(len(e.text) for e in known if e.standing in _ALIVE) > ALL_TOGETHER:
        raise RefusedError(Reason.GUIDELINES_FULL, limit=ALL_TOGETHER)


def _folded(text: str) -> str:
    return " ".join(text.split()).casefold().rstrip(".")


def changed(
    guideline: Guideline,
    text: str,
    roles: Iterable[str],
    version: int,
    known: Sequence[Guideline],
    reforms: Iterable[Reform],
    actor: Actor,
) -> Guideline:
    """Unverändert kommt dieselbe zurück."""
    _only_user(actor)
    if guideline.standing is not Standing.VALID:
        raise RefusedError(Reason.GUIDELINE_DECIDED)
    if guideline.version != version:
        raise RefusedError(Reason.GUIDELINE_STALE)
    return _rewritten(guideline, text, roles, known, reforms)


def _rewritten(
    guideline: Guideline,
    text: str,
    roles: Iterable[str],
    known: Sequence[Guideline],
    reforms: Iterable[Reform],
) -> Guideline:
    text, whom = _tidy(text), tidy_roles(roles)
    if (text, whom) == (guideline.text, guideline.roles):
        return guideline
    if _folded(text) != _folded(guideline.text):
        not_twice(text, known, reforms, but=guideline.number)
    if len(text) > len(guideline.text):
        _fits(text, [each for each in known if each.number != guideline.number])
    return replace(
        guideline,
        text=text,
        roles=whom,
        version=guideline.version + 1,
        edition=guideline.edition + (text != guideline.text),
    )


def decided_on(
    guideline: Guideline,
    decision: Decision,
    known: Sequence[Guideline],
    reforms: Iterable[Reform],
    actor: Actor,
    now: datetime,
    *,
    text: str = "",
    roles: Sequence[str] | None = None,
    reason: str = "",
) -> Guideline:
    """`text` und `roles`: So will er sie haben. Leer bleibt sie, wie sie vorgeschlagen ist."""
    _only_user(actor)
    wanted = Standing.VALID if decision is Decision.DROP else Standing.PROPOSED
    if guideline.standing is not wanted:
        raise RefusedError(Reason.GUIDELINE_DECIDED)
    decided = Decided(actor, now, block(reason, sentence("cards.field_reason"), LONGEST_REASON))
    if decision is Decision.CONFIRM:
        text, whom = text.strip() or guideline.text, guideline.roles if roles is None else roles
        # Auch unverändert: Während sie wartete, kann dieselbe aus einer Sicherung gekommen sein.
        not_twice(text, known, reforms, but=guideline.number)
        guideline = _rewritten(guideline, text, whom, known, reforms)
        return replace(guideline, standing=Standing.VALID, since=now, decided=decided)
    standing = Standing.DROPPED if decision is Decision.DROP else Standing.DECLINED
    version = guideline.version + 1
    return replace(guideline, standing=standing, version=version, decided=decided)


def _only_user(actor: Actor) -> None:
    if not actor.is_user:
        raise RefusedError(Reason.ONLY_USER)


def ordered(listed: Sequence[Listed], ids: Sequence[str]) -> Mapping[str, int]:
    """Je Zeile ihr neuer Platz. Was der Nutzer noch nicht sah, bleibt dahinter in seiner Folge;
    was inzwischen nicht mehr gilt, zählt nicht."""
    there = [each.id for each in listed]
    first = [each for each in dict.fromkeys(ids) if each in there]
    return {each: at for at, each in enumerate((*first, *(e for e in there if e not in first)), 1)}


def renamed_guideline(guideline: Guideline, names: Mapping[str, str]) -> Guideline:
    """Heißt eine Rolle jetzt anders, gilt die Regel für sie weiter, und niemand muss es hören."""
    folded = {old.casefold(): name for old, name in names.items()}
    roles = tuple(dict.fromkeys(folded.get(each.casefold(), each) for each in guideline.roles))
    if roles == guideline.roles:
        return guideline
    return replace(guideline, roles=roles, version=guideline.version + 1)


def news_for(
    actor: Actor, known: Iterable[Guideline], heard: Heard, pace: Pace | None = None
) -> News:
    """Was er noch nicht weiß, höchstens so viel, wie in einen Hinweis passt."""
    over, fresh, other = list[Guideline](), list[Guideline](), list[Guideline]()
    for each in sorted(known, key=lambda one: (one.place, one.number)):
        read = heard.known.get(each.number)
        if not each.is_for(actor):
            if read is not None:
                over.append(each)
        elif each.edition not in (read, heard.spared.get(each.number)):
            (fresh if read is None else other).append(each)
    room, later = LETTER, 0
    taken: tuple[list[Guideline], ...] = ([], [], [])
    for kept, wanted in zip(taken, (over, other, fresh), strict=True):
        for each in wanted:
            room -= text_length(each.text)
            # Danach kommt nichts mehr hinein, auch nichts Kurzes: Die Reihenfolge ist seine.
            if room < 0:
                later += 1
            else:
                kept.append(each)
    told = pace if actor.leads and pace != heard.pace else None
    return News(tuple(taken[0]), tuple(taken[1]), tuple(taken[2]), told, later)


def after_hearing(heard: Heard, news: News) -> Heard:
    gone = {each.number for each in news.over}
    read = {each.number: each.edition for each in (*news.changed, *news.fresh)}
    known = {at: edition for at, edition in heard.known.items() if at not in gone}
    return replace(heard, known=known | read, pace=news.pace or heard.pace)


def after_sparing(heard: Heard, news: News) -> Heard:
    """Der Nutzer zog den Hinweis zurück. Im Einstieg liest er die Regeln trotzdem."""
    spared = {each.number: each.edition for each in (*news.changed, *news.fresh)}
    done = after_hearing(heard, News(over=news.over, pace=news.pace))
    return replace(done, spared={**done.spared, **spared})


def after_reading(
    heard: Heard,
    read: Iterable[Guideline],
    known: Iterable[Guideline],
    actor: Actor,
    *,
    afresh: bool,
) -> Heard:
    """Was in seinem Einstieg stand. Mit `afresh` ist sein Kontext leer, und er kennt nur das."""
    now = {each.number: each.edition for each in read}
    valid = {each.number for each in known if each.is_for(actor)}
    before = {} if afresh else {at: one for at, one in heard.known.items() if at in valid}
    return replace(heard, known=before | now)


def returning_from_meetings(
    back: Iterable[Reform], listed: Iterable[Listed], decided: Decided
) -> tuple[Reform, ...]:
    """Was aus Meetings zurückkommt. Gilt derselbe Text heute schon (`listed`), ist die von damals
    beendet: Ihre Messung bleibt, aber doppelt gilt nichts. `owed` bleibt leer, denn niemand soll
    hören, sie gelte nicht mehr."""
    texts = {_folded(each.text) for each in listed}
    return tuple(
        replace(each, rule=replace(rule, standing=Standing.DROPPED, decided=decided))
        if (rule := each.rule) and rule.is_valid and _folded(each.change) in texts
        else each
        for each in back
    )


def returning(
    saved: Iterable[Guideline], now: Sequence[Guideline], reforms: Iterable[Reform]
) -> Mapping[int, Guideline]:
    """Je Nummer in der Sicherung, was davon am Board fehlt, wie es dort stehen wird. Was es heute
    gibt, bleibt, wie es ist, auch wenn es seither geändert oder abgeschafft wurde: Regeln ändert
    nur der Nutzer. Gilt derselbe Text schon, kommt er nicht noch einmal dazu. Ein Vorschlag von
    heute hält dagegen keine Regel auf, die der Nutzer schon wollte: Der lässt sich dann nur noch
    ablehnen (`decided_on`)."""
    waiting = {each.key for each in now if each.is_open}
    settled = {each.key for each in now if not each.is_open}
    taken = {each.number for each in now}
    suggested = {_folded(each.text) for each in now if each.is_open}
    met = [each for each in reforms if each.rule]
    valid = {_folded(each.text) for each in in_force(now, met)}
    missing = [
        each
        for each in saved
        if each.key not in settled and (each.standing is Standing.VALID or each.key not in waiting)
    ]
    free = max(taken | {each.number for each in missing}, default=0)
    last = _last_place(now, met)
    found = dict[int, Guideline]()
    for each in sorted(missing, key=lambda one: (one.place, one.number)):
        text = _folded(each.text)
        if each.standing in _ALIVE:
            if text in valid or (each.is_open and text in suggested):
                continue
            (suggested if each.is_open else valid).add(text)
        number = each.number
        if number in taken:
            free += 1
            number = free
        last += 1
        found[each.number] = replace(each, number=number, place=last)
    return found
