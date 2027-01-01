"""Wer am Board fertig ist und was als Nächstes bereitliegt."""

from pathlib import Path

import pytest

from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.counting import Counting
from officorama.board.domain.actors import USER, Meant
from officorama.board.domain.card import Column, Priority
from officorama.board.domain.finishing import Finished
from officorama.board.domain.tally import Tally
from tests.unit.boards import ART, GAME, LEAD, SECOND_GAME, Desk


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    return Desk(tmp_path)


def counted(desk: Desk, folder: Path) -> Tally:
    return Counting(BoardFile(folder)).tallies()[desk.office]


def last(tally: Tally) -> list[tuple[str, int, bool]]:
    return [(each.by, each.number, each.handed) for each in tally.finished]


def test_a_card_counts_as_finished_with_its_handover(desk: Desk, tmp_path: Path) -> None:
    crane, gull = desk.add(), desk.add("Möwe")
    desk.board.take(desk.office, crane, GAME)
    assert counted(desk, tmp_path).finished == ()
    desk.board.submit(desk.office, crane, GAME)
    assert last(counted(desk, tmp_path)) == [(GAME.id, crane, False)]
    desk.board.take(desk.office, gull, GAME)
    desk.board.hand_over(desk.office, gull, "Fertig, Tests grün.", GAME)
    desk.board.submit(desk.office, gull, GAME)
    assert last(counted(desk, tmp_path)) == [(GAME.id, gull, True)]


def test_a_handover_of_the_round_before_is_too_old(desk: Desk, tmp_path: Path) -> None:
    crane = desk.add()
    desk.board.take(desk.office, crane, GAME)
    desk.board.hand_over(desk.office, crane, "Fertig.", GAME)
    desk.board.submit(desk.office, crane, GAME)
    desk.board.reopen(desk.office, crane, LEAD, "Die dritte Kiste fällt.")
    found = counted(desk, tmp_path)
    assert (last(found), [each.number for each in found.coming]) == (
        [(GAME.id, crane, True)],
        [crane],
    )
    desk.board.take(desk.office, crane, GAME)
    desk.board.submit(desk.office, crane, GAME)
    assert last(counted(desk, tmp_path)) == [(GAME.id, crane, False)]


def test_if_the_user_hands_it_in_it_counts_for_who_built_it(desk: Desk, tmp_path: Path) -> None:
    crane = desk.add()
    desk.board.take(desk.office, crane, GAME)
    desk.board.submit(desk.office, crane, USER)
    [found] = counted(desk, tmp_path).finished
    assert isinstance(found, Finished)
    assert found.by == GAME.id


def test_a_hidden_card_was_never_finished(desk: Desk, tmp_path: Path) -> None:
    crane = desk.in_column(Column.CHECKING)
    desk.board.hide_card(desk.office, crane, USER)
    assert counted(desk, tmp_path).finished == ()


def test_what_comes_next_is_given_out_and_waits_for_nothing(desk: Desk, tmp_path: Path) -> None:
    question = desk.ask()
    later, urgent = desk.add("Später"), desk.add("Dringend", priority=Priority.URGENT)
    desk.add("Wartet", needs=(question,))
    desk.add("Für niemanden", meant_for=None)
    desk.add("Idee", Column.IDEAS)
    art = desk.add("Bild", meant_for=Meant("Grafik"))
    found = counted(desk, tmp_path).coming
    assert [each.number for each in found] == [urgent, later, art]
    assert [each.meant_for.means(ART) for each in found] == [False, False, True]
    assert found[0].meant_for.means(SECOND_GAME)
