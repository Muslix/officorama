"""Aufnahmen aller Prozesse, und welcher Prozess zu welcher Sitzung gehört.

Alles hier ist reine Rechnung ohne Zugriff auf das System.
"""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field

MAX_DEPTH = 64
ENDED = " (beendet)"
"""Steht hinter dem Namen einer beendeten Sitzung, von der noch etwas läuft."""


def unknown(session: str) -> str:
    return f"Unbekannte Session {session[:8]}"  # kein Text: So nennt sie die Messung.


@dataclass(frozen=True, slots=True)
class Process:
    pid: int
    parent_pid: int
    name: str
    started: int
    """FILETIME (100 ns seit 1601), so wie Windows und die Sitzungsliste sie liefern."""
    cpu_time: int
    ram: int
    session_hint: str | None = None
    """`CLAUDE_CODE_SESSION_ID` aus der Umgebung des Prozesses, geerbt von der Sitzung."""


@dataclass(frozen=True, slots=True)
class Gpu:
    """Last einer Karte durch einen Prozess: Prozent je Einheit (`engine_of`) und Bytes."""

    engines: Mapping[str, float] = field(default_factory=dict[str, float])
    memory: int = 0


@dataclass(frozen=True, slots=True)
class Memory:
    """Speicher des ganzen Rechners in Bytes."""

    ram_used: int
    ram_total: int
    vram_used: int | None
    """`None`, wenn Windows nur die Werte je Prozess kennt."""
    vram_total: int
    """0 heißt: keine Karte mit eigenem Speicher."""


@dataclass(frozen=True, slots=True)
class Snapshot:
    taken: int
    """100 ns, nur für Abstände. Zeit, in der der PC schläft, zählt nicht."""
    cores: int
    idle_time: int
    """Wie lange alle Kerne zusammen bisher nichts zu tun hatten, in 100 ns."""
    processes: Mapping[int, Process]
    gpu: Mapping[int, Gpu]
    """Auslastung im Mittel seit der vorigen Aufnahme."""
    memory: Memory


@dataclass(frozen=True, slots=True)
class Owner:
    """Die Sitzung, für die ein Prozess arbeitet."""

    session: str
    name: str
    folder: str


def owner_of(
    process: Process,
    processes: Mapping[int, Process],
    roots: Mapping[int, Owner],
    known: Mapping[str, Owner],
) -> Owner | None:
    """Erst der Prozessbaum, dann die geerbte Umgebungsvariable.

    Der Baum zuerst, weil die Variable nach `/clear` oder `--resume` noch die alte Kennung trägt.
    Die Variable danach, weil Git Bash Zwischenprozesse beendet und Kinder dann ihren Elternteil
    verlieren (so am 28.12.2026 bei Godot gemessen).
    """
    if process.pid in roots:
        return roots[process.pid]
    for each in ancestors(process, processes):
        if each.pid in roots:
            return roots[each.pid]
    hint = process.session_hint
    if not hint:
        return None
    return known.get(hint) or Owner(hint, unknown(hint), "")


def ancestors(process: Process, processes: Mapping[int, Process]) -> Iterator[Process]:
    """Wer ihn gestartet hat, wer den gestartet hat, und so weiter."""
    current = _parent(process, processes)
    for _ in range(MAX_DEPTH):
        if current is None:
            return
        yield current
        current = _parent(current, processes)


def _parent(process: Process, processes: Mapping[int, Process]) -> Process | None:
    parent = processes.get(process.parent_pid)
    # Windows vergibt Nummern neu: Ein „Elternteil“, der jünger ist als sein Kind, ist ein Fremder.
    if parent is None or parent.pid == process.pid or parent.started > process.started:
        return None
    return parent
