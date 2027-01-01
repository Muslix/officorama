"""Ein Meeting halten, darüber entscheiden und weitergeben, was dabei herauskam
(docs/adr/0077-meeting-mit-moderator.md). Jeder Schritt gilt ganz oder gar nicht."""

from collections.abc import Callable, Collection, Iterable, Sequence
from contextlib import suppress
from dataclasses import dataclass, replace
from datetime import datetime

from officorama.board.application.measuring import cards_of, reform_of
from officorama.board.domain.actors import THE_OFFICE, USER, Actor
from officorama.board.domain.guidelines import not_twice
from officorama.board.domain.handing_over import handed
from officorama.board.domain.history import OFFICE, Entry, What
from officorama.board.domain.meetings import (
    Conclusion,
    Meeting,
    Stage,
    after_look,
    awaits_lead,
    broken_off,
    called,
    concluded,
    contributions,
    decided_on,
    forgotten_by,
    is_open,
    last_held,
    looked_at,
    reached_by,
    rule_proposed,
    running,
    spared_from,
    told_off,
)
from officorama.board.domain.observations import Observation, closed
from officorama.board.domain.reforms import Judged, Reform, may_examine
from officorama.board.domain.refusals import BoardError, Reason, RefusedError
from officorama.board.domain.roster import all_called
from officorama.board.domain.rule import Decision, Standing
from officorama.board.domain.worth import Worth, held_here, worth_of
from officorama.board.ports.store import Sheet, Store


@dataclass(frozen=True, slots=True)
class Agenda:
    """Was der Moderator zu lesen bekommt, und mehr nicht."""

    meeting: Meeting
    looks: tuple[Judged, ...]
    """Die Änderungen, die noch nicht feststehen."""
    observations: tuple[Observation, ...]
    """Die offenen Beiträge zum Ablauf, der älteste zuerst."""


class Meetings:
    def __init__(self, store: Store, now: Callable[[], datetime]) -> None:
        self._store = store
        self._now = now

    def every(self, office: str) -> Sequence[Meeting]:
        with self._store.reading(office) as sheet:
            return sheet.meetings()

    def agenda(self, office: str) -> Agenda:
        with self._store.reading(office) as sheet:
            return Agenda(
                _running(sheet),
                looked_at(sheet.reforms(), cards_of(sheet)),
                tuple(filter(is_open, sheet.observations())),
            )

    def open(self, office: str, after: int = 0, rhythm: str = "") -> Meeting:
        """Nie zwei zugleich, auch wenn zwei im selben Augenblick einberufen."""
        with self._store.changing(office) as sheet:
            meeting = called(sheet.meetings(), after, self._now(), rhythm)
            self._save(sheet, meeting, THE_OFFICE)
        return meeting

    def abandon(self, office: str, number: int) -> None:
        """Ist es inzwischen gehalten, gilt das."""
        with self._store.changing(office) as sheet:
            for each in sheet.meetings():
                if each.number == number and each.stage is Stage.RUNNING:
                    self._save(sheet, broken_off(each, self._now()), THE_OFFICE)

    def worth(self, office: str) -> tuple[Meeting | None, Worth | None]:
        """Das letzte hier gehaltene, und ob sich die letzten vollen drei lohnten."""
        with self._store.reading(office) as sheet:
            meetings = sheet.meetings()
            held = held_here(meetings)
            worth = worth_of(meetings, sheet.reforms(), cards_of(sheet))
            return held[-1] if held else None, worth

    def unmeasured(self, office: str) -> Sequence[Meeting]:
        """Gehaltene, von denen noch niemand weiß, was sie kosteten."""
        return [each for each in held_here(self.every(office)) if not each.measured]

    def record(self, office: str, number: int, spent: int | None) -> None:
        """Was es kostete, einmal für immer; `None`: Es lässt sich nicht messen."""
        with self._store.changing(office) as sheet:
            for each in held_here(sheet.meetings()):
                if each.number == number and not each.measured:
                    self._save(sheet, replace(each, measured=True, spent=spent), THE_OFFICE)

    def keep_pace(self, office: str, number: int, actor: Actor) -> None:
        """Der Nutzer will nach den drei bis `number` nicht seltener tagen. Sind inzwischen drei
        weitere gehalten, gilt das für die nicht."""
        with self._store.changing(office) as sheet:
            found = worth_of(sheet.meetings(), sheet.reforms(), cards_of(sheet))
            if found and found.rounds[-1].number == number and not found.is_declined:
                self._save(sheet, replace(found.rounds[-1], declined=True), actor)

    def conclude(
        self,
        office: str,
        wanted: Conclusion,
        closing: Iterable[tuple[int, str]],
        actor: Actor,
    ) -> tuple[Meeting, Reform | None]:
        """`closing`: Beiträge, die sich erledigt haben, je mit dem Grund."""
        may_examine(actor)
        now = self._now()
        with self._store.changing(office) as sheet:
            meeting, before = _running(sheet), last_held(sheet.meetings())
            known, observations, cards = sheet.reforms(), sheet.observations(), cards_of(sheet)
            looks = looked_at(known, cards)
            since = before.begun if before else None
            said = contributions(observations, handed(sheet.latest(What.HANDED_OVER)), since)
            proposal = rule_proposed(
                wanted, meeting, before, known, observations, cards, actor, now
            )
            held = concluded(meeting, wanted, looks, said, proposal, actor, now)
            for found in looks:
                if (new := after_look(found, actor, now)) is not found.reform:
                    self._save_reform(sheet, new, actor)
            if proposal:
                self._save_reform(sheet, proposal, actor)
            self._close(sheet, closing, actor)
            self._save(sheet, held, actor)
        return held, proposal

    def decide(
        self,
        office: str,
        number: int,
        decision: Decision,
        actor: Actor,
        *,
        change: str = "",
        roles: Sequence[str] | None = None,
        reason: str = "",
    ) -> Reform:
        """Entscheiden zwei zugleich, gilt, wer zuerst schreibt. Ob die Leitung darf, zählt in
        diesem Augenblick, nicht, als sie den Vorschlag las."""
        with self._store.changing(office) as sheet:
            new = decided_on(
                reform_of(sheet, number),
                decision,
                actor,
                self._now(),
                change=change,
                roles=None if roles is None else all_called(sheet.roster(), roles),
                reason=reason,
                entrusted=sheet.lead_decides(),
            )
            if decision is Decision.CONFIRM:
                not_twice(new.change, sheet.guidelines(), sheet.reforms())
            self._save_reform(sheet, new, actor)
            if new.rule and decision is Decision.CONFIRM:
                self._settle(sheet, new.rule.sources, number, actor)
        return new

    def entrust(self, office: str, *, lead_decides: bool) -> bool:
        """Was der Nutzer eingestellt hat. `False`: Stand schon da."""
        with self._store.changing(office) as sheet:
            if sheet.lead_decides() is lead_decides:
                return False
            sheet.save_lead_decides(lead_decides)
            sheet.add(Entry(OFFICE, self._now(), USER, What.ENTRUSTED, str(int(lead_decides))))
        return True

    def for_lead(self, office: str) -> Reform | None:
        """Der Vorschlag, über den die Leitung entscheiden soll."""
        with self._store.reading(office) as sheet:
            waiting = undecided(sheet.reforms())
            entrusted = sheet.lead_decides()
        return waiting if waiting and awaits_lead(waiting, entrusted=entrusted) else None

    def reach(self, office: str, number: int, crew: Collection[Actor]) -> None:
        """Diese kennen die Regel jetzt."""
        self._change(office, number, lambda reform: reached_by(reform, crew, self._now()))

    def told_off(self, office: str, number: int, person: str) -> None:
        self._change(office, number, lambda reform: told_off(reform, person))

    def spare(self, office: str, number: int, person: str) -> None:
        """Der Nutzer zog den Hinweis auf sie zurück."""
        self._change(office, number, lambda reform: spared_from(reform, person))

    def begun_by(
        self, office: str, actor: Actor, read: Collection[int], *, afresh: bool = False
    ) -> None:
        """Er bekam seinen Einstieg, und darin standen die Regeln `read`. Die kennt er jetzt. Was
        nicht mehr gilt, muss ihm niemand mehr sagen. Mit `afresh` ist sein Kontext leer: Was fehlt,
        kennt er auch dann nicht, wenn er es früher einmal las."""
        with self._store.reading(office) as sheet:
            known = sheet.reforms()
        # Klappt das Eintragen gerade nicht, sagt das Büro sie ihm noch einmal.
        with suppress(BoardError):
            for each in known:
                if each.rule is None:
                    continue
                if each.number in read:
                    self.reach(office, each.number, (actor,))
                elif any(one.id == actor.id for one in each.rule.owed):
                    self.told_off(office, each.number, actor.id)
                elif afresh and each.rule.is_valid:
                    self._change(office, each.number, lambda one: forgotten_by(one, actor.id))

    def _change(self, office: str, number: int, change: Callable[[Reform], Reform]) -> None:
        with self._store.changing(office) as sheet:
            reform = reform_of(sheet, number)
            new = change(reform)
            if new is not reform:
                self._save_reform(sheet, new, THE_OFFICE)

    def _close(self, sheet: Sheet, closing: Iterable[tuple[int, str]], actor: Actor) -> None:
        for number, reason in closing:
            known = next((e for e in sheet.observations() if e.number == number), None)
            if known is None or not is_open(known):
                raise RefusedError(Reason.NO_OBSERVATION, number=number)
            new = closed(known, actor, self._now(), reason, in_meeting=True)
            self._save_observation(sheet, new, actor)

    def _settle(self, sheet: Sheet, sources: Collection[int], reform: int, actor: Actor) -> None:
        """Was inzwischen aus anderem Grund geschlossen wurde, bleibt es."""
        for each in sheet.observations():
            if each.number in sources and is_open(each):
                self._save_observation(sheet, replace(each, reform=reform), actor)

    def _save(self, sheet: Sheet, meeting: Meeting, actor: Actor) -> None:
        sheet.save_meeting(meeting)
        sheet.add(Entry(OFFICE, self._now(), actor, What.MEETING, str(meeting.number)))

    def _save_reform(self, sheet: Sheet, reform: Reform, actor: Actor) -> None:
        sheet.save_reform(reform)
        sheet.add(Entry(OFFICE, self._now(), actor, What.REFORMED, str(reform.number)))

    def _save_observation(self, sheet: Sheet, new: Observation, actor: Actor) -> None:
        sheet.save_observations((new,))
        sheet.add(Entry(OFFICE, self._now(), actor, What.OBSERVED, str(new.number)))


def undecided(reforms: Iterable[Reform]) -> Reform | None:
    """Über diese hat noch niemand entschieden. Eine zweite gibt es höchstens aus einer Sicherung:
    Sie kommt danach dran."""
    return next(
        (e for e in reforms if e.rule and e.rule.standing is Standing.PROPOSED),
        None,
    )


def _running(sheet: Sheet) -> Meeting:
    if meeting := running(sheet.meetings()):
        return meeting
    raise RefusedError(Reason.NO_MEETING)
