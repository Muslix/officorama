"""Wie der Nutzer die Mediathek eines Büros geordnet hat, in `einstellungen.json`."""

from typing import cast

from officorama.buero.adapters.kept_json import Leaf, Map, Names, Record
from officorama.mediathek.domain.order import LONGEST_NAME, MOST_ADDED, Order


def media_as_json(order: Order) -> dict[str, object]:
    lists: dict[str, object] = {
        "ausgeblendet": list(order.hidden),
        "namen": dict(order.names),
        "dazu": list(order.added),
        "in_ordnung": list(order.settled),
    }
    chosen = {key: value for key, value in lists.items() if value}
    return {"mediathek": chosen} if chosen else {}


def media_from(raw: object) -> Order:
    """Was nicht zu verstehen ist, zählt nicht. Von Hand darf auch `\\` statt `/` dastehen."""
    if not isinstance(raw, dict):
        return Order()
    chosen = cast("dict[str, object]", raw)
    names = chosen.get("namen")
    rows = cast("dict[str, object]", names) if isinstance(names, dict) else {}
    return Order(
        hidden=_folders(chosen.get("ausgeblendet")),
        names={
            _written(folder): name[:LONGEST_NAME]
            for folder, name in rows.items()
            if isinstance(name, str) and name
        },
        # Ganz oben ist das Projekt selbst, das ist schon da.
        added=tuple(folder for folder in _folders(chosen.get("dazu")) if folder)[:MOST_ADDED],
        settled=_texts(chosen.get("in_ordnung")),
    )


def _folders(raw: object) -> tuple[str, ...]:
    return tuple(dict.fromkeys(_written(row) for row in _texts(raw)))


def _texts(raw: object) -> tuple[str, ...]:
    rows = cast("list[object]", raw) if isinstance(raw, list) else []
    return tuple(dict.fromkeys(row for row in rows if isinstance(row, str)))


def _written(folder: str) -> str:
    path = folder.replace("\\", "/")
    bare = path.rstrip("/")
    return f"{bare}/" if bare.endswith(":") else bare  # `E:` hieße: wo man dort gerade steht.


MEDIA = Record(
    {
        "ausgeblendet": Names(_written),
        "namen": Map(Leaf(), _written),
        "dazu": Names(_written),
        "in_ordnung": Names(),
    }
)
