"""Was in einem Projekt liegt: im echten Ordner oder in der Vorführung."""

from typing import Protocol


class Ground(Protocol):
    def names(self) -> tuple[str, ...] | None:
        """Was in den oberen zwei Ebenen liegt, ohne Verstecktes und Fremdes. Ordner enden mit `/`.

        In großen Ordnern nur ein Teil davon. `None`, wenn sich der Ordner nicht lesen lässt.
        """
        ...
