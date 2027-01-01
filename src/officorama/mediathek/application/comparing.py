"""Vorher und nachher: frühere Fassungen eines Eintrags und neuere aus offenen Branches.

Die Seite nennt einen Commit und eine Kennung. Heraus geht nur, was ihr vorher angeboten wurde.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from threading import Lock

from officorama.mediathek.application.browsing import Browsing
from officorama.mediathek.domain.bundles import Entry, bundled, is_description
from officorama.mediathek.domain.media import JSON, Kind, Opened, kind_of, media_type, suffix_of
from officorama.mediathek.domain.media import identifier as id_of
from officorama.mediathek.domain.order import Order
from officorama.mediathek.domain.refusals import GoneError, UnknownMediumError
from officorama.mediathek.domain.sprites import LARGEST_DESCRIPTION, Sprite
from officorama.mediathek.domain.versions import Past

MOST_OFFERED = 20_000
"""So viele Dateien aus früheren Fassungen merkt sich das Büro. Danach vergisst es die ältesten."""


@dataclass(frozen=True, slots=True)
class Earlier:
    """Ein Sprite, wie es in einer anderen Fassung war."""

    entry: Entry
    sprite: Sprite


class Comparing:
    """Aus jedem Thread. `place` ist der Ordner eines Projekts."""

    def __init__(self, browsing: Browsing) -> None:
        self._browsing = browsing
        self._offered: dict[tuple[str, str, str], str] = {}
        """Je Projekt, Commit und Kennung der Pfad von damals. Ein Sprite steht dort mit seiner
        JSON."""
        self._lock = Lock()

    def past(self, place: str, order: Order, identifier: str, file: str | None) -> Past:
        """Zu einer Datei des Eintrags oder, ohne `file`, zum ganzen Sprite. Wirft
        `UnknownMediumError` und `UnreadableError`."""
        entry = self._browsing.entry(place, order, identifier)
        if file is None:
            if entry.description is None:
                raise UnknownMediumError
            anchor, files = entry.description, entry.files
        else:
            found = next((each.file for each in entry.members if each.file.id == file), None)
            if found is None:
                raise UnknownMediumError
            anchor, files = found, (found,)
        past = self._browsing.versions(place).past(anchor, files)
        self._offer(
            (
                place,
                version.commit,
                identifier if file is None else id_of(version.path),
                version.path,
            )
            for version in (*past.earlier, *past.branches)
        )
        return past

    def sprite(self, place: str, identifier: str, commit: str) -> Earlier:
        """Wirft `UnknownMediumError` und `GoneError`."""
        path = self._path(place, commit, identifier)
        versions = self._browsing.versions(place)
        beside = versions.beside(commit, path.rpartition("/")[0])
        notes = [
            each
            for each in beside
            if suffix_of(each.path) == ".json" and each.size <= LARGEST_DESCRIPTION
        ]
        texts = versions.texts(commit, notes)
        entry = next(
            (
                entry
                for entry in bundled(
                    [each for each in beside if kind_of(each.path) is Kind.IMAGE],
                    [each for each in notes if is_description(texts[each.path])],
                )
                if entry.description and entry.description.path == path
            ),
            None,
        )
        if entry is None:
            raise GoneError
        files = (*entry.files, *(entry.rest.files if entry.rest else ()))
        self._offer((place, commit, each.id, each.path) for each in files)
        sprite = self._browsing.compose(entry, lambda each: versions.open(commit, each.path))
        return Earlier(entry, sprite)

    def file(self, place: str, commit: str, identifier: str) -> tuple[str, Opened]:
        """Als was der Browser sie bekommt, und ihr Inhalt. Wirft `UnknownMediumError` und
        `GoneError`."""
        path = self._path(place, commit, identifier)
        # Angeboten sind nur Medien und die JSON eines Sprites.
        return media_type(path) or JSON, self._browsing.versions(place).open(commit, path)

    def _offer(self, rows: Iterable[tuple[str, str, str, str]]) -> None:
        with self._lock:
            for place, commit, identifier, path in rows:
                self._offered.pop((place, commit, identifier), None)
                self._offered[place, commit, identifier] = path
            for key in list(self._offered)[: max(0, len(self._offered) - MOST_OFFERED)]:
                del self._offered[key]

    def _path(self, place: str, commit: str, identifier: str) -> str:
        with self._lock:
            path = self._offered.get((place, commit, identifier))
        if path is None:
            raise UnknownMediumError
        return path
