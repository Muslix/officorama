"""Wie ein Büro seine Mediathek ordnet: Gruppen aus Ordnernamen, dazu, was der Nutzer änderte."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import PurePosixPath

from officorama.mediathek.domain.media import identifier, is_absolute, is_below

LONGEST_NAME = 80
MOST_ADDED = 20

_CONTAINERS = frozenset(
    """art asset assets content data docs game gfx graphics image images img media medien public
    res source sources sprite sprites src static texture textures""".split()  # noqa: SIM905 (so bleibt es eine lesbare Liste)
)
"""Solche Ordner halten nur andere zusammen. Als Name einer Gruppe sagen sie nichts."""


@dataclass(frozen=True, slots=True)
class Order:
    """Jeder Ordner so geschrieben wie `File.path`."""

    hidden: tuple[str, ...] = ()
    names: Mapping[str, str] = field(default_factory=dict[str, str])
    """Je Ordner, wie der Nutzer ihn nennt."""
    added: tuple[str, ...] = ()
    """Weitere Ordner, auch solche, die Git nicht kennt oder die außerhalb des Projekts liegen."""
    settled: tuple[str, ...] = ()
    """Befunde vom Aufräumen, die für den Nutzer in Ordnung sind, siehe `Finding.key`."""

    def settle(self, key: str) -> Order:
        return replace(self, settled=(*(each for each in self.settled if each != key), key))

    def unsettle(self, key: str) -> Order:
        return replace(self, settled=tuple(each for each in self.settled if each != key))

    def hides(self, folder: str) -> bool:
        """Ausgeblendet ist eine Gruppe, nicht alles darunter: Mit den losen Bildern in `assets`
        verschwindet `assets/units` nicht."""
        if not self.hidden:
            return False
        home = group_of(folder, self).folder
        return any(_same(home, each) for each in self.hidden)

    def hide(self, folder: str) -> Order:
        return replace(self, hidden=(*self._others(self.hidden, folder), folder))

    def show(self, folder: str) -> Order:
        return replace(self, hidden=self._others(self.hidden, folder))

    def rename(self, folder: str, name: str) -> Order:
        """Ohne Namen gilt wieder der des Ordners."""
        names = {each: known for each, known in self.names.items() if not _same(each, folder)}
        return replace(self, names=names | ({folder: name} if name else {}))

    def add(self, folder: str) -> Order:
        """Wer einen ausgeblendeten Ordner dazunimmt, will ihn sehen."""
        shown = self.show(folder)
        return replace(shown, added=(*self._others(self.added, folder), folder))

    def remove(self, folder: str) -> Order:
        """Nur aus der Liste. Dem Ordner selbst geschieht nichts."""
        left = replace(self, added=self._others(self.added, folder))
        return left.show(folder).rename(folder, "")

    @staticmethod
    def _others(folders: Iterable[str], folder: str) -> tuple[str, ...]:
        return tuple(each for each in folders if not _same(each, folder))


@dataclass(frozen=True, slots=True)
class Group:
    folder: str
    name: str
    """Leer ganz oben im Projekt, solange der Nutzer sie nicht benennt."""
    added: bool = False
    """Der Nutzer hat diesen Ordner dazugenommen."""

    @property
    def id(self) -> str:
        return identifier(f"gruppe:{self.folder}")


def group_of(folder: str, order: Order) -> Group:
    """Die Gruppe für alles in `folder`: der erste Ordner, dessen Name etwas sagt. Hat der Nutzer
    weiter unten einen benannt, dazugenommen oder ausgeblendet, ist der eine eigene."""
    chosen = (*order.names, *order.added, *order.hidden)
    chosen = [each for each in chosen if is_below(folder, each)]
    home = max((_telling(folder), *chosen), key=len)
    return group_at(home, order)


def group_at(folder: str, order: Order) -> Group:
    name = next((name for each, name in order.names.items() if _same(each, folder)), None)
    added = any(_same(each, folder) for each in order.added)
    return Group(folder, name or PurePosixPath(folder).name, added)


def _telling(folder: str) -> str:
    if is_absolute(folder):
        return ""  # Dort gilt der Ordner, den der Nutzer dazunahm.
    parts = folder.split("/")
    for depth, part in enumerate(parts, start=1):
        if part.casefold() not in _CONTAINERS:
            return "/".join(parts[:depth])
    return folder


def _same(one: str, other: str) -> bool:
    return one.casefold() == other.casefold()
