"""Bilder, Filme und Klänge, von denen am Board die Rede ist (docs/spec.md, Abschnitt 3.9)."""

import asyncio
from collections.abc import Iterator
from dataclasses import dataclass

from officorama.board.application.board import Everything
from officorama.board.domain.card import Card, Question
from officorama.buero.application.boards import Boards
from officorama.buero.application.showing import Showing
from officorama.buero.domain.offices import NoFolderError, UnknownOfficeError
from officorama.mediathek.application.browsing import Browsing
from officorama.mediathek.application.naming import Look, Naming, Standing
from officorama.mediathek.domain.bundles import Entry
from officorama.mediathek.domain.media import File, Opened


@dataclass(frozen=True, slots=True)
class Mentions:
    """Wo ein Eintrag der Mediathek vorkommt."""

    cards: tuple[Card, ...]
    questions: tuple[Question, ...]


class Exhibiting:
    def __init__(self, browsing: Browsing, showing: Showing, boards: Boards) -> None:
        self._naming = Naming(browsing)
        self._browsing = browsing
        self._showing = showing
        self._boards = boards

    def look(self, office: str) -> Look | None:
        """Sieht auf der Platte nach, also nur aus einem eigenen Thread. `None`, wenn der Ordner des
        Büros nicht da ist: Dann bleiben die Pfade Text."""
        try:
            place = self._showing.place(office)
        except UnknownOfficeError, NoFolderError:
            return None
        return self._naming.look(place.folder, place.media)

    async def file(self, office: str, file: str) -> tuple[File, str, Opened]:
        place = self._showing.place(office)
        return await asyncio.to_thread(self._naming.file, place.folder, place.media, file)

    async def preview(self, office: str, file: str) -> bytes:
        naming = self._naming
        return await self._showing.drawn(office, file, naming.kept_preview, naming.preview)

    async def standing(self, office: str, file: str) -> Standing:
        place = self._showing.place(office)
        return await asyncio.to_thread(self._naming.standing, place.folder, place.media, file)

    async def join(self, office: str, file: str) -> Standing:
        """Nimmt den Ordner der Datei in die Mediathek. Wirft auch `FolderRefusedError`."""
        place = self._showing.place(office)
        folder = await asyncio.to_thread(self._naming.folder, place.folder, place.media, file)
        await self._showing.add(office, folder)
        return await self.standing(office, file)

    async def mentions(self, office: str, entry: str) -> Mentions:
        """Liest das ganze Board, darum nur, wenn jemand den Eintrag ansieht."""
        place = self._showing.place(office)
        found = await asyncio.to_thread(self._browsing.entry, place.folder, place.media, entry)
        look = self._naming.look(place.folder, place.media)
        everything = await self._boards.look(office, lambda board: board.everything(office))
        return await asyncio.to_thread(_mentioned, everything, found, look)


def _mentioned(everything: Everything, entry: Entry, look: Look) -> Mentions:
    names = {file.name.casefold() for file in entry.files}
    wanted = {file.id for file in entry.files}

    def names_it(texts: Iterator[str]) -> bool:
        # Erst der Name: Nur wo er steht, lohnt der Blick auf die Platte.
        near = [text for text in texts if any(name in text.casefold() for name in names)]
        return any(each.file.id in wanted for each in look.exhibits(near))

    return Mentions(
        tuple(
            detail.card
            for detail in everything.cards
            if not detail.card.hidden
            and names_it(
                text
                for texts in (
                    texts_of(detail.card),
                    *((entry.text, *entry.files) for entry in detail.entries),
                )
                for text in texts
            )
        ),
        tuple(
            question
            for question in everything.questions
            if not question.hidden and names_it(iter((*asked_in(question), *question.files)))
        ),
    )


def texts_of(card: Card) -> tuple[str, ...]:
    texts = card.texts
    return (
        texts.description,
        texts.done_when,
        texts.benefit,
        texts.first_step,
        *texts.files,
    )


def asked_in(question: Question) -> tuple[str, ...]:
    return (question.text, question.background, *question.answers)
