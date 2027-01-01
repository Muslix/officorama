"""Bausteine für Tests rund um den Stand."""

from collections.abc import Callable
from datetime import UTC, datetime

from officorama.buero.domain.events import Event
from officorama.buero.domain.helpers import Helpers
from officorama.buero.domain.readings import (
    Activity,
    Alerts,
    Boards,
    Checkouts,
    Condition,
    Desk,
    Limits,
    Office,
    Offices,
    People,
    Person,
    Safety,
    Teams,
    Usage,
)
from officorama.buero.domain.spending import Spending
from officorama.buero.ports.sources import Reading, Sources
from officorama.sitzungen.domain.fit import Fit

HOMES = {
    "Leitung": Desk.LEAD,
    "Spiel": Desk.GAME,
    "Grafik": Desk.ART,
    "Industrie": Desk.INDUSTRY,
    "Performance": Desk.PERFORMANCE,
    "Tester": Desk.TESTER,
}
"""Hier sitzen die Rollen des ersten Projekts, solange der Nutzer nichts anderes will."""
NOON = datetime(2026, 12, 28, 12, tzinfo=UTC)


def person(identifier: str = "p1", office: str = "hafen", **values: object) -> Person:
    base: dict[str, object] = {
        "name": f"Sitzung {identifier}",
        "role": None,
        "desk": Desk.FREE_1,
        "condition": Condition.WORKING,
        "activity": Activity.READING,
        "sentence": "Liest",
        "since": NOON,
        "title": "",
    }
    return Person(id=identifier, office=office, **(base | values))  # pyright: ignore[reportArgumentType]


class FakeSource[T]:
    """Liefert, was gerade in `answer` steht; eine Ausnahme darin wird geworfen."""

    def __init__(self, name: str, answer: T | Exception, interval: float = 0.001) -> None:
        self.name = name
        self.interval = interval
        self.answer = answer
        self.hint: str | None = None
        self.events: list[Event] = []
        self.before: Callable[[], object] = lambda: None
        self.reads = 0

    def read(self) -> Reading[T]:
        self.reads += 1
        self.before()
        # Der Test kann währenddessen beides neu hinlegen, die Antwort zuerst: Mit neuen Ereignissen
        # kommt so nie eine alte Antwort.
        pending = self.events
        events = tuple(pending)
        answer = self.answer
        if isinstance(answer, Exception):
            raise answer
        pending.clear()
        return Reading(answer, events, self.hint)


class FakeWorld:
    """Ein Büro ohne Git mit einer freien Person, dessen Quellen einzeln ausfallen können."""

    def __init__(self) -> None:
        self.offices = FakeSource[Offices]("Büros", (Office("hafen", "Hafen", "D:\\Hafen"),))
        self.people = FakeSource[People]("Personen", (person(condition=Condition.FREE),))
        self.usage = FakeSource("Last", Usage())
        self.teams = FakeSource[Teams]("Team", {})
        self.boards = FakeSource[Boards]("Board", {})
        self.spending = FakeSource("Verbrauch", Spending())
        self.limits = FakeSource[Limits | None]("Limit", None)
        self.alerts = FakeSource[Alerts]("Warnungen", ())
        self.checkouts = FakeSource[Checkouts]("Git", {"hafen": None})
        self.safety = FakeSource("Sicherung", Safety())
        self.fit = FakeSource("Claude Code", Fit())
        self.helpers = FakeSource("Helfer", Helpers())

    def sources(self) -> Sources:
        return Sources(
            offices=self.offices,
            people=self.people,
            usage=self.usage,
            teams=self.teams,
            boards=self.boards,
            spending=self.spending,
            limits=self.limits,
            alerts=self.alerts,
            checkouts=self.checkouts,
            safety=self.safety,
            fit=self.fit,
            helpers=self.helpers,
        )
