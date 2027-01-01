"""Wer in der Vorführung auf einen Platz wartet. Vergeben wird nach denselben Regeln wie am echten
PC, nur fragt das Drehbuch."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from functools import lru_cache

from officorama.buero.adapters.demo_script import ScriptLoad, ScriptSlot
from officorama.buero.ports.slots import Slots
from officorama.plaetze.domain.line import Line, Request, Run, Scene, lines, settle

type Limits = tuple[tuple[str, int], ...]


@dataclass(frozen=True, slots=True)
class Played:
    lines: tuple[Line, ...]
    running: Mapping[str, tuple[str, ScriptLoad]]
    """Je Person, welches Programm auf ihrem Platz läuft."""


class SlotPlay:
    """Spielt den Tag bis zu einer Sekunde nach. Was der Nutzer dabei steuert, zählt nicht mit."""

    def __init__(
        self,
        asked: Mapping[str, Sequence[ScriptSlot]],
        alone: Callable[[int], Sequence[Run]],
        begin: datetime,
    ) -> None:
        """`asked`: je Person, wann sie einen Platz will. `alone`: was sonst in einer Sekunde
        läuft."""
        self._asked = [(person, slot) for person, slots in asked.items() for slot in slots]
        self._alone = alone
        self._begin = begin
        self._day = lru_cache(maxsize=4)(self._played)

    def at(self, second: float, limits: Mapping[str, int]) -> Played:
        day = self._day(tuple(limits.items()))
        return day[min(int(second), len(day) - 1)]

    def _played(self, limits: Limits) -> tuple[Played, ...]:
        """Jede Sekunde, bis niemand mehr etwas will."""
        requests: tuple[Request, ...] = ()
        found: list[Played] = []
        second = 0
        while requests or any(slot.since >= second for _, slot in self._asked):
            now = self._begin + timedelta(seconds=second)
            over = {each.id for each in requests if each.granted and self._is_over(each, now)}
            requests = tuple(
                replace(each, alive=now) for each in requests if each.id not in over
            ) + tuple(
                Request(f"{number}", slot.program, slot.count, now, session=person, alive=now)
                for number, (person, slot) in enumerate(self._asked)
                if slot.since == second
            )
            # Was auf einem Platz läuft, zählt schon als vergeben.
            scene = Scene(self._alone(second), dict(limits))
            requests = settle(requests, scene, now)
            found.append(Played(lines(requests, scene), self._running(requests)))
            second += 1
        return (*found, Played(lines((), Scene((), dict(limits))), {}))

    def _is_over(self, request: Request, now: datetime) -> bool:
        lasts = self._asked[int(request.id)][1].lasts
        return now - (request.granted or now) >= timedelta(seconds=lasts)

    def _running(self, requests: Sequence[Request]) -> dict[str, tuple[str, ScriptLoad]]:
        found: dict[str, tuple[str, ScriptLoad]] = {}
        for request in requests:
            load = self._asked[int(request.id)][1].load
            if request.granted and load:
                found[request.session] = request.program, load
        return found


class DemoSlots(Slots):
    """Geweckt wird hier niemand: Wer dran ist, macht im Drehbuch von selbst weiter."""

    def __init__(self, now: Callable[[], tuple[Line, ...]]) -> None:
        self._now = now

    def lines(self) -> tuple[Line, ...]:
        return self._now()

    def tend(self, scene: Scene, now: datetime) -> tuple[Request, ...]:
        del scene, now
        return ()

    def told(self, request: Request) -> None:
        del request
