"""Was an bleibt als Listen je Art, in `einstellungen.json` und zwischen Server und Seite gleich."""

from collections.abc import Iterable
from typing import cast

from officorama.buero.adapters.kept_json import Names, Record
from officorama.steuerung.domain.slim import Extra, Kind

EXTRAS = Record({kind.value: Names() for kind in Kind})


def extras_as_json(extras: Iterable[Extra]) -> dict[str, list[str]]:
    lists: dict[str, list[str]] = {}
    for each in sorted(extras):
        lists.setdefault(each.kind.value, []).append(each.name)
    return lists


def extras_from(raw: object) -> frozenset[Extra]:
    """Was nicht zu verstehen ist, zählt nicht."""
    lists = cast("dict[str, object]", raw) if isinstance(raw, dict) else {}
    rows = ((kind, lists.get(kind.value)) for kind in Kind)
    return frozenset(
        Extra(kind, name)
        for kind, names in rows
        if isinstance(names, list)
        for name in cast("list[object]", names)
        if isinstance(name, str)
    )
