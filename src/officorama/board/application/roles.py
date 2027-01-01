"""Die Rollen eines Büros in seiner Datenbank: lesen, ändern, einmal übernehmen
(docs/adr/0074-rollen-am-board.md)."""

import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from officorama.board.application.guiding import Taken, Wanted, guided, taken_in, taken_into
from officorama.board.application.recurring import Step as Recurs
from officorama.board.application.recurring import noted
from officorama.board.domain.actors import THE_OFFICE, USER, Actor
from officorama.board.domain.guidelines import Step, renamed_guideline
from officorama.board.domain.history import (
    LEFT_OUT,
    OFFICE,
    ROLE,
    ROLES,
    TABLE,
    TASK,
    Entry,
    What,
)
from officorama.board.domain.meetings import renamed_meeting, renamed_reform
from officorama.board.domain.recurring import renamed_recurring
from officorama.board.domain.roster import (
    Roster,
    changes_between,
    renamed_in,
    renamed_observation,
    renames,
)
from officorama.board.ports.store import Sheet, Store


@dataclass(frozen=True, slots=True)
class Adoption:
    """Was zuletzt aus einer Tabelle in `ABLAUF.md` kam."""

    at: datetime
    table: tuple[tuple[str, str], ...]
    """Je Rolle ihr Name und was sie macht, so wie es dort stand."""
    left_out: tuple[str, ...] = ()
    """So darf hier keine Rolle heißen."""
    names: tuple[str, ...] = ()
    """Diese Rollen hatte das Büro danach."""


@dataclass(frozen=True, slots=True)
class Kept:
    roster: Roster = ()
    adoption: Adoption | None = None
    """`None`, wenn die Rollen nie aus einer Tabelle kamen."""
    rules: Taken | None = None
    """`None`, solange die Arbeitsregeln in den Dateien des Teams noch gelten."""


class RoleList:
    def __init__(self, store: Store, now: Callable[[], datetime]) -> None:
        self._store = store
        self._now = now

    def changes(self) -> Mapping[str, int]:
        """Wie beim Board: je Büro eine Zahl, die mit jeder Änderung steigt."""
        return self._store.changes()

    def look(self, office: str) -> Kept:
        with self._store.reading(office) as sheet:
            return Kept(sheet.roster(), _last_adoption(sheet), taken_in(sheet.entries(OFFICE)))

    def keep(self, office: str, roster: Roster) -> None:
        """Der Nutzer hat etwas geändert. Heißt eine Rolle jetzt anders, zieht alles am Board, was
        für sie ist oder von ihr stammt, im selben Schritt mit."""
        with self._store.changing(office) as sheet:
            self._save(sheet, roster, USER)

    def begin(self, office: str, roster: Roster, rules: Iterable[Wanted]) -> bool:
        """Ein neues Team mit seinen ersten Arbeitsregeln, alles oder nichts. `False`: Es gibt schon
        eines, und dann bleibt es, wie es ist."""
        with self._store.changing(office) as sheet:
            if sheet.roster():
                return False
            self._save(sheet, roster, USER)
            for each in rules:
                taken_into(sheet, each, self._now())
        return True

    def adopt(
        self,
        office: str,
        choose: Callable[[Roster], Roster],
        table: tuple[tuple[str, str], ...],
        left_out: tuple[str, ...] = (),
    ) -> Roster:
        """`choose` bekommt, was schon dasteht. Zweimal dieselbe Tabelle ändert nichts. Liefert, was
        jetzt gilt."""
        with self._store.changing(office) as sheet:
            last, roster = _last_adoption(sheet), choose(sheet.roster())
            new = self._save(sheet, roster, THE_OFFICE)
            if new or last is None or last.table != table:
                names = [each.name for each in roster]
                before = {TABLE: _json(table), LEFT_OUT: _json(left_out), ROLES: _json(names)}
                self._note(sheet, OFFICE, THE_OFFICE, What.ROLES_ADOPTED, before=before)
        return roster

    def _save(self, sheet: Sheet, roster: Roster, actor: Actor) -> bool:
        before = sheet.roster()
        if roster != before:
            sheet.save_roster(roster)
        names = dict(renames(roster))
        for was, each in changes_between(before, roster):
            if was and was.name != each.name:
                names[was.name] = each.name  # Auch „bau“, das jetzt „Bau“ heißt.
            if was is None:
                self._note(sheet, OFFICE, actor, What.ROLE_ADDED, each.name, {TASK: each.does})
            else:
                old = {ROLE: was.name, TASK: was.does}
                self._note(sheet, OFFICE, actor, What.ROLE_CHANGED, each.name, old)
        if names:
            self._follow(sheet, names, actor)
        return roster != before

    def _follow(self, sheet: Sheet, names: Mapping[str, str], actor: Actor) -> None:
        """Auch Karten, die schon jemand hat: Gibt er sie zurück, sind sie wieder für die Rolle
        da."""
        folded = {old.casefold(): name for old, name in names.items()}

        def now(role: str) -> str:
            return folded.get(role.casefold(), role)

        before = sheet.as_left()
        after = renamed_in(before, now)
        cards = [each for at, each in after.cards.items() if each is not before.cards[at]]
        sheet.save_cards(cards)
        insights = [each for at, each in after.insights.items() if each is not before.insights[at]]
        sheet.save_insights(insights)
        questions = [
            each for at, each in after.questions.items() if each is not before.questions[at]
        ]
        for each in questions:
            sheet.save_question(each)
        for card in cards:
            if card.meant_for != before.cards[card.number].meant_for:
                name = card.meant_for.name if card.meant_for else ""
                self._note(sheet, card.number, actor, What.ASSIGNED, name)
        for insight in insights:
            if insight.roles != before.insights[insight.number].roles:
                roles = ", ".join(insight.roles)
                self._note(sheet, insight.number, actor, What.ASSIGNED, roles)
        for question in questions:
            if question.meant_for != before.questions[question.number].meant_for:
                self._note(sheet, question.number, actor, What.ASSIGNED, question.meant_for)
        pairs = ((each, renamed_observation(each, names)) for each in sheet.observations())
        observed = [new for old, new in pairs if new is not old]
        sheet.save_observations(observed)
        for each in observed:
            self._note(sheet, OFFICE, actor, What.OBSERVED, str(each.number))
        self._follow_in_meetings(sheet, names, actor)
        self._follow_in_guidelines(sheet, names, actor)
        self._follow_in_recurring(sheet, names, actor)
        sheet.rename_in_handovers(folded)

    def _follow_in_guidelines(self, sheet: Sheet, names: Mapping[str, str], actor: Actor) -> None:
        for old in sheet.guidelines():
            if (new := renamed_guideline(old, names)) is not old:
                sheet.save_guidelines((new,))
                sheet.add(guided(self._now(), actor, old.number, Step.RENAMED, old))

    def _follow_in_recurring(self, sheet: Sheet, names: Mapping[str, str], actor: Actor) -> None:
        for old in sheet.recurring():
            if (new := renamed_recurring(old, names)) is not old:
                sheet.save_recurring((new,))
                sheet.add(noted(self._now(), actor, new, Recurs.RENAMED, old))

    def _follow_in_meetings(self, sheet: Sheet, names: Mapping[str, str], actor: Actor) -> None:
        for reform in sheet.reforms():
            if (new := renamed_reform(reform, names)) != reform:
                sheet.save_reform(new)
                self._note(sheet, OFFICE, actor, What.REFORMED, str(new.number))
        for meeting in sheet.meetings():
            if (then := renamed_meeting(meeting, names)) != meeting:
                sheet.save_meeting(then)
                self._note(sheet, OFFICE, actor, What.MEETING, str(then.number))

    def _note(
        self,
        sheet: Sheet,
        number: int,
        actor: Actor,
        what: What,
        text: str = "",
        before: Mapping[str, str] | None = None,
    ) -> None:
        sheet.add(Entry(number, self._now(), actor, what, text, before or {}))


def _last_adoption(sheet: Sheet) -> Adoption | None:
    taken = [each for each in sheet.entries(OFFICE) if each.what is What.ROLES_ADOPTED]
    return _adoption(taken[-1]) if taken else None


def _adoption(entry: Entry) -> Adoption:
    table: Sequence[Sequence[str]] = json.loads(entry.before[TABLE])
    left_out: Sequence[str] = json.loads(entry.before[LEFT_OUT])
    names: Sequence[str] = json.loads(entry.before[ROLES])
    rows = tuple((name, does) for name, does in table)
    return Adoption(entry.at, rows, tuple(left_out), tuple(names))


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)
