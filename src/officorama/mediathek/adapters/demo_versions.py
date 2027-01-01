"""Frühere Fassungen der Vorführung: `vorfuehrung/frueher/<Ordner>/fassungen.json` nennt sie, und
`<commit>/` darin enthält die Dateien, die damals anders waren. Alle anderen waren wie heute."""

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta
from pathlib import Path

from pydantic import BaseModel, Field, TypeAdapter

from officorama.mediathek.adapters.demo_media import MEDIA, begin_of, folder_of, words_in
from officorama.mediathek.domain.details import Made
from officorama.mediathek.domain.media import File, Opened
from officorama.mediathek.domain.refusals import GoneError
from officorama.mediathek.domain.versions import Past, Version
from officorama.mediathek.ports.versions import Versions
from officorama.shared.language import Language

EARLIER = MEDIA.parent / "frueher"


class _Version(BaseModel):
    commit: str
    title: str = Field(alias="titel")
    branch: str | None = None
    docs: tuple[str, ...] = ()
    hours_ago: float = Field(alias="vor_stunden")


_VERSIONS = TypeAdapter(tuple[_Version, ...])


class DemoVersions(Versions):
    def __init__(
        self,
        place: str,
        now: Callable[[], datetime],
        media: Path = MEDIA,
        earlier: Path = EARLIER,
        language: Language = Language.GERMAN,
    ) -> None:
        self._words = words_in(media, language)
        self._today = folder_of(media, place, self._words)
        self._earlier = earlier / self._today.name
        self._now = now
        noted = self._earlier / "fassungen.json"
        self._versions = _VERSIONS.validate_json(noted.read_bytes()) if noted.is_file() else ()

    def past(self, anchor: File, files: Sequence[File]) -> Past:
        there = [
            Version(
                Made(
                    each.commit,
                    begin_of(self._now()) - timedelta(hours=each.hours_ago),
                    self._words.get(each.title, each.title),
                    each.docs,
                ),
                each.commit,
                anchor.path,
                each.branch,
            )
            for each in self._versions
            if any((self._earlier / each.commit / file.path).is_file() for file in files)
        ]
        return Past(
            tuple(each for each in there if each.branch is None),
            tuple(each for each in there if each.branch),
        )

    def beside(self, commit: str, folder: str) -> tuple[File, ...]:
        paths = (path for path in (self._today / folder).iterdir() if path.is_file())
        return tuple(File(f"{folder}/{path.name}", path.stat().st_size, 0) for path in paths)

    def texts(self, commit: str, files: Sequence[File]) -> Mapping[str, bytes]:
        return {file.path: self._place(commit, file.path).read_bytes() for file in files}

    def open(self, commit: str, path: str) -> Opened:
        place = self._place(commit, path)
        if not place.is_file():
            raise GoneError
        return Opened(place.open("rb"), place.stat().st_size)

    def _place(self, commit: str, path: str) -> Path:
        before = self._earlier / commit / path
        return before if before.is_file() else self._today / path
