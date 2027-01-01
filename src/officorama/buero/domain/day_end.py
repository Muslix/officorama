"""Der Tagesabschluss: was geschafft ist, wo es weitergeht und ob der PC aus kann (Spec 8,
docs/adr/0069-meeting-und-tagesabschluss.md).

Er nennt nur, was belegt ist. Was fehlt oder nicht zu lesen war, steht als fehlend da.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta

from officorama.buero.domain.evening import MeetingStage

NIGHT = timedelta(hours=5)
"""Wer nach Mitternacht Schluss macht, beendet noch den Tag davor."""
KEPT = 100
"""So viele Tage bleiben je Büro."""


@dataclass(frozen=True, slots=True)
class Finished:
    at: datetime
    text: str
    who: str | None
    """`None`: Niemand weiß, wer."""


@dataclass(frozen=True, slots=True)
class Ran:
    """Modell und Aufwand als bloßer Text: Kennt diese Fassung einen Namen nicht, bleibt die Datei
    trotzdem lesbar."""

    model: str
    effort: str | None


@dataclass(frozen=True, slots=True)
class Step:
    """Wie es bei jemandem weitergeht."""

    person: str
    name: str
    role: str | None
    task: str = ""
    """Woran er zuletzt arbeitete, mit der Nummer; leer, wenn an keiner Aufgabe."""
    text: str = ""
    """Leer: In der Übergabe steht keiner, oder es gibt keine."""
    written: datetime | None = None
    """Von wann die Übergabe ist."""
    owes: bool = False
    """Die Übergabe von heute fehlt. `text` kommt dann aus einer älteren."""
    hired: bool = False
    """Das Büro hat ihn nur für das Meeting geholt."""
    ran: Ran | None = None
    """Womit er zuletzt lief, laut Protokoll; `None`: nicht zu lesen oder von früher."""
    chosen: Ran | None = None
    """Was beim Klick auf „Feierabend“ für seine Rolle gewählt war."""


@dataclass(frozen=True, slots=True)
class DayEnd:
    day: date
    begun: datetime
    """Wann der Nutzer „Feierabend“ drückte."""
    at: datetime
    """Von wann diese Angaben sind."""
    complete: bool = False
    """Jeder, auf den jemand wartete, ist weg, und das Meeting ist entschieden. Sollte
    niemand gehen, genügt es, dass alle fertig sind."""
    done: tuple[Finished, ...] | None = None
    """`None`: Der Verlauf war nicht zu lesen."""
    steps: tuple[Step, ...] = ()
    questions: tuple[str, ...] = ()
    meeting: MeetingStage | None = None
    change: str = ""
    """Was laut Rückblick ab jetzt gilt; leer, wenn er keine Änderung nennt oder keiner war. War an
    diesem Tag früher schon ein Meeting, gilt seine Änderung, bis ein neues gehalten ist."""
    why: str = ""
    """Woran das Meeting scheiterte."""
    ready: bool = False
    """„PC kann aus“."""
    running: tuple[str, ...] = ()
    """Was noch läuft oder nicht gesichert ist, auf dem ganzen PC."""
    spent: int | None = None
    """Tokens dieses Tages, gewichtet; `None`: nicht bekannt."""


type DayEnds = Mapping[str, tuple[DayEnd, ...]]
"""Je Büro, der neueste zuletzt."""


def day_of(at: datetime) -> date:
    """`at` in der Zeitzone des Nutzers."""
    return (at - NIGHT).date()


def day_begins(at: datetime) -> datetime:
    """Wann der Tag begann, zu dem `at` gehört."""
    return datetime.combine(day_of(at), datetime.min.time(), at.tzinfo) + NIGHT


def merged(days: Sequence[DayEnd], new: DayEnd) -> tuple[DayEnd, ...]:
    """`new` gilt für seinen Tag. Wer darin fehlt, bleibt so stehen, wie er zuletzt dastand: Der
    Stand kennt ihn nicht mehr, oder er ging schon bei einem früheren Feierabend dieses Tages."""
    before = next((each for each in days if each.day == new.day), None)
    if before:
        here = {each.person for each in new.steps}
        # Beim zweiten Feierabend hat dieselbe Rolle oft eine neue Sitzung.
        again = before.begun != new.begun
        # Ein nur fürs Meeting geholter Prüfer macht morgen nicht weiter, ersetzt also niemanden.
        ours = [each.role for each in new.steps if again and not each.hired]
        taken = {role.casefold() for role in ours if role}
        gone = tuple(
            each
            for each in before.steps
            if each.person not in here and (each.role or "").casefold() not in taken
        )
        known = {(each.person, each.role): each for each in before.steps}
        steps = (
            _ran_before(each, known.get((each.person, each.role)), again) for each in new.steps
        )
        new = replace(
            new,
            steps=(*steps, *gone),
            meeting=new.meeting or before.meeting,
            change=new.change if new.meeting is MeetingStage.HELD else before.change,
            why=new.why if new.meeting else before.why,
            done=before.done if new.done is None else new.done,
            spent=before.spent if new.spent is None else new.spent,
        )
    rest = [each for each in days if each.day != new.day]
    return tuple(sorted([*rest, new], key=lambda each: each.day))[-KEPT:]


def _ran_before(step: Step, before: Step | None, again: bool) -> Step:
    """Mit dem Modell, das zuletzt zu lesen war. Verglichen wird später mit dem, was beim Klick
    gewählt war: Ändert der Nutzer es danach, gilt seine Wahl, auch wenn der Abend noch läuft."""
    if before is None or (again and step.ran):
        return step
    return replace(step, ran=step.ran or before.ran, chosen=before.chosen or step.chosen)


def to_resume(end: DayEnd, here: Iterable[str]) -> tuple[Step, ...]:
    """Wer am nächsten Tag weitermacht: jede Rolle einmal, ohne die, die schon da sind."""
    taken = {role.casefold() for role in here}
    steps: list[Step] = []
    for step in end.steps:
        role = (step.role or "").casefold()
        if role and role not in taken and not step.hired:
            taken.add(role)
            steps.append(step)
    return tuple(steps)
