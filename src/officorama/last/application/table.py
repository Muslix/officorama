"""Eine Messung als Text, zum Nachprüfen neben dem Task-Manager."""

from officorama.last.application.meter import Measurement
from officorama.last.domain.godot import PLACES, Godot, Queue, seated
from officorama.last.domain.processes import ENDED, Memory, Owner, unknown
from officorama.last.domain.programs import HELPERS, NAMELESS
from officorama.last.domain.usage import MORE, OTHERS, Load, Row
from officorama.shared.language import Say, Sentence, Value, in_words, sentence

MIB = 1024 * 1024
PROGRAMS_SHOWN = 4

_QUEUES = {
    Queue.ONE: sentence("load.waits_for_one"),
    Queue.BOTH: sentence("load.waits_for_both"),
}
_OWN_NAMES = {
    HELPERS: sentence("load.helpers"),
    NAMELESS: sentence("load.nameless"),
    OTHERS: sentence("load.others"),
    MORE: sentence("load.more_programs"),
}
"""So nennt die Messung selbst etwas. Alles andere heißt, wie Menschen es nannten."""


def table(measurement: Measurement, say: Say) -> str:
    return _Table(say).of(measurement)


class _Table:
    def __init__(self, say: Say) -> None:
        self._say = say

    def of(self, measurement: Measurement) -> str:
        usage = measurement.usage
        sessions = [row for row in usage.rows if row.owner is not None]
        sessions.sort(key=lambda row: row.load.cpu, reverse=True)
        others = [row for row in usage.rows if row.owner is None]
        session, programs = self._words("load.session"), self._words("load.programs")
        head = f"{'CPU %':>8}{'RAM MB':>9}{'GPU %':>8}{'VRAM MB':>9}"
        return "\n".join(
            [
                f"{session:<36}{head}  {programs}",
                *(
                    _line(self._called(row), row.load, self._programs(row))
                    for row in (*sessions, *others)
                ),
                _line(self._words("load.machine"), usage.machine, self._sizes(usage.memory)),
                self._godot(measurement.godot),
            ]
        )

    def _words(self, key: str, **values: Value) -> str:
        return self._say(sentence(key, **values))

    def _called(self, row: Row) -> str:
        name = _name_of(row.owner) if row.owner else _OWN_NAMES.get(row.name, row.name)
        return in_words(name, self._say)

    def _programs(self, row: Row) -> str:
        shown = (program.name for program in row.programs[:PROGRAMS_SHOWN])
        return ", ".join(in_words(_OWN_NAMES.get(name, name), self._say) for name in shown)

    def _sizes(self, memory: Memory) -> str:
        # Ohne Tausenderpunkte, wie die Spalten daneben.
        ram, vram = str(memory.ram_total // MIB), str(memory.vram_total // MIB)
        return self._words("load.sizes", ram=ram, vram=vram)

    def _godot(self, godot: Godot) -> str:
        owners = dict(godot.running)
        parts: list[str] = []
        for number, run in enumerate(seated((None,) * PLACES, owners), 1):
            owner = owners[run] if run else None
            if run is None:
                taken = sentence("load.free")
            else:
                taken = _name_of(owner) if owner else sentence("load.no_session")
            parts.append(f"{number} {in_words(taken, self._say)}")
        if godot.queue:
            parts.append(self._say(_QUEUES[godot.queue]))
        return self._words("load.godot_places", places=", ".join(parts))


def _line(name: str, load: Load, remark: str) -> str:
    memory = f"{load.ram // MIB:>9.0f}{load.gpu:>8.1f}{load.vram // MIB:>9.0f}"
    return f"{name[:35]:<36}{load.cpu:>8.1f}{memory}  {remark}"


def _name_of(owner: Owner) -> str | Sentence:
    if owner.name == unknown(owner.session):
        return sentence("command.unknown_session", id=owner.session[:8])
    if owner.name.endswith(ENDED):
        return sentence("load.ended", name=owner.name.removesuffix(ENDED))
    return owner.name
