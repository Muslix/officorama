"""Gibt an den Verlauf weiter, was im Stand steht: Zustände, Last, Nachrichten, Marken und neue
Runden."""

from collections.abc import Iterator, Sequence
from threading import Lock

from officorama.buero.domain import readings
from officorama.buero.domain.events import Event, Message
from officorama.buero.domain.marks import marks
from officorama.buero.domain.state import State
from officorama.buero.ports.sources import SourceError
from officorama.buero.ports.witness import Witness
from officorama.shared.language import Say
from officorama.verlauf.application.recorder import Recorder
from officorama.verlauf.application.rounds import RoundKeeper
from officorama.verlauf.domain.recording import (
    MACHINE,
    WHOLE,
    HistoryError,
    Load,
    LoadRow,
    Look,
    Mark,
    MarkKind,
    Present,
    Said,
)

LOAD = "Last"
"""So heißt die Quelle, aus der die Last kommt."""


class RecordedHistory(Witness):
    interval = 2.0

    def __init__(self, recorder: Recorder, rounds: RoundKeeper) -> None:
        self._recorder = recorder
        self._rounds = rounds
        self._lock = Lock()
        self._compactions: dict[str, int] = {}
        """Je Person beim letzten Blick."""

    def see(self, state: State, events: Sequence[Event], say: Say) -> None:
        folders = {each.office.id: each.office.folder for each in state.offices}
        said = [
            Said(each.at, folders[each.office], each.sender, each.recipient, each.text)
            for each in events
            if isinstance(each, Message) and each.office in folders
        ]
        with self._lock:
            try:
                noted = (*marks(state, events, say), *self._compacted(state))
                self._recorder.see(_look(state), said, noted)
                for each in state.offices:
                    if each.team and each.team.review:
                        self._rounds.see(each.office.folder, each.team.review.number, state.at)
            except HistoryError as error:
                raise SourceError(error.why) from error

    def flush(self) -> None:
        """Schreibt auch die angefangene Minute auf, damit man sie schon lesen kann."""
        with self._lock:
            try:
                self._recorder.flush()
            except HistoryError as error:
                raise SourceError(error.why) from error

    def close(self) -> None:
        self.flush()

    def _compacted(self, state: State) -> Iterator[Mark]:
        """Der Stand zählt nur. Eine Zusammenfassung dauert länger als ein Blick: Springt die Zahl
        weiter, war das Protokoll vorher nicht lesbar, und niemand weiß, wann es geschah."""
        for office in state.offices:
            for person in (member.person for member in office.members):
                if self._compactions.get(person.id) == person.compactions - 1:
                    key = f"{person.id} {state.at.isoformat()}"
                    text = str(person.compactions)
                    yield Mark(
                        state.at, office.office.folder, MarkKind.COMPACTION, key, person.id, text
                    )
                self._compactions[person.id] = person.compactions


def _look(state: State) -> Look:
    # Eine alte Messung noch einmal zu zählen, wäre erfunden.
    measured = any(source.name == LOAD and source.ok for source in state.sources)
    return Look(
        at=state.at,
        people=tuple(
            Present(
                member.person.id,
                office.office.folder,
                member.person.name,
                member.person.condition.value,
            )
            for office in state.offices
            for member in office.members
        ),
        loads=tuple(_loads(state)) if measured else (),
    )


def _loads(state: State) -> Iterator[LoadRow]:
    for office in state.offices:
        for member in office.members:
            if member.load:
                yield LoadRow(member.person.id, WHOLE, _load(member.load))
                for program in member.load.programs:
                    load = Load(program.cpu, program.ram_mb, program.gpu)
                    yield LoadRow(member.person.id, program.name, load)
    for row in state.other_loads:
        yield LoadRow(row.name, WHOLE, _load(row.load))
    if machine := state.machine:
        whole = Load(machine.cpu, machine.ram_mb, machine.gpu, machine.vram_mb)
        yield LoadRow(MACHINE, WHOLE, whole)


def _load(load: readings.Load) -> Load:
    return Load(load.cpu, load.ram_mb, load.gpu, load.vram_mb)
