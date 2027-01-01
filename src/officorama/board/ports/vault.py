"""Wo die Sicherungen liegen, und `board.db` als Ganzes."""

from collections.abc import Callable, Sequence
from typing import Protocol

from officorama.board.domain.backups import Backup, Health
from officorama.board.ports.store import Reader, Store


class Vault(Protocol):
    """Wirft `BoardError`, wenn etwas nicht geht, und dann ist nichts geschehen."""

    @property
    def folder(self) -> str:
        """Wo Sicherungen liegen sollen."""
        ...

    @property
    def elsewhere(self) -> bool:
        """Ob der Nutzer dafür einen eigenen Ordner gewählt hat."""
        ...

    def same_drive(self) -> bool:
        """Ob `board.db` und ihre Sicherungen auf demselben Laufwerk liegen."""
        ...

    def health(self) -> Health:
        """Liest die ganze Datei."""
        ...

    def begun(self) -> bool:
        """Ob es eine `board.db` gibt, ohne sie zu lesen."""
        ...

    def kept(self) -> Sequence[Backup]:
        """Alle, die neueste zuerst. Ist der gewählte Ordner nicht da, fehlen die darin."""
        ...

    def keep(self, backup: Backup) -> None:
        """Sichert den Stand von jetzt, auch während jemand schreibt, und sieht nach, ob sich die
        Sicherung öffnen lässt."""
        ...

    def drop(self, backup: Backup) -> None: ...

    def open(self, backup: Backup) -> Reader:
        """Zum Lesen. An der Sicherung ändert das nichts."""
        ...

    def put_back(self, backup: Backup, prepare: Callable[[Store], None] | None = None) -> None:
        """Macht sie zur neuen `board.db`. Eine beschädigte bleibt daneben liegen. `prepare` ändert
        vorher eine Abschrift von ihr: Gilt sie, gilt auch das, und sonst nichts davon."""
        ...
