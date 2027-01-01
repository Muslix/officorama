"""Was ein festes Team voraussichtlich braucht, aus den gemessenen Werten der letzten Tage."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from officorama.verlauf.domain.recording import Footprint


@dataclass(frozen=True, slots=True)
class Needs:
    """Arbeitsspeicher in MB, im Schnitt."""

    roles: Mapping[str, float] = field(default_factory=dict[str, float])
    """Nur Rollen, die in diesen Tagen jemand hatte."""
    usual: float | None = None
    """Was eine Sitzung in diesem Büro sonst braucht; `None`, solange nichts gemessen ist."""


def needs_of(footprints: Iterable[Footprint], roles: Mapping[str, str | None]) -> Needs:
    """`roles` nennt je Person ihre Rolle. Wer länger da war, zählt mehr."""
    found: dict[str | None, list[Footprint]] = {}
    for each in footprints:
        found.setdefault(roles.get(each.person), []).append(each)
    everyone = [each for rows in found.values() for each in rows]
    return Needs(
        {role: _mean(rows) for role, rows in found.items() if role},
        _mean(everyone) if everyone else None,
    )


def _mean(rows: Iterable[Footprint]) -> float:
    rows = tuple(rows)
    return sum(each.ram_mb * each.seconds for each in rows) / sum(each.seconds for each in rows)
