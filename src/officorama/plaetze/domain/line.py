"""Wer als Nächstes ein schweres Programm starten darf (docs/adr/0092-plaetze.md).

Alles hier ist reine Rechnung: aus dem, was angefragt ist und was läuft, wird, wer einen Platz hat
und wer wartet. Beendet wird nie etwas.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from enum import StrEnum

from officorama.plaetze.domain.limits import most_of, same

LAPSES = timedelta(minutes=2)
"""So lange bleibt ein Platz frei, den sich jemand geholt hat und nicht benutzt."""
SILENT = timedelta(seconds=15)
"""Meldet sich ein Befehl so lange nicht, ist er abgestürzt oder beendet worden."""


class Stand(StrEnum):
    ASKED = "gefragt"
    """Das Büro hat noch nicht geantwortet."""
    WAITING = "wartet"
    GRANTED = "frei"
    UNLIMITED = "ohne_grenze"
    TOO_MANY = "zu_viele"
    """So viele Plätze hat das Programm gar nicht."""


@dataclass(frozen=True, slots=True)
class Request:
    """Jemand will `count` von einem Programm starten: alle auf einmal oder keines."""

    id: str
    program: str
    count: int
    asked: datetime
    person: str = ""
    """Wer mit dem Werkzeug fragte."""
    session: str = ""
    """Aus welcher Sitzung der Befehl kam; leer, wenn aus keiner."""
    alive: datetime | None = None
    """Letztes Lebenszeichen des Befehls; `None` beim Werkzeug."""
    stand: Stand = Stand.ASKED
    rank: int = 0
    """Der wievielte in der Schlange, ab 1."""
    most: int = 0
    """Wie viele Plätze es gibt."""
    granted: datetime | None = None
    used: int = 0
    """So viele davon liefen schon zugleich."""
    leaves: bool = False
    """Sie weiß, dass sie warten muss: Ist sie dran, muss das Büro sie wecken."""
    told: bool = False
    """Sie weiß, dass sie dran ist."""

    @property
    def by_command(self) -> bool:
        return self.alive is not None


@dataclass(frozen=True, slots=True)
class Run:
    """Ein laufendes schweres Programm, mit oder ohne Platz."""

    program: str
    started: datetime
    session: str = ""


@dataclass(frozen=True, slots=True)
class Someone:
    """Wer hinter einer Anfrage steht."""

    on_hold: bool = False
    ahead: timedelta = timedelta()
    """So viel früher, als sie fragte, gilt ihre Anfrage: Ihre Karte ist dringender."""


NOBODY = Someone()


@dataclass(frozen=True, slots=True)
class Scene:
    runs: Sequence[Run] = ()
    limits: Mapping[str, int] = field(default_factory=dict[str, int])
    people: Mapping[str, Someone] = field(default_factory=dict[str, Someone])
    """Nur, wer da ist."""
    sessions: Mapping[str, str] = field(default_factory=dict[str, str])
    """Zu jeder Kennung einer Sitzung ihre Person: Nach `/clear` hat eine mehrere."""
    hold: bool = False
    """Der Nutzer hat alle angehalten, etwa weil er spielen will."""

    def owner(self, request: Request) -> str:
        return request.person or self.sessions.get(request.session, request.session)

    def someone(self, request: Request) -> Someone:
        return self.people.get(self.owner(request), NOBODY)


@dataclass(frozen=True, slots=True)
class Waiting:
    program: str
    person: str
    """Leer, wenn es ein Skript außerhalb jeder Sitzung ist."""
    rank: int
    count: int = 1


@dataclass(frozen=True, slots=True)
class Line:
    """Ein Programm mit seinen Plätzen."""

    program: str
    most: int
    taken: int = 0
    """Was läuft und was vergeben ist. Kann mehr sein als `most`: Manche fragen nicht."""
    waiting: tuple[Waiting, ...] = ()


def settle(requests: Iterable[Request], scene: Scene, now: datetime) -> tuple[Request, ...]:
    """Die Anfragen, die noch gelten, mit ihrem neuen Stand. Wer fehlt, ist erledigt."""
    settled: list[Request] = []
    by_program: dict[str, list[Request]] = {}
    for request in requests:
        if _stays(request, scene, now):
            by_program.setdefault(request.program.casefold(), []).append(request)
    for program, each in by_program.items():
        most = most_of(scene.limits, program)
        settled += (
            [_free(request, now, Stand.UNLIMITED) for request in each]
            if most is None
            else _share(each, scene, most, now)
        )
    return tuple(settled)


def lines(settled: Iterable[Request], scene: Scene) -> tuple[Line, ...]:
    """Je Grenze eine, auch wenn gerade niemand dort ansteht."""
    asked = tuple(settled)
    found: list[Line] = []
    for program, most in scene.limits.items():
        mine = [each for each in asked if same(each.program, program)]
        held = [each for each in mine if each.granted]
        queue = sorted(
            (each for each in mine if each.stand is Stand.WAITING), key=lambda each: each.rank
        )
        waiting = tuple(
            Waiting(program, scene.owner(each), each.rank, each.count) for each in queue
        )
        _, alone = _matched(held, scene, program)
        found.append(Line(program, most, alone + sum(each.count for each in held), waiting))
    return tuple(found)


def _stays(request: Request, scene: Scene, now: datetime) -> bool:
    """Wer gegangen ist, steht nicht mehr an und hält auch keinen Platz."""
    if request.alive is not None:
        return now - request.alive <= SILENT
    if request.told and request.stand in (Stand.UNLIMITED, Stand.TOO_MANY):
        return False
    return request.person in scene.people


def _share(requests: Sequence[Request], scene: Scene, most: int, now: datetime) -> list[Request]:
    held, alone = _matched([each for each in requests if each.granted], scene, requests[0].program)
    kept = [
        replace(each, stand=Stand.GRANTED, most=most)
        for each, running in held
        if running or each.by_command or not _is_over(each, now)
    ]
    taken = alone + sum(each.count for each in kept)
    waiting = [each for each in requests if each.granted is None]
    kept += [
        replace(each, stand=Stand.TOO_MANY, rank=0, most=most)
        for each in waiting
        if each.count > most
    ]
    rank, closed = 0, scene.hold
    fitting = (each for each in waiting if each.count <= most)
    for each in sorted(fitting, key=lambda each: _turn(each, scene)):
        held_up = scene.someone(each).on_hold
        if not (closed or held_up) and taken + each.count <= most:
            taken += each.count
            kept.append(_free(replace(each, most=most), now, Stand.GRANTED))
            continue
        # Wer vorn steht, hält alle hinter sich auf. Sonst käme, wer zwei Plätze auf einmal braucht,
        # nie dran. Nur wer auf „Hold“ steht, lässt die anderen vor: Er könnte nichts starten.
        closed = closed or not held_up
        rank += 1
        kept.append(replace(each, stand=Stand.WAITING, rank=rank, most=most))
    return kept


def _turn(request: Request, scene: Scene) -> tuple[datetime, datetime, str]:
    """Eine feste Reihenfolge. Jeder kommt dran: Wer viel später fragt, überholt auch mit der
    dringendsten Karte nicht mehr."""
    return request.asked - scene.someone(request).ahead, request.asked, request.id


def _free(request: Request, now: datetime, stand: Stand) -> Request:
    return replace(request, stand=stand, rank=0, granted=request.granted or now)


def _is_over(request: Request, now: datetime) -> bool:
    """Ein Platz endet mit dem Programm, das ihn benutzt. Ein Befehl gibt seinen selbst zurück."""
    return request.used >= request.count or now - (request.granted or now) > LAPSES


def _matched(
    held: Iterable[Request], scene: Scene, program: str
) -> tuple[list[tuple[Request, int]], int]:
    """Je vergebenem Platz, wie viele davon gerade laufen, und wie viele außerdem laufen, für die
    niemand einen holte. Ein Platz gehört zu dem, was dieselbe Sitzung danach startete."""
    free = sorted(
        (run for run in scene.runs if same(run.program, program)), key=lambda run: run.started
    )
    found: list[tuple[Request, int]] = []
    for request in sorted(held, key=lambda each: (each.granted or each.asked, each.id)):
        since, who = request.granted or request.asked, scene.owner(request)
        mine = [
            run
            for run in free
            if run.started >= since and scene.sessions.get(run.session, run.session) == who
        ][: request.count]
        for run in mine:
            free.remove(run)
        found.append((replace(request, used=max(request.used, len(mine))), len(mine)))
    return found, len(free)
