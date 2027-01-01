"""Wer nach dem Meeting entscheidet, stellt der Nutzer ein, gelten muss es am Board (ADR 0077).
Geprüft wird, was dort danach steht."""

import logging
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from officorama.board.domain.refusals import BoardError
from officorama.buero.application.entrusting import SETTLES, Entrusting
from officorama.buero.domain.readings import Office
from officorama.buero.domain.state import Readings
from officorama.shared.language import sentence
from tests.unit.test_dispatching import World as DispatchWorld


class World(DispatchWorld):
    """Am Board von „hafen“ hängt schon eine Karte."""

    def __init__(self, folder: Path) -> None:
        self.unread = False
        """Das Board wurde noch nie gelesen."""
        super().__init__(folder)
        self.add()

    def restart(self) -> None:
        super().restart()
        self.entrusting = Entrusting(
            self.board,
            self,  # pyright: ignore[reportArgumentType]
            self.readings,
            self.clock,
        )

    def readings(self) -> Readings:
        found = super().readings()
        return replace(found, boards=None) if self.unread else found

    def change(self, office: str, change: Callable[[Office], Office]) -> None:
        saved = change(self.office)  # Erst danach zeigt sich, dass es sich nicht speichern lässt.
        super().change(office, lambda _: saved)

    def leaves(self, *, lead_decides: bool = True) -> None:
        """Der Nutzer stellt es in den Einstellungen um."""

        def change(office: Office) -> Office:
            return replace(office, lead_decides=lead_decides)

        self.entrusting.change("hafen", change)

    @property
    def lead_decides(self) -> bool:
        return self.readings().at_board["hafen"].lead_decides


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def test_it_counts_at_the_board_as_soon_as_he_chose(world: World) -> None:
    world.leaves()
    assert (world.lead_decides, world.office.lead_decides) == (True, True)
    assert not world.entrusting.tend()
    world.leaves(lead_decides=False)
    assert (world.lead_decides, world.office.lead_decides) == (False, False)


def test_before_the_first_look_at_the_board_it_counts_too(world: World) -> None:
    """Gleich nach dem Start: Sonst stünde da „ich“, und die Leitung entschiede weiter."""
    world.leaves()
    world.restart()
    world.unread = True
    assert not world.entrusting.tend()
    world.leaves(lead_decides=False)
    world.unread = False
    assert (world.lead_decides, world.office.lead_decides) == (False, False)


def test_a_file_that_is_read_in_replaces_what_he_just_chose(world: World) -> None:
    world.leaves()
    world.office = replace(world.office, lead_decides=False)
    world.entrusting.read_in((world.office,))
    assert not world.lead_decides


def test_an_older_reading_does_not_undo_his_choice(world: World) -> None:
    world.leaves()
    world.stale = True
    world.leaves(lead_decides=False)
    assert world.office.lead_decides, "diese Lesung ist noch von davor"
    assert not world.entrusting.tend()
    assert not world.lead_decides
    world.office = world.saved
    world.now += SETTLES
    assert not world.entrusting.tend()
    assert not world.lead_decides


def test_what_was_not_chosen_here_reaches_the_board_too(world: World) -> None:
    """Etwa mit einer eingelesenen Datei, oder wenn `board.db` neu ist."""
    world.office = replace(world.office, lead_decides=True)
    world.restart()
    assert world.entrusting.tend()
    assert world.lead_decides
    assert not world.entrusting.tend()


@pytest.mark.parametrize("before", [False, True])
def test_if_it_cannot_be_saved_nothing_changes(world: World, *, before: bool) -> None:
    world.leaves(lead_decides=before)
    world.full = True
    with pytest.raises(PermissionError):
        world.leaves(lead_decides=not before)
    with pytest.raises(PermissionError):
        world.leaves(lead_decides=before)
    assert (world.lead_decides, world.office.lead_decides) == (before, before)


def locked(*_: object, **__: object) -> None:
    raise BoardError(sentence("source.not_read"))


def test_a_locked_board_leaves_the_setting_as_it_is(
    world: World, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Sonst stünde da „ich“, und die Leitung entschiede weiter."""
    world.leaves()
    with monkeypatch.context() as patch, caplog.at_level(logging.WARNING):
        patch.setattr(world.board.meetings, "entrust", locked)
        with pytest.raises(BoardError):
            world.leaves(lead_decides=False)
        assert not world.entrusting.tend()
    assert "nicht zu ändern" in caplog.text
    assert (world.lead_decides, world.office.lead_decides) == (True, True)


def test_if_taking_it_back_fails_too_the_next_round_does_it(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    entrust: Callable[..., bool] = world.board.meetings.entrust

    def once(office: str, *, lead_decides: bool) -> bool:
        monkeypatch.setattr(world.board.meetings, "entrust", locked)
        return entrust(office, lead_decides=lead_decides)

    world.full = True
    monkeypatch.setattr(world.board.meetings, "entrust", once)
    with pytest.raises(PermissionError):
        world.leaves()
    assert world.lead_decides
    monkeypatch.setattr(world.board.meetings, "entrust", entrust)
    assert world.entrusting.tend()
    assert not world.lead_decides


def test_an_office_without_a_board_gets_none(world: World) -> None:
    world.office = replace(world.office, id="turm", lead_decides=True)
    assert not world.entrusting.tend()
    assert not world.readings().at_board["turm"].change
