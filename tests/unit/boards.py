"""Bausteine für Tests rund um das Board."""

from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.board import Board, CardDetail
from officorama.board.domain.actors import USER, Actor, Meant
from officorama.board.domain.card import Card, Column, OnlyIf, Priority, Texts
from officorama.board.domain.history import OFFICE, Entry, What
from officorama.board.domain.refusals import BoardError, Reason, RefusedError
from officorama.board.domain.roster import BoardRole
from officorama.board.domain.rules import Draft, QuestionDraft
from officorama.board.ports.store import Store
from officorama.shared.language import UNKNOWN, Language, catalogues
from tests.unit.language import german

NOON = datetime(2026, 12, 28, 12, tzinfo=UTC)
LEAD = Actor("p-leitung", "Leitung (Hafen)", "Leitung")
GAME = Actor("p-spiel", "Weiter am Spiel", "Spiel")
SECOND_GAME = Actor("p-spiel-2", "Spiel 2", "Spiel")
ART = Actor("p-grafik", "Grafik", "Grafik")
EXAMINER = Actor("p-pruefer", "Prüfer (Hafen)", "Prüfer")
NOBODY = Actor("p-frei", "Aufräumen")
FOR_GAME = Meant("Spiel")


class Clock:
    """Jeder Blick ist eine Minute später."""

    def __init__(self) -> None:
        self.now = NOON

    def __call__(self) -> datetime:
        self.now += timedelta(minutes=1)
        return self.now


def rename(board: Board, office: str, role: str, name: str) -> None:
    """Der Nutzer nennt eine Rolle anders, die anderen bleiben."""
    others = tuple(each for each in board.roles.look(office).roster if each.name != name)
    board.roles.keep(office, (*others, BoardRole(name, earlier=(role,))))


class Desk:
    """Ein Board im Büro „hafen“, mit kurzen Wegen für Tests."""

    def __init__(self, folder: Path, office: str = "hafen") -> None:
        self.folder = folder
        self.office = office
        self.clock = Clock()
        self.board = Board(BoardFile(folder), self.clock)

    def add(
        self,
        title: str = "Kran",
        column: Column = Column.NEXT,
        meant_for: Meant | None = FOR_GAME,
        priority: Priority = Priority.NORMAL,
        needs: tuple[int, ...] = (),
        only_if: tuple[OnlyIf, ...] = (),
    ) -> int:
        draft = Draft(Texts(title, needs=needs, only_if=only_if), column, priority, meant_for)
        return self.board.create(self.office, draft, USER)

    def add_before(self, meant_for: Meant, title: str = "Farben prüfen") -> int:
        """Eine Karte, wie sie eine frühere Fassung verteilt hat, auch an den Prüfer."""
        number = self.add(title, meant_for=None)
        meant_before(BoardFile(self.folder), number, meant_for, self.office)
        return number

    def ask(self, card: int | None = None, actor: Actor = GAME) -> int:
        draft = QuestionDraft("Bei Sturm offen?", ("Ja", "Nein"), "Ja", card=card)
        return self.board.ask(self.office, draft, actor)

    def answer(self, number: int, answer: str = "Ja", version: int = 1) -> None:
        self.board.answer(self.office, number, answer, version, USER)

    def in_column(self, column: Column, builder: Actor = GAME) -> int:
        """Eine Karte, die auf dem üblichen Weg dorthin kam."""
        number = self.add(column=Column.IDEAS if column is Column.IDEAS else Column.NEXT)
        way = (Column.RUNNING, Column.CHECKING, Column.DONE)
        for step in way[: way.index(column) + 1] if column in way else ():
            self.board.move(self.office, number, step, USER if step is Column.DONE else builder)
        return number

    def detail(self, number: int) -> CardDetail:
        return self.board.card(self.office, number)

    def card(self, number: int) -> Card:
        return self.detail(number).card

    def history(self, number: int) -> list[What]:
        return [entry.what for entry in self.detail(number).entries]

    def titles(self, column: Column) -> list[str]:
        """Von oben nach unten."""
        cards = self.board.look(self.office).contents.cards.values()
        here = [card for card in cards if card.column is column and not card.hidden]
        return [card.texts.title for card in sorted(here, key=lambda card: card.place)]


def meant_before(store: Store, number: int, meant_for: Meant, office: str = "hafen") -> None:
    """Verteilt sie an den Regeln von heute vorbei."""
    with store.changing(office) as sheet:
        sheet.save_cards((replace(sheet.contents().cards[number], meant_for=meant_for),))


def moved_out(folder: Path, office: str = "hafen") -> None:
    """So hinterließ es eine ältere Version, wenn der Nutzer wieder auf die Datei umstellte."""
    move_out(BoardFile(folder), office)


def move_out(store: Store, office: str = "hafen") -> None:
    with store.changing(office) as sheet:
        sheet.add(Entry(OFFICE, NOON, USER, What.MOVED_OUT))


@contextmanager
def refused(reason: Reason, words: str = "") -> Generator[None]:
    with pytest.raises(RefusedError) as caught:
        yield
    assert caught.value.reason is reason
    assert words in german(caught.value.sentence)
    for language in Language:
        said = catalogues().say(caught.value.sentence, language)
        assert said.endswith(".")
        assert UNKNOWN not in said  # Sonst fehlt ein Wert.


@contextmanager
def broken(words: str) -> Generator[None]:
    with pytest.raises(BoardError) as caught:
        yield
    assert words in german(caught.value.problem)
