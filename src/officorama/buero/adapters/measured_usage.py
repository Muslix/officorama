"""Die Quelle „Last“ am echten PC: misst laufend und sagt, wer an welchem Testrechner sitzt."""

from collections.abc import Callable, Iterable
from pathlib import Path

from officorama.buero.domain.offices import office_of
from officorama.buero.domain.readings import (
    GodotPlaces,
    Load,
    Machine,
    NamedLoad,
    Office,
    Offices,
    Program,
    Usage,
)
from officorama.buero.ports.sources import Reading
from officorama.codex.domain.runs import Run as CodexOfSession
from officorama.last.application.meter import Meter
from officorama.last.domain.codex import CodexRun
from officorama.last.domain.godot import PLACES, Godot, GodotRun, seated
from officorama.last.domain.programs import BLENDER
from officorama.last.domain.usage import Row
from officorama.last.domain.usage import Usage as Measured
from officorama.plaetze.domain.line import Run
from officorama.sitzungen.domain.session import moment_of

MIB = 1024 * 1024
GODOT_FILES = ("project.godot", "*/project.godot")
BLENDER_FILES = ("*.blend", "*/*.blend", "*/*/*.blend")


class MeasuredUsage:
    name = "Last"
    interval = 2.0

    def __init__(
        self,
        open_meter: Callable[[], Meter],
        offices: Callable[[], Offices],
        places: Callable[[], int] = lambda: PLACES,
    ) -> None:
        self._open_meter = open_meter
        """Erst beim ersten Lesen: Scheitert es, fehlt nur die Last und nicht das ganze Büro."""
        self._offices = offices
        self._at_once = places
        self._meter: Meter | None = None
        self._seats: dict[str, tuple[GodotRun | None, ...]] = {}
        self._latest: Usage | None = None
        self._searched: set[str] = set()
        """Nach `.blend` sucht es je Büro nur einmal: Der Ordner kann groß sein."""
        self._blender: set[str] = set()
        self._codex: tuple[CodexRun, ...] | None = None

    def latest(self) -> Usage | None:
        """Für die Warnungen; `None`, wenn die letzte Messung scheiterte."""
        return self._latest

    def codex_runs(self) -> tuple[CodexOfSession, ...] | None:
        """Für die Helfer; `None`, wenn die letzte Messung scheiterte."""
        runs = self._codex
        return (
            None
            if runs is None
            else tuple(
                CodexOfSession(
                    run.pid, moment_of(run.started), run.owner.session if run.owner else None
                )
                for run in runs
            )
        )

    def read(self) -> Reading[Usage]:
        try:
            self._latest = usage = self._measure()
        except Exception:
            self._latest = self._codex = None
            raise
        return Reading(usage)

    def _measure(self) -> Usage:
        self._meter = self._meter or self._open_meter()
        measured = self._meter.measure()
        self._codex = measured.codex
        rows = tuple(_row(row) for row in measured.usage.rows)
        return Usage(
            _machine(measured.usage, rows),
            rows,
            self._places(measured.godot),
            self._renders(measured.usage.rows),
            tuple(
                Run(run.program, moment_of(run.started), run.owner.session if run.owner else "")
                for run in measured.heavy
            ),
        )

    def _renders(self, rows: Iterable[Row]) -> frozenset[str]:
        """Einmal gesehen genügt: Der Renderplatz soll nicht kommen und gehen."""
        offices = self._offices()
        for office in offices:
            if office.found and office.id not in self._searched:
                self._searched.add(office.id)
                if _holds(office, BLENDER_FILES):
                    self._blender.add(office.id)
        for row in rows:
            if row.owner and any(program.name == BLENDER for program in row.programs):
                office = office_of(row.owner.folder, offices)
                self._blender |= {office.id} if office else set()
        return frozenset(self._blender)

    def _places(self, godot: Godot) -> dict[str, GodotPlaces]:
        offices = self._offices()
        sessions: dict[str, dict[GodotRun, str]] = {
            office.id: {} for office in offices if _holds(office, GODOT_FILES)
        }
        for run, owner in godot.running:
            office = office_of(owner.folder, offices) if owner else None
            if owner and office and office.id in sessions:
                sessions[office.id][run] = owner.session
        most = min(self._at_once(), PLACES)  # Mehr Testrechner stehen nicht im Raum.
        self._seats = {
            office: seated(_as_many(self._seats.get(office, ()), most), running)
            for office, running in sessions.items()
        }
        return {
            office: GodotPlaces(tuple(sessions[office][run] if run else None for run in seats))
            for office, seats in self._seats.items()
        }


def _as_many(seats: tuple[GodotRun | None, ...], most: int) -> tuple[GodotRun | None, ...]:
    """Der Nutzer kann die Zahl der Plätze ändern, während an ihnen jemand sitzt."""
    return (*seats, *(None,) * most)[:most]


def _holds(office: Office, patterns: Iterable[str]) -> bool:
    folder = Path(office.folder)
    return office.found and any(any(folder.glob(pattern)) for pattern in patterns)


def _machine(usage: Measured, rows: tuple[NamedLoad, ...]) -> Machine:
    """Speicher als Summe der abgerundeten Zeilen, sonst fehlten am Ende ein paar MB."""
    return Machine(
        cpu=usage.machine.cpu,
        ram_mb=sum(row.load.ram_mb for row in rows),
        ram_total_mb=usage.memory.ram_total // MIB,
        gpu=usage.machine.gpu,
        vram_mb=sum(row.load.vram_mb for row in rows),
        vram_total_mb=usage.memory.vram_total // MIB,
    )


def _row(row: Row) -> NamedLoad:
    load = row.load
    return NamedLoad(
        name=row.name,
        load=Load(
            cpu=load.cpu,
            ram_mb=int(load.ram // MIB),
            gpu=load.gpu,
            vram_mb=int(load.vram // MIB),
            programs=tuple(
                Program(
                    name=program.name,
                    count=program.count,
                    cpu=program.load.cpu,
                    ram_mb=int(program.load.ram // MIB),
                    gpu=program.load.gpu,
                    vram_mb=int(program.load.vram // MIB),
                )
                for program in row.programs
            ),
        ),
        session=row.owner.session if row.owner else None,
    )
