"""Umgeschaltet wird nie, während eine Sitzung startet, und danach startet hier keine mehr."""

from typing import Protocol


class Door(Protocol):
    def shut(self) -> bool:
        """`False`, wenn gerade jemand startet. Dann bleibt sie offen."""
        ...

    def open(self) -> None: ...
