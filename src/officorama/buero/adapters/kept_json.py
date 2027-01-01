"""Speichern, ohne zu verlieren, was hier niemand versteht.

Verglichen werden drei Fassungen: was in der Datei steht (`raw`), was dieses Officorama davon
verstand (`old`) und was jetzt gelten soll (`new`). Umgeschrieben wird nur der Unterschied zwischen
den letzten beiden. Ein Feld, ein Eintrag oder ein Wert aus einem neueren Officorama steht danach
noch so da wie zuvor, auch mitten in einer Wahl, die der Nutzer gerade ändert.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import cast


@dataclass(frozen=True, slots=True)
class Leaf:
    """Ein Wert, der nur als Ganzes gilt."""


@dataclass(frozen=True, slots=True)
class Record:
    fields: Mapping[str, Shape]
    """Was dieses Officorama darin kennt."""


@dataclass(frozen=True, slots=True)
class Map:
    """Je Schlüssel des Nutzers, etwa je Rolle, ein Eintrag."""

    each: Shape
    written: Callable[[str], str] = str
    """Wie das Büro einen Schlüssel schreibt."""


@dataclass(frozen=True, slots=True)
class Names:
    """Eine Liste von Texten, jeder höchstens einmal."""

    written: Callable[[str], str] = str


@dataclass(frozen=True, slots=True)
class Rows:
    each: Shape
    name: str
    """In diesem Feld steht, wie ein Eintrag heißt."""
    read: Callable[[object], object]
    """Ein Eintrag, wie das Büro ihn selbst schriebe; `None`, wenn es ihn nicht versteht."""


type Shape = Leaf | Record | Map | Names | Rows


def merged(shape: Shape, raw: object, old: object, new: object) -> object:
    """`None` heißt überall: Das steht nicht da."""
    if old == new:
        return raw
    match shape:
        case Leaf():
            return new
        case Record():
            return _record(shape, _dict(raw), _dict(old), _dict(new)) or None
        case Map():
            return _map(shape, _dict(raw), _dict(old), _dict(new)) or None
        case Names():
            return _names(shape, _list(raw), _list(old), _list(new)) or None
        case _:
            return _rows(shape, _list(raw), _list(old), _list(new)) or None


def renewed(shape: Shape, raw: object, old: object, new: object) -> object:
    """Wie `merged`, nur strenger: Auch was hier zu verstehen ist und bisher bloß nicht zählte,
    verschwindet, wenn es nicht in `new` steht. Was niemand versteht, bleibt."""
    match shape:
        case Leaf():
            return new
        case Record():
            before, was, now = _dict(raw), _dict(old), _dict(new)
            unknown = {key: value for key, value in before.items() if key not in shape.fields}
            known = {
                key: renewed(field, before.get(key), was.get(key), now.get(key))
                for key, field in shape.fields.items()
            }
            return unknown | {key: value for key, value in known.items() if value is not None}
        case Names():
            return _names(shape, _list(raw), _list(old), _list(new), strict=True) or None
        case Rows():
            return _rows(shape, _list(raw), _list(old), _list(new), strict=True) or None
        case _:
            return merged(shape, raw, old, new)


def _dict(value: object) -> dict[str, object]:
    return cast("dict[str, object]", value) if isinstance(value, dict) else {}


def _list(value: object) -> list[object]:
    return cast("list[object]", value) if isinstance(value, list) else []


def _record(
    shape: Record, raw: dict[str, object], old: dict[str, object], new: dict[str, object]
) -> dict[str, object]:
    kept = dict(raw)
    for key, field in shape.fields.items():
        value = merged(field, raw.get(key), old.get(key), new.get(key))
        if value is not None:
            kept[key] = value
        elif new.get(key) != old.get(key):
            kept.pop(key, None)
    return kept


def _map(
    shape: Map, raw: dict[str, object], old: dict[str, object], new: dict[str, object]
) -> dict[str, object]:
    kept: dict[str, object] = {}
    missing = dict(new)
    for key, value in raw.items():
        name = shape.written(key)
        if name in old and old[name] == new.get(name):
            kept[key] = value
            missing.pop(name, None)
        elif name in missing:
            kept[key] = merged(shape.each, value, old.get(name), missing.pop(name))
        elif name not in old and name not in new:
            kept[key] = value
    return kept | missing


def _names(
    shape: Names, raw: list[object], old: list[object], new: list[object], *, strict: bool = False
) -> list[object]:
    spelled: dict[object, object] = {}
    rest: list[object] = []
    for row in raw:
        name = shape.written(row) if isinstance(row, str) else None
        if name in new:
            spelled.setdefault(name, row)
        elif name is None or (name not in old and not strict):
            rest.append(row)
    return [spelled.get(name, name) for name in new] + rest


def _rows(
    shape: Rows, raw: list[object], old: list[object], new: list[object], *, strict: bool = False
) -> list[object]:
    """Was niemand versteht, bleibt hinter dem Eintrag, hinter dem es stand: Auf die Reihenfolge
    kommt es an, das erste feste Team etwa ist das Standardteam."""

    def called(row: object) -> str:
        return str(_dict(row).get(shape.name)).casefold()

    known: list[object] = []
    first: list[object] = []
    behind: list[list[object]] = []
    spare: list[object] = []
    for row in raw:
        plain = shape.read(row)
        if plain is None:
            (behind[-1] if behind else first).append(row)
        elif len(known) < len(old) and plain == old[len(known)]:
            known.append(row)
            behind.append([])
        else:  # Zu verstehen, zählt aber nicht: doppelt, oder es sind zu viele.
            spare.append(row)
    before, now = [called(row) for row in old], [called(row) for row in new]
    left = list(range(len(known)))
    kept = first
    for place, row in enumerate(new):
        source = next((each for each in left if before[each] == now[place]), None)
        if source is None and place in left and len(old) == len(new) and before[place] not in now:
            source = place  # Umbenannt.
        if source is None:
            kept.append(row)
            continue
        left.remove(source)
        kept += [merged(shape.each, known[source], old[source], row), *behind[source]]
    for source in left:
        kept += behind[source]
    if strict:
        return kept
    # Ein Doppel von etwas, das der Nutzer ändert oder löscht, träte sonst an dessen Stelle.
    touched = {called(row) for row in old if row not in new}
    return kept + [row for row in spare if called(shape.read(row)) not in touched]
