"""Was schiefging, ohne ein Wort aus Gesprächen: Art des Fehlers und Stellen im Programm.

Die Meldung eines Fehlers steht nicht dabei. Sie kann zitieren, was gerade gelesen wurde, etwa bei
`JSON.parse`. Ganz steht sie nur in `programm.log`.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from officorama.shared.language import Sentence

UNKNOWN_KIND = "Error"
MOST_PLACES = 12
"""So viele Stellen genügen, die innerste zuletzt."""
_KIND = re.compile(r"[A-Za-z_][A-Za-z0-9_.]{0,59}")
_IN_PAGE = re.compile(r"/static/((?:[a-z0-9_-]+/)*[a-z0-9_-]+\.mjs:\d{1,6}(?::\d{1,6})?)", re.I)


@dataclass(frozen=True, slots=True)
class Fault:
    """Ein Fehler, so wie er weitergegeben werden darf."""

    kind: str = ""
    """Name der Klasse, etwa `KeyError`; leer, wenn es keine Ausnahme war."""
    places: tuple[str, ...] = ()
    """Datei und Zeile im Programm, die innerste zuletzt."""


@dataclass(frozen=True, slots=True)
class Trouble:
    said: Sentence
    fault: Fault
    last: datetime
    count: int = 1
    """So oft geschah genau dasselbe."""


@dataclass(frozen=True, slots=True)
class Crash:
    """Das vorige Mal endete das Büro nicht von selbst."""

    began: datetime
    """Wann es damals startete."""
    at: datetime | None = None
    """`None`, wenn es niemand mehr aufschreiben konnte."""
    fault: Fault = Fault()

    @property
    def moment(self) -> datetime:
        return self.at or self.began


def fault_in_page(kind: str, stack: str) -> Fault:
    """Was die Seite meldet, kommt aus dem Browser: Nur Name und eigene Stellen gelten."""
    # Der Browser nennt die innerste Stelle zuerst.
    places = tuple(dict.fromkeys(_IN_PAGE.findall(stack)))[:MOST_PLACES]
    return Fault(kind if _KIND.fullmatch(kind) else UNKNOWN_KIND, places[::-1])


def innermost(places: Iterable[str]) -> tuple[str, ...]:
    return tuple(places)[-MOST_PLACES:]
