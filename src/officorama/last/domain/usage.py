"""Was braucht jede Sitzung? Die Summe aller Zeilen ist immer die Last des Rechners.

Prozesse allein ergeben sie nicht: Kern, Treiber und gemeinsamer Speicher gehören niemandem, und wer
zwischen zwei Aufnahmen endet, steht in keiner Liste mehr. Andersherum meldet `dwm.exe` mehr
Kartenspeicher, als es gibt. Beides gleicht „Übriges“ aus, nicht die Zeile einer Sitzung.
"""

from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass

from officorama.last.domain.processes import Gpu, Memory, Owner, Process, Snapshot, owner_of
from officorama.last.domain.programs import is_wsl, program

WSL = "WSL"
"""Alles, was in Linux auf diesem PC läuft. Was genau, sagt Windows nicht."""
OTHERS = "Übriges"  # kein Text: So nennt es die Messung.
WINDOWS = "Windows"
"""Was sich keinem laufenden Prozess zuordnen lässt."""
MORE = "Weitere Programme"  # kein Text: ebenso.
PROGRAMS_OF_OTHERS = 8


@dataclass(frozen=True, slots=True)
class Load:
    """CPU und GPU in Prozent des ganzen Rechners, Speicher in Bytes."""

    cpu: float = 0.0
    ram: float = 0.0
    gpu: float = 0.0
    vram: float = 0.0


@dataclass(frozen=True, slots=True)
class Program:
    name: str
    count: int
    """Wie viele Prozesse; 0 bei „Windows“, denn dazu gehört keiner."""
    load: Load


@dataclass(frozen=True, slots=True)
class Row:
    name: str
    owner: Owner | None
    """`None` bei „WSL“ und „Übriges“."""
    programs: tuple[Program, ...]
    """Was am meisten braucht, steht vorn."""

    @property
    def load(self) -> Load:
        return _sum(program.load for program in self.programs)


@dataclass(frozen=True, slots=True)
class Usage:
    machine: Load
    memory: Memory
    rows: tuple[Row, ...]
    """Erst die Sitzungen, je Kennung eine Zeile, dann „WSL“, zuletzt immer „Übriges“."""


def measure(
    snapshots: Sequence[Snapshot], roots: Mapping[int, Owner], known: Mapping[str, Owner]
) -> Usage:
    """CPU und GPU im Mittel über alle Aufnahmen, Speicher aus der letzten.

    `roots` nennt zur Nummer eines Prozesses seine Sitzung, `known` zu einer geerbten Kennung.
    """
    after = snapshots[-1]
    known = {**known, **{owner.session: owner for owner in roots.values()}}
    # Nach Kennung, nicht nach Prozess: Dieselbe Sitzung kann in zwei Terminals offen sein.
    sessions: dict[str, tuple[Owner, list[Process]]] = {
        owner.session: (owner, []) for owner in roots.values()
    }
    wsl: list[Process] = []
    others: list[Process] = []
    for process in after.processes.values():
        owner = owner_of(process, after.processes, roots, known)
        if is_wsl(process.name):
            wsl.append(process)
        elif owner is None:
            others.append(process)
        else:
            sessions.setdefault(owner.session, (owner, []))[1].append(process)

    busiest_engine, shares = _gpu(snapshots)

    def row(name: str, owner: Owner | None, members: Iterable[Process]) -> Row:
        found: defaultdict[str, list[Load]] = defaultdict(list)
        for process in members:
            found[program(process.name)].append(
                Load(
                    cpu=_cpu(process, snapshots[0], after),
                    ram=process.ram,
                    gpu=shares.get(process.pid, 0.0),
                    vram=after.gpu.get(process.pid, Gpu()).memory,
                )
            )
        programs = (Program(label, len(loads), _sum(loads)) for label, loads in found.items())
        return Row(name, owner, tuple(sorted(programs, key=weight, reverse=True)))

    def weight(program: Program) -> float:
        """Der größte Anteil am Rechner. Ohne RAM fehlte bei vollem Speicher, wer ihn füllt."""
        load = program.load
        return max(load.cpu, load.gpu, 100.0 * load.ram / after.memory.ram_total)

    rows = [row(owner.name, owner, members) for owner, members in sessions.values()]
    if wsl:
        rows.append(row(WSL, None, wsl))
    rest = row(OTHERS, None, others)
    vram = after.memory.vram_used
    measured = Load(
        cpu=_busy(snapshots[0], after),
        ram=after.memory.ram_used,
        gpu=busiest_engine,
        vram=_sum(each.load for each in (*rows, rest)).vram if vram is None else vram,
    )
    return _balanced(measured, rows, rest, after.memory)


def _balanced(measured: Load, rows: Iterable[Row], rest: Row, memory: Memory) -> Usage:
    """Gemessen ist der Rechner im Ganzen. Was daran fehlt oder zu viel ist, trägt „Übriges“."""
    claimed = _sum(row.load for row in rows)
    capacity = Load(100.0, memory.ram_total, 100.0, memory.vram_total)
    machine = _each(min, capacity, _each(max, measured, claimed))
    left = _each(_beyond, machine, claimed)
    programs = [
        *_shortened(_fitted(rest, left, rest.load).programs),
        Program(WINDOWS, 0, _each(_beyond, left, rest.load)),
    ]
    return Usage(
        machine,
        memory,
        (*(_fitted(row, machine, claimed) for row in rows), Row(OTHERS, None, tuple(programs))),
    )


def _fitted(row: Row, limit: Load, claimed: Load) -> Row:
    """Kürzt im selben Verhältnis, wenn alle zusammen mehr beanspruchen, als da ist."""
    factor = _each(lambda most, wanted: most / wanted if wanted > most else 1.0, limit, claimed)
    programs = (
        Program(each.name, each.count, _each(lambda value, part: value * part, each.load, factor))
        for each in row.programs
    )
    return Row(row.name, row.owner, tuple(programs))


def _shortened(programs: Sequence[Program]) -> Iterable[Program]:
    """Auf einem PC laufen Hunderte Programme, die mit keiner Sitzung zu tun haben."""
    yield from programs[:PROGRAMS_OF_OTHERS]
    if more := programs[PROGRAMS_OF_OTHERS:]:
        yield Program(MORE, sum(each.count for each in more), _sum(each.load for each in more))


def _each(rule: Callable[[float, float], float], one: Load, other: Load) -> Load:
    return Load(
        rule(one.cpu, other.cpu),
        rule(one.ram, other.ram),
        rule(one.gpu, other.gpu),
        rule(one.vram, other.vram),
    )


def _beyond(whole: float, part: float) -> float:
    return max(0.0, whole - part)


def _sum(loads: Iterable[Load]) -> Load:
    rows = tuple(loads)
    return Load(
        sum(row.cpu for row in rows),
        sum(row.ram for row in rows),
        sum(row.gpu for row in rows),
        sum(row.vram for row in rows),
    )


def _cpu(process: Process, before: Snapshot, after: Snapshot) -> float:
    span = (after.taken - before.taken) * after.cores
    if span <= 0:
        return 0.0
    old = _same(process, before)
    used = process.cpu_time - (old.cpu_time if old else 0)
    return max(0.0, min(100.0, 100.0 * used / span))


def _busy(before: Snapshot, after: Snapshot) -> float:
    """Alles, was nicht Leerlauf war, auch die Zeit von inzwischen beendeten Prozessen."""
    span = (after.taken - before.taken) * after.cores
    if span <= 0:
        return 0.0
    return max(0.0, min(100.0, 100.0 - 100.0 * (after.idle_time - before.idle_time) / span))


def _gpu(snapshots: Sequence[Snapshot]) -> tuple[float, dict[int, float]]:
    """Auslastung der Karte und der Anteil jedes Prozesses daran.

    Wie im Task-Manager gilt die am stärksten belegte Einheit. Deren Prozente lassen sich nicht auf
    Prozesse verteilen, die eine andere benutzen. Also teilt sich die Auslastung nach dem auf, was
    jeder auf allen Einheiten zusammen braucht.
    """
    readings = snapshots[1:]  # Die erste Aufnahme erzählt von der Zeit davor.
    engines: Counter[str] = Counter()
    used: defaultdict[int, float] = defaultdict(float)
    for reading in readings:
        for pid, gpu in reading.gpu.items():
            engines.update(gpu.engines)
            process = snapshots[-1].processes.get(pid)
            if process is not None and _same(process, reading):
                used[pid] += sum(gpu.engines.values())
    everything = sum(engines.values())
    if everything <= 0:
        return 0.0, {}
    busiest = min(100.0, max(engines.values()) / len(readings))
    return busiest, {pid: busiest * value / everything for pid, value in used.items()}


def _same(process: Process, snapshot: Snapshot) -> Process | None:
    """Derselbe Prozess in einer anderen Aufnahme; eine neu vergebene Nummer ist ein anderer."""
    found = snapshot.processes.get(process.pid)
    return found if found is not None and found.started == process.started else None
