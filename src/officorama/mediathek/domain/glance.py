"""Was man einem Regal im Vorbeigehen ansieht: wie viel darin steht und was neu ist."""

from collections import Counter
from dataclasses import dataclass

from officorama.mediathek.domain.bundles import Entry
from officorama.mediathek.domain.library import Library
from officorama.mediathek.domain.media import Kind

FRAMES = 3
_PICTURES = (Kind.IMAGE, Kind.SPRITE)


@dataclass(frozen=True, slots=True)
class Glance:
    pictures: int
    """Mit den Sprites. Gezählt sind Einträge, nicht Dateien."""
    sounds: int
    films: int
    newest: tuple[Entry, ...]
    """Die neuesten Bilder, das neueste zuerst."""


def glanced(library: Library) -> Glance:
    entries = library.entries.values()
    count = Counter(entry.kind for entry in entries)
    pictures = [entry for entry in entries if entry.kind in _PICTURES]
    newest = sorted(pictures, key=lambda entry: (-entry.changed_ns, entry.name))
    return Glance(
        sum(count[kind] for kind in _PICTURES),
        count[Kind.SOUND],
        count[Kind.FILM],
        tuple(newest[:FRAMES]),
    )
