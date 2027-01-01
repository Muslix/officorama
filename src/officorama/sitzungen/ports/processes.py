from typing import Protocol


class Processes(Protocol):
    def started(self, pid: int) -> int | None:
        """Startzeit als FILETIME; `None`, wenn kein Prozess mit dieser Nummer lebt."""
        ...
