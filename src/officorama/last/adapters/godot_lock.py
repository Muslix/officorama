"""Die Sperre um die Godot-Plätze besteht nur aus Ordnern. Angesehen wird sie, nie verändert."""

from pathlib import Path


class GodotLockFolder:
    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def gate(self) -> bool:
        return (self._folder / "tor").exists()

    def both(self) -> bool:
        return (self._folder / "beide").exists()
