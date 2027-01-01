"""Wen der Nutzer in der Vorführung startet, fortsetzt oder um eine Übergabe bittet. Es gilt bis
zum Ende ihres Tages.

Alle Zeiten sind Sekunden seit dem Start der Vorführung.
"""

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from threading import Lock

from officorama.buero.adapters.demo_script import Script, ScriptOffice, ScriptPerson, Step, What
from officorama.buero.domain.readings import Office
from officorama.steuerung.domain.launch import StillRunningError

FRESH_CONTEXT = 18_000
"""So viele Tokens braucht eine neue Sitzung schon vor der ersten Nachricht."""


@dataclass(frozen=True, slots=True)
class _Started:
    office: str
    key: str
    person: ScriptPerson
    moment: int
    takes_over: bool = False


@dataclass(frozen=True, slots=True)
class _HandingOver:
    office: str
    key: str
    letter: str
    moment: int
    plan: tuple[Step, ...]
    """Was sie dann tut."""
    for_today: bool = False
    """Es ist Feierabend: Sie geht nicht mehr nach dem Drehbuch, sondern wenn das Büro sie
    schickt, spätestens am Ende des Tages."""


@dataclass(frozen=True, slots=True)
class _Leaving:
    office: str
    key: str
    moment: int


_STILL = {What.LEAVES, What.BLENDER_ENDS, What.CODEX_ENDS}
"""Das bleibt vom Drehbuch übrig, wenn jemand übergibt."""
_TAKES = 1
"""So viele Sekunden dauert es mindestens, bis eine Sitzung zu Ende ist."""


class DemoStarts:
    def __init__(self, script: Script) -> None:
        self._script = script
        self._started: tuple[_Started, ...] = ()
        self._handing: tuple[_HandingOver, ...] = ()
        self._leaving: tuple[_Leaving, ...] = ()
        self._starting = Lock()

    def everybody(self) -> frozenset[tuple[str, str]]:
        """Büro und Schlüssel aller, die je gestartet wurden."""
        return frozenset((each.office, each.key) for each in self._started)

    def hand_over(self, office: str, key: str, letter: str, elapsed: float) -> bool:
        """Die Bitte `letter` ist angekommen. Jede zählt einmal, dann kommt hier `True`."""
        return self._turn(office, key, letter, elapsed, self._script.handing_over)

    def go_on(self, office: str, key: str, woken: str, elapsed: float) -> bool:
        """Sie ist geweckt und nimmt die nächste Karte. Auch das zählt je `woken` einmal."""
        return self._turn(office, key, woken, elapsed, self._script.going_on)

    def finish(
        self,
        office: str,
        key: str,
        letter: str,
        elapsed: float,
        plan: tuple[Step, ...],
    ) -> bool:
        """Sie hat vom Feierabend gehört. Auch das zählt je `letter` einmal."""
        return self._turn(office, key, letter, elapsed, plan, for_today=True)

    def leave(self, office: str, key: str, elapsed: float) -> None:
        """Gleich endet ihre Sitzung, und an diesem Tag kommt sie nicht von selbst wieder."""
        # Am nächsten Tag weiß niemand mehr davon.
        midnight = (elapsed // self._script.duration + 1) * self._script.duration
        moment = min(math.ceil(elapsed) + _TAKES, int(midnight) - 1)
        with self._starting:
            self._leaving = (*self._leaving, _Leaving(office, key, moment))

    def stay(self, office: str, key: str, elapsed: float) -> None:
        """Wer noch nicht weg ist, bleibt."""
        with self._starting:
            self._leaving = tuple(
                each
                for each in self._leaving
                if (each.office, each.key) != (office, key) or each.moment <= elapsed
            )

    def _turn(
        self,
        office: str,
        key: str,
        letter: str,
        elapsed: float,
        plan: tuple[Step, ...],
        *,
        for_today: bool = False,
    ) -> bool:
        with self._starting:
            if any((each.key, each.letter) == (key, letter) for each in self._handing):
                return False
            new = _HandingOver(office, key, letter, math.ceil(elapsed), plan, for_today)
            self._handing = (*self._handing, new)
            return True

    def start(
        self,
        office: str,
        key: str | None,
        person: ScriptPerson,
        elapsed: float,
        *,
        takes_over: bool = False,
    ) -> str:
        """Ohne `key` ist es jemand Neues. Liefert den Schlüssel. Wirft `StillRunningError`."""
        with self._starting:
            here = [each for each in self._started if each.office == office]
            if any(each.key == key and each.moment > elapsed for each in here):
                raise StillRunningError
            key = key or f"neu-{len(here) + 1}"  # kein Text: Kennung.
            new = _Started(office, key, person, math.ceil(elapsed), takes_over)
            self._started = (*self._started, new)
            return new.key

    def offices(self, attached: Iterable[Office], day: int) -> Sequence[ScriptOffice]:
        """Die Büros aus dem Drehbuch und die, in denen an diesem Tag jemand gestartet wurde."""
        begin = day * self._script.duration
        today = [
            each
            for each in sorted(
                (*self._started, *self._handing, *self._leaving),
                key=lambda each: each.moment,
            )
            if begin <= each.moment < begin + self._script.duration
        ]
        if not today:
            return self._script.offices
        scripted = {office.id: office for office in self._script.offices}
        for office in attached:
            scripted.setdefault(office.id, _empty(office))
        for each in today:
            # Ein Büro ohne Drehbuch, das der Nutzer wieder geschlossen hat, fehlt hier.
            if office := scripted.get(each.office):
                second = each.moment - begin
                match each:
                    case _Started():
                        scripted[office.id] = self._with(office, each, second)
                    case _HandingOver():
                        scripted[office.id] = _handed_over(
                            office, each, second, self._script.duration - 1
                        )
                    case _:
                        scripted[office.id] = _without(office, each.key, second)
        return tuple(scripted.values())

    def _with(self, office: ScriptOffice, started: _Started, second: int) -> ScriptOffice:
        before = [step for step in office.steps if step.second <= second]
        after = [step for step in office.steps if step.second > second]
        mine = [step for step in after if step.who == started.key]
        if mine and mine[0].what is What.ARRIVES:
            after.remove(mine[0])  # Sie ist schon da und macht dann einfach weiter.
        if What.LEAVES not in {step.what for step in mine}:
            end = max(second, self._script.duration - 1)
            after.append(_step(end, What.LEAVES, started.key))
        steps = (*before, _step(second, What.ARRIVES, started.key), *after)
        if started.takes_over:
            first = _planned(self._script.taking_over, started.key, second, steps)
            steps = _in_order((*steps, *first))
        people = office.people | {started.key: started.person}
        return office.model_copy(update={"people": people, "steps": steps})


def _handed_over(
    office: ScriptOffice, each: _HandingOver, second: int, closing: int
) -> ScriptOffice:
    """Was sie nach dem Drehbuch noch vorhatte, lässt sie jetzt."""
    steps = [
        step
        for step in office.steps
        if step.second <= second or step.who != each.key or step.what in _STILL
    ]
    if each.for_today:
        steps = [
            step.model_copy(update={"second": max(step.second, closing)})
            if (step.who, step.what) == (each.key, What.LEAVES) and step.second > second
            else step
            for step in steps
        ]
    writing = _planned(each.plan, each.key, second, steps)
    return office.model_copy(update={"steps": _in_order((*steps, *writing))})


def _without(office: ScriptOffice, key: str, second: int) -> ScriptOffice:
    """Sie geht jetzt, und was sie heute noch vorhatte, fällt aus."""
    steps = [step for step in office.steps if step.second <= second or step.who != key]
    leaving = _step(second, What.LEAVES, key)
    return office.model_copy(update={"steps": _in_order((*steps, leaving))})


def _empty(office: Office) -> ScriptOffice:
    return ScriptOffice(
        id=office.id,
        name=office.name,
        ordner=office.folder,
        git=False,
        wandfarbe=office.wall,
        personen={},
        ablauf=(),
    )


def _planned(plan: Iterable[Step], who: str, second: int, steps: Iterable[Step]) -> list[Step]:
    """`plan` ab dieser Sekunde. Wer vorher geht, kommt nicht mehr dazu."""
    leaves = max(step.second for step in steps if step.who == who and step.what is What.LEAVES)
    moved = (step.model_copy(update={"who": who, "second": second + step.second}) for step in plan)
    return [step for step in moved if step.second < leaves]


def _in_order(steps: Iterable[Step]) -> tuple[Step, ...]:
    return tuple(sorted(steps, key=lambda step: step.second))


def _step(second: int, what: What, who: str) -> Step:
    return Step(sekunde=second, was=what, wer=who)
