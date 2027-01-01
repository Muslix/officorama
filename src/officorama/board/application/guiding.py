"""Die Arbeitsregeln eines Büros in seiner Datenbank: anlegen, ändern, ordnen, abschaffen und wer
sie schon kennt (docs/adr/0078-arbeitsregeln-am-board.md). Jeder Schritt gilt ganz oder gar nicht.
"""

import json
from collections.abc import Callable, Collection, Iterable, Sequence
from contextlib import suppress
from dataclasses import dataclass, replace
from datetime import datetime

from officorama.board.domain.actors import THE_OFFICE, USER, Actor
from officorama.board.domain.guidelines import (
    NOTHING_HEARD,
    Guideline,
    Heard,
    Listed,
    News,
    Pace,
    Step,
    added,
    after_hearing,
    after_reading,
    after_sparing,
    changed,
    decided_on,
    in_force,
    is_same,
    ordered,
    room_for,
    same_as,
)
from officorama.board.domain.history import DUE, OFFICE, READING, SEEN, Entry, What
from officorama.board.domain.reforms import Reform
from officorama.board.domain.refusals import BoardError, Reason, RefusedError
from officorama.board.domain.roster import all_called
from officorama.board.domain.rule import Decision
from officorama.board.ports.store import Sheet, Store

STEP, TEXT, ROLES, REASON = "schritt", "text", "rollen", "grund"
"""So heißt im Verlauf, was geschah und wie die Regel bis dahin war."""
_STEPS = {
    Decision.CONFIRM: Step.CONFIRMED,
    Decision.DECLINE: Step.DECLINED,
    Decision.DROP: Step.DROPPED,
}


@dataclass(frozen=True, slots=True)
class Rulebook:
    """Alles auf einen Blick, wie es zusammen dastand."""

    listed: tuple[Listed, ...] = ()
    """Was gilt, eigene und aus Meetings, in der Reihenfolge des Nutzers."""
    guidelines: tuple[Guideline, ...] = ()
    """Alle eigenen, auch vorgeschlagene, abgelehnte und abgeschaffte."""
    pace: Pace | None = None

    def for_(self, actor: Actor) -> tuple[Listed, ...]:
        return tuple(each for each in self.listed if each.is_for(actor))

    def whom(self, text: str) -> tuple[str, ...] | None:
        """Für wen genau das schon gilt; leer: für alle, `None`: Keine Regel sagt es."""
        found = [each.roles for each in self.listed if is_same(each.text, text)]
        if not all(found):
            return ()
        return tuple(dict.fromkeys(role for some in found for role in some)) if found else None

    @property
    def room(self) -> int:
        """So viele eigene passen noch dazu."""
        return room_for(self.guidelines)


@dataclass(frozen=True, slots=True)
class Taken:
    """Der Nutzer hat die Regeln aus den Dateien des Teams geholt. Seitdem zählt keine davon."""

    at: datetime
    """Zuletzt."""
    seen: frozenset[str]
    """Welche Absätze er dabei sah, auch die, die er nicht nahm."""
    due: int | None = None
    """Nach so vielen Aufgaben war dort ein Rückblick fällig. Wer heute übernimmt, hat das in den
    Einstellungen des Büros; hier steht es nur noch von früher."""
    reading: int = 1
    """Wie das Büro die Dateien damals zerlegte. Findet es heute mehr, sah er das noch nicht."""


@dataclass(frozen=True, slots=True)
class Wanted:
    """Eine Regel aus einer Datei oder aus der Vorlage, so wie der Nutzer sie haben will."""

    text: str
    roles: tuple[str, ...] = ()


class Guidelines:
    """Rollen dürfen hier mit einem früheren Namen stehen: Wer schreibt, hat sein Formular
    vielleicht schon länger offen."""

    def __init__(self, store: Store, now: Callable[[], datetime]) -> None:
        self._store = store
        self._now = now

    def look(self, office: str) -> Rulebook:
        with self._store.reading(office) as sheet:
            return rulebook_of(sheet)

    def add(self, office: str, text: str, roles: Iterable[str], actor: Actor) -> Guideline:
        """Der Nutzer legt sie an, die Leitung schlägt sie vor."""
        with self._store.changing(office) as sheet:
            whom = all_called(sheet.roster(), roles)
            new = added(text, whom, sheet.guidelines(), sheet.reforms(), actor, self._now())
            sheet.save_guidelines((new,))
            self._note(sheet, actor, new.number, Step.PROPOSED if new.is_open else Step.CREATED)
        return new

    def take_over(
        self, office: str, wanted: Iterable[Wanted], seen: Iterable[str], reading: int
    ) -> int:
        """Alle oder keine. Was schon gilt, kommt nicht noch einmal dazu, und was die Leitung schon
        vorschlug, gilt damit. Liefert, wie viele jetzt neu gelten."""
        fresh = 0
        with self._store.changing(office) as sheet:
            for each in wanted:
                fresh += taken_into(sheet, each, self._now())
            last = taken_in(sheet.entries(OFFICE))
            everything = last.seen.union(seen) if last else frozenset(seen)
            due = last.due if last else None
            before = {
                SEEN: json.dumps(sorted(everything)),
                DUE: json.dumps(due),
                READING: json.dumps(reading),
            }
            sheet.add(Entry(OFFICE, self._now(), USER, What.RULES_TAKEN, before=before))
        return fresh

    def change(
        self,
        office: str,
        number: int,
        text: str,
        roles: Iterable[str],
        version: int,
        actor: Actor,
    ) -> None:
        with self._store.changing(office) as sheet:
            old, known = _guideline(sheet, number), sheet.guidelines()
            whom = all_called(sheet.roster(), roles)
            new = changed(old, text, whom, version, known, sheet.reforms(), actor)
            if new is not old:
                sheet.save_guidelines((new,))
                self._note(sheet, actor, number, Step.CHANGED, old)

    def decide(
        self,
        office: str,
        number: int,
        decision: Decision,
        actor: Actor,
        *,
        text: str = "",
        roles: Sequence[str] | None = None,
        reason: str = "",
    ) -> None:
        with self._store.changing(office) as sheet:
            old = _guideline(sheet, number)
            new = decided_on(
                old,
                decision,
                sheet.guidelines(),
                sheet.reforms(),
                actor,
                self._now(),
                text=text,
                roles=None if roles is None else all_called(sheet.roster(), roles),
                reason=reason,
            )
            sheet.save_guidelines((new,))
            why = new.decided.reason if new.decided else ""
            self._note(sheet, actor, number, _STEPS[decision], old, why)

    def order(self, office: str, ids: Sequence[str], actor: Actor) -> None:
        """`ids`: die Liste, wie der Nutzer sie haben will. Hören muss davon niemand."""
        if not actor.is_user:
            raise RefusedError(Reason.ONLY_USER)
        with self._store.changing(office) as sheet:
            listed = in_force(sheet.guidelines(), sheet.reforms())
            places = ordered(listed, ids)
            if [each.id for each in listed] == list(places):
                return
            for each in listed:
                place, source = places[each.id], each.source
                if isinstance(source, Guideline):
                    sheet.save_guidelines((replace(source, place=place),))
                else:
                    _place_reform(sheet, source, place)
            self._note(sheet, actor, None, Step.ORDERED)

    def history(self, office: str, number: int) -> tuple[Entry, ...]:
        """Das Älteste zuerst."""
        with self._store.reading(office) as sheet:
            _guideline(sheet, number)
            return history_of(sheet.entries(OFFICE), number)

    def known_to(self, office: str, actor: Actor) -> Heard:
        """Was er in diesem Augenblick weiß."""
        with self._store.reading(office) as sheet:
            return sheet.heard().get(actor.id, NOTHING_HEARD)

    def set_pace(self, office: str, pace: Pace) -> bool:
        """Was der Nutzer bei „Nächste Aufgabe von selbst“ einstellte. `False`: Stand schon da."""
        with self._store.changing(office) as sheet:
            if sheet.pace() == pace:
                return False
            sheet.save_pace(pace)
            sheet.add(Entry(OFFICE, self._now(), THE_OFFICE, What.PACED, str(pace.at_once)))
        return True

    def heard(self, office: str, actor: Actor, news: News, before: Heard) -> bool:
        """Er hat es gelesen. `before`: was er wusste, als es geschrieben wurde. Weiß er inzwischen
        etwas anderes, begann sein Gespräch vielleicht neu, und dann hört er es lieber noch einmal.
        Dann `False`."""
        return self._learn(
            office, actor, lambda heard: after_hearing(heard, news) if heard == before else heard
        )

    def spare(self, office: str, actor: Actor, news: News) -> None:
        """Der Nutzer zog den Hinweis zurück."""
        self._learn(office, actor, lambda heard: after_sparing(heard, news))

    def begun_by(
        self,
        office: str,
        actor: Actor,
        read: Collection[Listed],
        pace: Pace | None,
        *,
        afresh: bool = False,
    ) -> None:
        """Er las eben diese Regeln und diese Einstellung. Mit `afresh` ist sein Kontext leer, und
        er kennt nur das."""
        with self._store.reading(office) as sheet:
            known, before = sheet.guidelines(), sheet.heard().get(actor.id)
        own = [each.source for each in read if isinstance(each.source, Guideline)]
        if before is None and not own and pace is None:
            return
        # Klappt das Eintragen gerade nicht, sagt das Büro sie ihm noch einmal.
        with suppress(BoardError):
            self._learn(
                office,
                actor,
                lambda heard: replace(
                    after_reading(heard, own, known, actor, afresh=afresh),
                    pace=pace or (None if afresh else heard.pace),
                ),
            )

    def _learn(self, office: str, actor: Actor, step: Callable[[Heard], Heard]) -> bool:
        with self._store.changing(office) as sheet:
            before = sheet.heard().get(actor.id, NOTHING_HEARD)
            after = step(before)
            if after != before:
                sheet.save_heard(actor.id, after)
                sheet.add(Entry(OFFICE, self._now(), actor, What.TAUGHT))
        return after != before

    def _note(
        self,
        sheet: Sheet,
        actor: Actor,
        number: int | None,
        step: Step,
        old: Guideline | None = None,
        reason: str = "",
    ) -> None:
        sheet.add(guided(self._now(), actor, number, step, old, reason))


def taken_into(sheet: Sheet, wanted: Wanted, now: datetime) -> bool:
    """Der Nutzer will diese Regel. Ob sie jetzt neu gilt."""
    known, reforms = sheet.guidelines(), sheet.reforms()
    there = same_as(wanted.text, known, reforms)
    whom = all_called(sheet.roster(), wanted.roles)
    if there is None:
        new = added(wanted.text, whom, known, reforms, USER, now)
        sheet.save_guidelines((new,))
        sheet.add(guided(now, USER, new.number, Step.CREATED))
        return True
    if not isinstance(there, Guideline) or not there.is_open:
        return False
    new = decided_on(there, Decision.CONFIRM, known, reforms, USER, now, roles=whom)
    sheet.save_guidelines((new,))
    sheet.add(guided(now, USER, new.number, Step.CONFIRMED, there))
    return True


def guided(
    at: datetime,
    actor: Actor,
    number: int | None,
    step: Step,
    old: Guideline | None = None,
    reason: str = "",
) -> Entry:
    before = {STEP: step.value}
    if old:
        before |= {TEXT: old.text, ROLES: json.dumps(old.roles, ensure_ascii=False)}
    if reason:
        before[REASON] = reason
    return Entry(OFFICE, at, actor, What.GUIDED, "" if number is None else str(number), before)


def taken_in(entries: Iterable[Entry]) -> Taken | None:
    """`entries` stehen unter `OFFICE`. Der letzte Eintrag weiß auch, was die davor wussten."""
    last = next((e for e in reversed(tuple(entries)) if e.what is What.RULES_TAKEN), None)
    if last is None:
        return None
    return Taken(
        last.at,
        frozenset(json.loads(last.before[SEEN])),
        json.loads(last.before[DUE]),
        json.loads(last.before.get(READING, "1")),
    )


def rulebook_of(sheet: Sheet) -> Rulebook:
    known = tuple(sheet.guidelines())
    return Rulebook(in_force(known, sheet.reforms()), known, sheet.pace())


def history_of(entries: Iterable[Entry], number: int) -> tuple[Entry, ...]:
    """Das Älteste zuerst."""
    found = (each for each in entries if each.what is What.GUIDED and each.text == str(number))
    return tuple(sorted(found, key=lambda each: each.at))


def _place_reform(sheet: Sheet, reform: Reform, place: int) -> None:
    sheet.save_reform(replace(reform, rule=reform.rule and replace(reform.rule, place=place)))


def _guideline(sheet: Sheet, number: int) -> Guideline:
    for each in sheet.guidelines():
        if each.number == number:
            return each
    raise RefusedError(Reason.NO_GUIDELINE, number=number)
