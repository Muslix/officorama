"""Ein PC, auf dem mehrere dasselbe schwere Programm wollen."""

from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import timedelta
from itertools import count
from pathlib import Path

from officorama.plaetze.adapters.line_file import LineFile
from officorama.plaetze.application.asking import SlotDesk, woken
from officorama.plaetze.application.granting import Granting
from officorama.plaetze.application.queueing_up import QueueingUp
from officorama.plaetze.domain.line import Request, Run, Scene, Someone
from officorama.plaetze.ports.program import Programs, Started
from officorama.shared.language import Sentence
from tests.unit.language import german
from tests.unit.offices import NOON


class Pc:
    """Spielt die Zeit: Jedes Warten ist ein Takt, in dem das Büro nachsieht, wenn es offen ist."""

    def __init__(self, folder: Path, **limits: int) -> None:
        self.store = LineFile(folder)
        self.now = NOON
        self.runs: list[Run] = []
        self.limits = {name.title(): most for name, most in limits.items()}
        self.people = {name: Someone() for name in ("spiel", "grafik", "tester", "leitung")}
        self.hold = False
        self.is_open = True
        self.office = Granting(self.store)
        self.woken: list[tuple[str, str]] = []
        self.numbers = count(1)
        self.meanwhile: Callable[[], None] = lambda: None
        """Was in jedem Takt sonst noch geschieht."""

    @property
    def scene(self) -> Scene:
        sessions = {f"s-{name}": name for name in self.people}
        return Scene(tuple(self.runs), self.limits, self.people, sessions, self.hold)

    def passes(self, seconds: float = 1) -> None:
        self.now += timedelta(seconds=seconds)
        self.meanwhile()
        if self.is_open:
            self.looks()

    def looks(self) -> None:
        for request in self.office.tend(self.scene, self.now):
            self.woken.append((request.person, german(woken(request))))
            self.office.told(request)

    def new_id(self) -> str:
        return f"{next(self.numbers):03}"

    def desk(self, person: str, command: str = "") -> SlotDesk:
        return SlotDesk(
            self.store,
            person,
            german,
            lambda: self.now,
            wait=self.passes,
            new_id=self.new_id,
            command=command,
        )

    def asks(self, person: str, program: str = "blender", many: int = 1) -> str:
        """Nur das erste Wort der Antwort zählt meist: „Frei“ oder „Alle“."""
        return self.desk(person).ask(program, many)

    def starts(self, person: str, program: str = "Blender") -> Run:
        run = Run(program, self.now, f"s-{person}" if person else "")
        self.runs.append(run)
        return run

    def ends(self, run: Run) -> None:
        self.runs.remove(run)

    def requests(self) -> dict[str, Request]:
        with self.store.changing() as sheet:
            return {each.person or each.session: each for each in sheet.requests()}

    def taken(self, program: str = "Blender") -> int:
        return next(line.taken for line in self.office.lines() if line.program == program)

    def waiting(self, program: str = "Blender") -> list[str]:
        [line] = [line for line in self.office.lines() if line.program == program]
        return [each.person for each in line.waiting]


class FakePrograms(Programs):
    """Läuft so viele Takte, wie es soll, und zählt auf dem PC mit."""

    def __init__(self, pc: Pc, session: str = "", lasts: int = 1, code: int = 0) -> None:
        self.pc = pc
        self.session = session
        self.lasts = lasts
        self.code = code
        self.commands: list[Sequence[str]] = []
        self.missing = False
        self.during: Callable[[], None] = lambda: None

    def start(self, command: Sequence[str]) -> Started:
        if self.missing:
            raise FileNotFoundError
        self.commands.append(command)
        run = Run("Blender", self.pc.now, self.session)
        self.pc.runs.append(run)
        programs, left = self, [self.lasts]

        class Process(Started):
            def wait(self, seconds: float) -> int | None:
                programs.pc.passes(seconds)
                programs.during()
                left[0] -= 1
                if left[0] > 0:
                    return None
                programs.pc.ends(run)
                return programs.code

        return Process()


class Script:
    """`officorama platz` in einem Skript."""

    def __init__(self, pc: Pc, session: str = "s-spiel", lasts: int = 1, code: int = 0) -> None:
        self.programs = FakePrograms(pc, session, lasts, code)
        self.told: list[str] = []
        self.line = QueueingUp(
            pc.store,
            self.programs,
            lambda: pc.now,
            wait=pc.passes,
            new_id=pc.new_id,
            tell=self._tell,
            session=session,
        )

    def _tell(self, said: Sentence) -> None:
        self.told.append(german(said))

    def run(self, many: int = 1) -> int:
        return self.line.run("blender", many, ["blender", "-b", "kran.blend"])

    @property
    def started(self) -> bool:
        return bool(self.programs.commands)


def asked(number: int, person: str, **values: object) -> Request:
    """Ab Mittag fragt jede Sekunde jemand."""
    request = Request(f"{number:03}", "Blender", 1, NOON + timedelta(seconds=number), person)
    return replace(request, **values)  # pyright: ignore[reportArgumentType]
