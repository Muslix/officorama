"""Die Mediathek der Vorführung: echte kleine Dateien aus `vorfuehrung/medien/<Ordner>`, dazu
erfundene Zeiten und Commits. Ein Projekt ohne solchen Ordner hat keine Medien.

In einer anderen Sprache sagt `medien/<sprache>.json`, wie Projekte und Commits dort heißen. Die
Namen der Dateien bleiben."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path, PurePosixPath, PureWindowsPath

from pydantic import BaseModel, Field, TypeAdapter

from officorama.mediathek.adapters.project_media import ProjectMedia
from officorama.mediathek.domain.details import Made
from officorama.mediathek.domain.media import File, Opened, is_below
from officorama.mediathek.domain.order import Order
from officorama.mediathek.domain.refusals import FolderRefusedError
from officorama.mediathek.ports.project import Find, Found, Project, Spot, Written
from officorama.shared.language import Language

MEDIA = Path(__file__).parents[4] / "vorfuehrung" / "medien"
COMMITS = "commits.json"
IGNORED = "entwuerfe/_proben"
"""Als ließe Git diesen Ordner weg: Die Mediathek zeigt ihn erst, wenn der Nutzer ihn dazunimmt."""


class _Commit(BaseModel):
    folder: str = Field(alias="ordner")
    title: str = Field(alias="titel")
    docs: tuple[str, ...] = ()
    hours_ago: float = Field(alias="vor_stunden")


_COMMITS = TypeAdapter(tuple[_Commit, ...])
_WORDS = TypeAdapter(dict[str, str])


def words_in(media: Path, language: Language) -> dict[str, str]:
    """Je deutschem Text, wie er dort heißt."""
    if language is Language.GERMAN:
        return {}
    return _WORDS.validate_json((media / f"{language}.json").read_bytes())


def folder_of(media: Path, place: str, words: Mapping[str, str]) -> Path:
    """Wo die Medien eines Projekts liegen; einen Ordner, den es nicht gibt, wenn es keine hat."""
    known = {words.get(folder.name, folder.name): folder for folder in media.iterdir()}
    return known.get(PureWindowsPath(place).name, media / "-")


def begin_of(now: datetime) -> datetime:
    """Um 14 Uhr beginnt jeder Tag der Vorführung."""
    return now.replace(hour=14, minute=0, second=0, microsecond=0)


class DemoMedia(Project):
    def __init__(
        self,
        place: str,
        now: Callable[[], datetime],
        media: Path = MEDIA,
        language: Language = Language.GERMAN,
    ) -> None:
        self._place = place
        words = words_in(media, language)
        folder = folder_of(media, place, words)
        self._files = ProjectMedia(
            folder,
            lambda path: path.open("rb"),
            lambda folders: frozenset(each for each in folders if Path(each).is_dir()),
            with_git=False,
        )
        self._now = now
        noted = folder / COMMITS
        commits = _COMMITS.validate_json(noted.read_bytes()) if noted.is_file() else ()
        self._commits = tuple(
            each.model_copy(update={"title": words.get(each.title, each.title)}) for each in commits
        )

    def find(self, order: Order) -> Found:
        """Die Zeit der Dateien ist die, zu der jemand das Repo geholt hat. Hier gilt der Commit."""
        found = self._files.find(order)
        return replace(
            found,
            files=tuple(
                self._dated(file)
                for file in found.files
                if IGNORED in order.added or not is_below(file.path, IGNORED)
            ),
            descriptions=tuple(self._dated(file) for file in found.descriptions),
        )

    def moving(self, files: Sequence[File], order: Order) -> frozenset[File]:
        return self._files.moving(files, order)

    def written(self, order: Order) -> Written:
        """Ohne die erfundenen Commits: Sie nennen jede Datei."""
        written = self._files.written(order)
        return replace(written, texts=tuple(text for text in written.texts if text.path != COMMITS))

    def at(self, path: str) -> File | None:
        return self._files.at(path)

    def finder(self, order: Order) -> Find:
        """In den Texten der Vorführung liegt das Projekt dort, wo es das Büro zeigt."""
        find = self._files.finder_called(self._place, order)

        def dated(written: str) -> Spot | None:
            spot = find(written)
            return spot and replace(spot, file=spot.file and self._dated(spot.file))

        return dated

    def unchanged(self, found: Found, order: Order) -> bool:
        return True

    def open(self, file: File, order: Order) -> Opened:
        return self._files.open(file, order)

    def place(self, file: File, order: Order) -> Path:
        return self._files.place(file, order)

    def made(self, files: Sequence[File]) -> tuple[Made | None, bool]:
        commit = self._commit(files[0])
        if commit is None:
            return None, True
        identifier = f"medien-{self._commits.index(commit)}"
        return Made(identifier, self._at(commit), commit.title, commit.docs), False

    def folder(self, text: str) -> str:
        """Die Ordner der Vorführung sind erfunden, also gibt es hier auch keinen anderen als den,
        den Git angeblich weglässt."""
        if text == IGNORED:
            return IGNORED
        raise FolderRefusedError

    def _dated(self, file: File) -> File:
        commit = self._commit(file)
        at = self._at(commit) if commit else self._begin()
        return replace(file, changed_ns=int(at.timestamp()) * 1_000_000_000)

    def _commit(self, file: File) -> _Commit | None:
        """Der mit dem genauesten Ordner oder Dateinamen."""
        fitting = [
            each
            for each in self._commits
            if is_below(file.path, each.folder) or PurePosixPath(file.path).match(each.folder)
        ]
        return max(fitting, key=lambda each: len(each.folder), default=None)

    def _at(self, commit: _Commit) -> datetime:
        return self._begin() - timedelta(hours=commit.hours_ago)

    def _begin(self) -> datetime:
        return begin_of(self._now())
