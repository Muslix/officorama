"""Die angehängten Ordner: eröffnen, umbenennen, schließen, und welcher Ordner zu welchem Büro
gehört (docs/spec.md, Abschnitte 3 und 10)."""

from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import replace
from functools import lru_cache
from pathlib import PureWindowsPath

from officorama.buero.domain.offers import own_name
from officorama.buero.domain.outfits import Outfit, without
from officorama.buero.domain.readings import Office, Offices, WallColour
from officorama.buero.domain.roles import known_role
from officorama.shared.language import Language, SpokenError, sentence
from officorama.shared.office import office_id
from officorama.steuerung.domain.models import ModelChoice

# In dieser Reihenfolge vergeben: Die ersten Büros sollen sich am deutlichsten unterscheiden.
WALLS = (
    WallColour.SAGE,
    WallColour.CLAY,
    WallColour.SKY,
    WallColour.HEATHER,
    WallColour.SAND,
    WallColour.SLATE,
)
_WSL = ("\\\\wsl$\\", "\\\\wsl.localhost\\")


class UnknownOfficeError(Exception):
    """Dieses Büro ist nicht angehängt."""


class NoFolderError(Exception):
    """Der Ordner des Büros ist gerade nicht da."""


class FolderRefusedError(SpokenError):
    """Aus diesem Ordner wird kein Büro. Der Satz steht so in der Oberfläche."""


def name_of(folder: str) -> str:
    """Wie ein Büro heißt, bis der Nutzer ihm einen Namen gibt."""
    return PureWindowsPath(folder).name or folder


def folder_from(text: str) -> str:
    """Ein eingefügter Pfad. „Als Pfad kopieren“ im Explorer setzt Anführungszeichen darum."""
    folder = text.strip().strip('"').strip()
    if str(PureWindowsPath(folder)).casefold().startswith(_WSL):
        raise FolderRefusedError(sentence("offices.wsl"))
    return folder


def opened(offices: Offices, office: Office) -> tuple[Offices, Office]:
    """Hängt `office` an, mit einer eigenen Wandfarbe. Ist der Ordner schon da, bleibt alles."""
    for known in offices:
        if office_id(known.folder) == office_id(office.folder):
            return offices, known
    new = replace(office, wall=free_wall(known.wall for known in offices))
    return (*offices, new), new


def renamed(offices: Offices, identifier: str, name: str) -> Offices:
    """Ohne Namen gilt wieder der des Ordners."""
    return changed(
        offices, identifier, lambda office: replace(office, name=name or name_of(office.folder))
    )


def with_model(offices: Offices, identifier: str, role: str | None, choice: ModelChoice) -> Offices:
    """Ohne Rolle für alle in diesem Büro."""
    whom = known_role(role) if role else None

    return changed(
        offices,
        identifier,
        lambda office: replace(office, models=office.models.chosen(whom, choice)),
    )


def changed(offices: Offices, identifier: str, change: Callable[[Office], Office]) -> Offices:
    _known(offices, identifier)
    return tuple(change(office) if office.id == identifier else office for office in offices)


def with_outfit(offices: Offices, identifier: str, role: str, outfit: Outfit | None) -> Offices:
    """`None`: wieder ein neutraler Tisch. Die Rolle heißt wie beim Dazunehmen: „die Ideen“ sind
    die Ideen."""
    whom = own_name(role) or known_role(role)

    def choose(office: Office) -> Office:
        outfits = {**without(office.outfits, whom), **({whom: outfit} if outfit else {})}
        return replace(office, outfits=outfits)

    return changed(offices, identifier, choose)


def with_copy(offices: Offices, identifier: str, wanted: bool) -> Offices:
    _known(offices, identifier)
    return tuple(
        replace(office, copy=wanted) if office.id == identifier else office for office in offices
    )


def copy_wanted(offices: Offices, identifier: str) -> bool | None:
    """`None`, wenn es das Büro nicht gibt."""
    return next((office.copy for office in offices if office.id == identifier), None)


def closed(offices: Offices, identifier: str) -> Offices:
    _known(offices, identifier)
    return tuple(office for office in offices if office.id != identifier)


def free_wall(used: Iterable[WallColour]) -> WallColour:
    """Die erste Farbe, die noch keiner hat; haben alle eine, die seltenste."""
    count = Counter(used)
    return min(WALLS, key=lambda wall: count[wall])


def spoken_in(offices: Offices, identifier: str) -> Language:
    """In dieser Sprache schreibt das Büro an seine Sitzungen (ADR 0061)."""
    here = (office.language for office in offices if office.id == identifier)
    return next(here, Language.GERMAN)


def _known(offices: Offices, identifier: str) -> None:
    if all(office.id != identifier for office in offices):
        raise UnknownOfficeError


def office_of(folder: str, offices: Offices) -> Office | None:
    """Der angehängte Ordner selbst oder einer darüber; liegen mehrere darüber, der nächste."""
    return nearest(folder, offices, lambda office: office.folder)


def nearest[T](folder: str, places: Iterable[T], home: Callable[[T], str]) -> T | None:
    depths = ((_depth_above(folder, home(place)), place) for place in places)
    above = [(depth, place) for depth, place in depths if depth is not None]
    return max(above, key=lambda each: each[0])[1] if above else None


@lru_cache(maxsize=4096)
def _depth_above(folder: str, place: str) -> int | None:
    """Wie viele Teile der Pfad `place` hat; `None`, wenn `folder` nicht darin liegt.

    `PureWindowsPath` vergleicht wie Windows: `e:\\` und `E:/` sind dasselbe, „Hafen 2“ liegt
    nicht in „Hafen“. Gemerkt, weil jeder Stand dieselben paar Ordner für jede Person vergleicht.
    """
    above = PureWindowsPath(place)
    return len(above.parts) if PureWindowsPath(folder).is_relative_to(above) else None
